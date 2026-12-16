"""Reproducible product-benchmark harness (moat gate: M3 Verified).

Runs the deterministic eval benchmark, the eval suite, and cold/warm index
performance legs against a repository, then records the outcome as a
schema-versioned JSON artifact under ``benchmarks/results/``. Every run is
tagged with an environment tier (``synthetic`` / ``laboratory`` /
``pilot`` / ``production``) per
``docs/evaluation/EVALUATION_METHODOLOGY.md`` — recorded runs are evidence,
never inflated claims.
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from attestline.drift import check_spec_drift
from attestline.eval_dataset import run_dataset
from attestline.eval_runner import run_eval_benchmark, run_eval_suite
from attestline.mcp_server import RepoIndexCache
from attestline.models import (
    BenchmarkDelta,
    BenchmarkEnvironment,
    BenchmarkRunResult,
)
from attestline.sarif import TOOL_VERSION

RESULTS_DIR_NAME = Path("benchmarks") / "results"

_LATENCY_REGRESSION_FACTOR = 1.5


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _git_sha(repo_root: Path) -> str | None:
    """Short HEAD sha for provenance; None outside a git checkout."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607 — PATH lookup intended
            cwd=str(repo_root),
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    sha = proc.stdout.strip()
    return sha if proc.returncode == 0 and sha else None


def run_product_benchmark(
    repo_root: Path,
    *,
    environment: BenchmarkEnvironment = "laboratory",
    spec_path: Path | None = None,
    skip_perf: bool = False,
    dataset_dir: Path | None = None,
) -> BenchmarkRunResult:
    """Run eval + suite + perf legs and return the recordable result.

    The eval legs are deterministic seeded fixtures (same everywhere); the
    perf legs measure ``repo_root`` indexing and a drift audit against the
    repo's spec file.
    """
    root = repo_root.resolve()
    eval_res = run_eval_benchmark()
    suite_res = run_eval_suite()

    cold_index_ms = warm_cache_ms = drift_audit_ms = 0.0
    files_indexed = contracts_indexed = 0
    if not skip_perf:
        cache = RepoIndexCache()
        cold_start = time.perf_counter()
        repo_map = cache.get_or_index(root)
        cold_index_ms = round((time.perf_counter() - cold_start) * 1000.0, 4)
        warm_start = time.perf_counter()
        cache.get_or_index(root)
        warm_cache_ms = round((time.perf_counter() - warm_start) * 1000.0, 4)

        spec_file = spec_path or root / "PROJECT_SPEC.md"
        prd_text = spec_file.read_text(encoding="utf-8") if spec_file.is_file() else ""
        drift_start = time.perf_counter()
        check_spec_drift(prd_text, repo_map, repo_root=root)
        drift_audit_ms = round((time.perf_counter() - drift_start) * 1000.0, 4)

        files_indexed = len(repo_map.indexed_files)
        contracts_indexed = (
            len(repo_map.models)
            + len(repo_map.routes)
            + len(repo_map.telemetry)
            + len(repo_map.adrs)
        )

    dataset_result = None
    if dataset_dir is not None and (dataset_dir / "manifest.json").is_file():
        dataset_result = run_dataset(dataset_dir)

    return BenchmarkRunResult(
        recorded_at=_utc_now(),
        environment=environment,
        attestline_version=TOOL_VERSION,
        git_sha=_git_sha(root),
        repo_root_label=root.name or str(root),
        eval_passed=eval_res.passed,
        eval_recall=eval_res.recall,
        detected_mismatches=eval_res.detected_mismatches,
        seeded_mismatches=eval_res.seeded_mismatches,
        unflagged_fabricated_citations=eval_res.unflagged_fabricated_citations,
        alignment_score=eval_res.alignment_score,
        suite_passed=suite_res.passed,
        suite_cases_passed=suite_res.cases_passed,
        suite_cases_total=suite_res.cases_total,
        cold_index_ms=cold_index_ms,
        warm_cache_ms=warm_cache_ms,
        cache_speedup_ratio=round(cold_index_ms / max(warm_cache_ms, 0.001), 2),
        drift_audit_ms=drift_audit_ms,
        files_indexed=files_indexed,
        contracts_indexed=contracts_indexed,
        dataset_manifest_ok=dataset_result.manifest_ok if dataset_result else None,
        dataset_cases_passed=dataset_result.cases_passed if dataset_result else None,
        dataset_cases_total=dataset_result.cases_total if dataset_result else None,
        dataset_version=dataset_result.dataset_version if dataset_result else None,
    )


