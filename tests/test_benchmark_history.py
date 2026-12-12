from __future__ import annotations

from pathlib import Path

import pytest

from attestline.bench_history import (
    RESULTS_DIR_NAME,
    compare_benchmark_runs,
    load_benchmark_history,
    previous_run,
    record_benchmark_run,
)
from attestline.cli import main
from attestline.models import BenchmarkRunResult


def _run(
    *,
    recorded_at: str = "2026-12-12T00:00:00Z",
    environment: str = "laboratory",
    eval_passed: bool = True,
    eval_recall: float = 1.0,
    unflagged: int = 0,
    suite_passed: bool = True,
    cold_index_ms: float = 100.0,
    drift_audit_ms: float = 10.0,
    git_sha: str | None = "abc1234",
) -> BenchmarkRunResult:
    return BenchmarkRunResult(
        recorded_at=recorded_at,
        environment=environment,  # type: ignore[arg-type]
        attestline_version="0.6.0",
        git_sha=git_sha,
        repo_root_label="demo",
        eval_passed=eval_passed,
        eval_recall=eval_recall,
        detected_mismatches=5,
        seeded_mismatches=5,
        unflagged_fabricated_citations=unflagged,
        alignment_score=100,
        suite_passed=suite_passed,
        suite_cases_passed=13,
        suite_cases_total=13,
        cold_index_ms=cold_index_ms,
        warm_cache_ms=10.0,
        cache_speedup_ratio=10.0,
        drift_audit_ms=drift_audit_ms,
        files_indexed=10,
        contracts_indexed=20,
    )


def test_record_and_load_history_roundtrip(tmp_path: Path) -> None:
    results_dir = tmp_path / RESULTS_DIR_NAME
    record_benchmark_run(_run(recorded_at="2026-12-12T00:00:01Z"), results_dir)
    record_benchmark_run(_run(recorded_at="2026-12-12T00:00:02Z", git_sha="def5678"), results_dir)
    history = load_benchmark_history(results_dir)
    assert [r.git_sha for r in history] == ["abc1234", "def5678"]
    assert history[0].schema_version == 1
    assert history[0].environment == "laboratory"


def test_load_history_skips_invalid_and_filters_tier(tmp_path: Path) -> None:
    results_dir = tmp_path / RESULTS_DIR_NAME
    record_benchmark_run(_run(recorded_at="2026-12-12T00:00:01Z"), results_dir)
    record_benchmark_run(_run(recorded_at="2026-12-12T00:00:02Z", environment="pilot"), results_dir)
    (results_dir / "garbage.json").write_text("{not json", encoding="utf-8")
    (results_dir / "notes.txt").write_text("ignore me", encoding="utf-8")

    assert len(load_benchmark_history(results_dir)) == 2
    pilots = load_benchmark_history(results_dir, environment="pilot")
    assert len(pilots) == 1 and pilots[0].environment == "pilot"


def test_previous_run_picks_latest_same_tier(tmp_path: Path) -> None:
    older = _run(recorded_at="2026-12-12T00:00:01Z")
    middle = _run(recorded_at="2026-12-12T00:00:02Z", git_sha="mid1234")
    current = _run(recorded_at="2026-12-12T00:00:03Z", git_sha="new1234")
    assert previous_run([older, middle], current) == middle
    assert previous_run([], current) is None


def test_compare_flags_regressions() -> None:
    prev = _run()
    cur = _run(
        eval_passed=False,
        eval_recall=0.6,
        unflagged=1,
        suite_passed=False,
        cold_index_ms=400.0,  # 4x — beyond the 1.5x tolerance
        drift_audit_ms=9.0,
    )
    delta = compare_benchmark_runs(cur, prev)
    notes = " ".join(delta.regressions)
    assert "eval benchmark flipped" in notes
    assert "recall dropped" in notes
    assert "fabricated citations rose" in notes
    assert "eval suite flipped" in notes
    assert "cold index regressed" in notes
    assert "drift audit regressed" not in notes  # 10ms → 9ms is not a regression


def test_compare_clean_run_has_no_regressions() -> None:
    delta = compare_benchmark_runs(_run(cold_index_ms=140.0), _run())
    assert delta.regressions == []
    assert delta.recall_delta == pytest.approx(0.0)


def test_cli_benchmark_skip_perf_no_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc = main(["benchmark", "--repo", str(tmp_path), "--skip-perf", "--no-record"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "eval:" in out and "suite:" in out
    assert "perf:" not in out
    assert not (tmp_path / RESULTS_DIR_NAME).exists()


def test_cli_benchmark_records_and_compares(tmp_path: Path) -> None:
    rc1 = main(["benchmark", "--repo", str(tmp_path), "--skip-perf"])
    rc2 = main(["benchmark", "--repo", str(tmp_path), "--skip-perf"])
    assert rc1 == rc2 == 0
    results_dir = tmp_path / RESULTS_DIR_NAME
    assert len(list(results_dir.glob("*.json"))) == 2


def test_cli_benchmark_bad_repo_exits_2(tmp_path: Path) -> None:
    assert main(["benchmark", "--repo", str(tmp_path / "nope")]) == 2


def test_cli_benchmark_fail_on_regression(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    results_dir = tmp_path / RESULTS_DIR_NAME
    record_benchmark_run(_run(recorded_at="2020-01-01T00:00:00Z", eval_recall=1.0), results_dir)
    monkeypatch.setattr(
        "attestline.cli.run_product_benchmark",
        lambda *_a, **_kw: _run(recorded_at="2020-01-02T00:00:00Z", eval_recall=0.5),
    )
    assert main(["benchmark", "--repo", str(tmp_path), "--skip-perf"]) == 0
    assert (
        main(
            [
                "benchmark",
                "--repo",
                str(tmp_path),
                "--skip-perf",
                "--fail-on-regression",
            ]
        )
        == 1
    )


def test_compare_improvement_is_not_regression() -> None:
    bad_prev = _run(eval_passed=False, eval_recall=0.0)
    assert compare_benchmark_runs(_run(), bad_prev).regressions == []