def record_benchmark_run(result: BenchmarkRunResult, results_dir: Path) -> Path:
    """Persist one run as ``<timestamp>-<sha>.json`` under results_dir.

    Two runs can share a timestamp+sha (same-second repeats, uncommitted
    work); disambiguate with a numeric suffix rather than overwrite
    recorded evidence.
    """
    results_dir.mkdir(parents=True, exist_ok=True)
    stamp = result.recorded_at.replace("-", "").replace(":", "")
    sha = result.git_sha or "nogit"
    path = results_dir / f"{stamp}-{sha}.json"
    for suffix in range(2, 1000):
        if not path.exists():
            break
        path = results_dir / f"{stamp}-{sha}-{suffix}.json"
    path.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def load_benchmark_history(
    results_dir: Path,
    *,
    environment: str | None = None,
) -> list[BenchmarkRunResult]:
    """Load all recorded runs, oldest first; invalid files are skipped."""
    if not results_dir.is_dir():
        return []
    runs: list[BenchmarkRunResult] = []
    for path in sorted(results_dir.glob("*.json")):
        try:
            run = BenchmarkRunResult.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, ValidationError):
            continue
        if environment is not None and run.environment != environment:
            continue
        runs.append(run)
    runs.sort(key=lambda r: r.recorded_at)
    return runs


def previous_run(
    history: list[BenchmarkRunResult], current: BenchmarkRunResult
) -> BenchmarkRunResult | None:
    """Latest recorded run of the same tier strictly before ``current``."""
    earlier = [r for r in history if r.recorded_at < current.recorded_at]
    return earlier[-1] if earlier else None


def compare_benchmark_runs(
    current: BenchmarkRunResult, previous: BenchmarkRunResult
) -> BenchmarkDelta:
    """Diff two runs; regressions are listed as human-readable notes."""
    regressions: list[str] = []
    if previous.eval_passed and not current.eval_passed:
        regressions.append("eval benchmark flipped to FAIL")
    recall_delta = round(current.eval_recall - previous.eval_recall, 4)
    if recall_delta < 0:
        regressions.append(
            f"eval recall dropped {previous.eval_recall:.2f} → {current.eval_recall:.2f}"
        )
    fab_delta = current.unflagged_fabricated_citations - previous.unflagged_fabricated_citations
    if fab_delta > 0:
        regressions.append(
            f"unflagged fabricated citations rose "
            f"{previous.unflagged_fabricated_citations} → "
            f"{current.unflagged_fabricated_citations}"
        )
    if previous.suite_passed and not current.suite_passed:
        regressions.append(
            f"eval suite flipped to FAIL ({current.suite_cases_passed}/{current.suite_cases_total})"
        )
    cold_delta = round(current.cold_index_ms - previous.cold_index_ms, 4)
    if (
        previous.cold_index_ms > 0
        and current.cold_index_ms > previous.cold_index_ms * _LATENCY_REGRESSION_FACTOR
    ):
        regressions.append(
            f"cold index regressed {previous.cold_index_ms:.0f}ms → "
            f"{current.cold_index_ms:.0f}ms (>1.5×)"
        )
    drift_delta = round(current.drift_audit_ms - previous.drift_audit_ms, 4)
    if (
        previous.drift_audit_ms > 0
        and current.drift_audit_ms > previous.drift_audit_ms * _LATENCY_REGRESSION_FACTOR
    ):
        regressions.append(
            f"drift audit regressed {previous.drift_audit_ms:.0f}ms → "
            f"{current.drift_audit_ms:.0f}ms (>1.5×)"
        )
    return BenchmarkDelta(
        previous_recorded_at=previous.recorded_at,
        previous_git_sha=previous.git_sha,
        recall_delta=recall_delta,
        cold_index_ms_delta=cold_delta,
        drift_audit_ms_delta=drift_delta,
        regressions=regressions,
    )
