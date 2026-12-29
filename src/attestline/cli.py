from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from api import OrgDashboardSummary, compute_pr_impact
from attestline._cli_parser import CLI_EPILOG, build_parser
from attestline.agent_bench import bench_task_catalog
from attestline.artifacts import (
    ENV_ARTIFACT_BACKEND,
    ENV_ARTIFACT_STORE,
    ArtifactStore,
    ArtifactStoreError,
    EvidenceLink,
    artifact_store_for_path,
    check_link_freshness,
    default_artifact_store,
    effective_fields,
    purge_org_artifacts,
    verify_evidence_link,
)
from attestline.audit_log import FileAuditStore, default_audit_store, verify_audit_chain
from attestline.bench_history import (
    RESULTS_DIR_NAME,
    compare_benchmark_runs,
    load_benchmark_history,
    previous_run,
    record_benchmark_run,
    run_product_benchmark,
)
from attestline.bench_runner import (
    agent_auth_fix,
    agent_available,
    bench_agent_ids,
    check_bench_agents,
    fetch_agent_leaderboard,
    run_external_agent,
    score_transcript_locally,
    submit_agent_score,
    transcript_is_auth_failure,
)
from attestline.checklists import generate_edge_case_checklist
from attestline.decisions import decision_log, supersede_decision
from attestline.demo import seed_demo_workspace
from attestline.drift import (
    check_spec_drift,
    fix_prd_markdown,
    format_drift_report_markdown,
)
from attestline.embeddings import default_embedder
from attestline.eval_runner import run_eval_benchmark, run_eval_suite
from attestline.experiments import compute_experiment
from attestline.feature_flags import (
    audit_feature_flags_and_rollout,
    extract_feature_flags,
)
from attestline.federation import annotate_federated_citations, index_federated_repos
from attestline.feedback import (
    VerdictStore,
    export_labels,
    finding_fingerprint,
    load_report_findings,
    make_verdict,
    submit_labels,
)
from attestline.fields import (
    FieldDefinition,
    FieldDefinitionError,
    coerce_attrs_for_fields,
    validate_attrs_against_fields,
)
from attestline.github_app import (
    GitHubAppError,
    build_app_manifest,
    default_github_app,
    exchange_manifest_code,
)
from attestline.handoff import (
    HandoffError,
    configured_keelway_tool,
    default_keelway_gateway,
    handoff_requirement,
)
from attestline.indexer import index_repository
from attestline.ingest import IngestError, format_for_filename, parse_feedback
from attestline.llm import default_llm_client, summarize_drift_report
from attestline.mcp_server import run_mcp_server
from attestline.models import AgentBenchReport, AgentTranscript, DriftFinding, RepoMap
from attestline.onboarding import compute_onboarding
from attestline.plugin_validator import validate_plugin_manifests
from attestline.portability import export_bundle
from attestline.prd import draft_prd
from attestline.publisher import (
    PublishResult,
    publish_github_pr_comment,
    publish_jira_comment,
    publish_linear_comment,
)
from attestline.readiness import compute_readiness
from attestline.release_notes import (
    compute_scope_coverage,
    generate_release_notes_and_coverage,
)
from attestline.roadmap import compute_roadmap
from attestline.sarif import drift_report_to_sarif
from attestline.scoring import score_artifact
from attestline.semantic_drift import (
    audit_semantic_drift,
    format_semantic_report_markdown,
)
from attestline.sso import default_sso_config
from attestline.telemetry_connectors import (
    ConnectorFetchError,
    fetch_telemetry_events,
)
from attestline.telemetry_verify import verify_telemetry_samples
from attestline.tenancy import (
    DEFAULT_ORG_ID,
    DEFAULT_STORE_PATH,
    ENV_ORG_BACKEND,
    ENV_ORG_STORE,
    ENV_PG_DSN,
    OrgRegistryError,
    OrgStore,
    default_org_registry,
    migrate_registry,
    org_registry_for_path,
)
from attestline.tickets import audit_ticket_against_repo
from web.canvas import render_split_pane_canvas

__all__ = ["CLI_EPILOG", "build_parser", "main"]

_run_server: Callable[..., None] | None
try:
    from api.server import run_server as _run_server
except ModuleNotFoundError:
    _run_server = None


def _require_prd_and_repo(prd_path: Path, repo_path: Path, example_cmd: str) -> bool:
    if not prd_path.is_file():
        print(
            f"Error: PRD file '{prd_path}' not found.\n  Try: {example_cmd}",
            file=sys.stderr,
        )
        return False
    if not repo_path.is_dir():
        print(
            f"Error: Repository directory '{repo_path}' does not exist.\n  Try: {example_cmd}",
            file=sys.stderr,
        )
        return False
    return True


def _load_diff_text(diff_path: Path | None, repo_path: Path, base_ref: str) -> str:
    if diff_path is not None:
        return diff_path.read_text(encoding="utf-8")
    if base_ref.startswith("-"):
        raise ValueError(f"Invalid git base ref: {base_ref!r}")
    git_exe = shutil.which("git")
    if git_exe is None:
        return ""
    proc = subprocess.run(  # noqa: S603
        [git_exe, "-C", str(repo_path), "diff", f"{base_ref}...HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return ""
    return proc.stdout


def _load_telemetry_events(events_file: Path) -> list[dict[str, Any]]:
    raw_text = events_file.read_text(encoding="utf-8").strip()
    if not raw_text:
        return []
    if raw_text.startswith("["):
        parsed = json.loads(raw_text)
        if not isinstance(parsed, list) or not all(isinstance(item, dict) for item in parsed):
            raise ValueError("JSON events file must contain a list of event objects.")
        return parsed
    events: list[dict[str, Any]] = []
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        item = json.loads(stripped)
        if not isinstance(item, dict):
            raise TypeError("Each NDJSON line must be a JSON object.")
        events.append(item)
    return events


def _run_doctor(repo_path: Path, *, emit_json: bool) -> int:
    """Collect and print environment, plugin, and secret-presence diagnostics."""
    if not repo_path.is_dir():
        print(
            f"Error: Repository directory '{repo_path}' does not exist.\n"
            "  Try: python3 -m attestline.cli doctor --repo .",
            file=sys.stderr,
        )
        return 2

    plugin_valid = validate_plugin_manifests(repo_path).valid
    checks: dict[str, str | bool] = {
        "python_version": platform.python_version(),
        "server_extra_available": _run_server is not None,
        "plugin_valid": plugin_valid,
        "api_token_configured": bool(os.environ.get("ATTESTLINE_API_TOKEN", "").strip()),
        "github_webhook_secret_configured": bool(
            os.environ.get("ATTESTLINE_WEBHOOK_SECRET", "").strip()
        ),
        "linear_webhook_secret_configured": bool(
            os.environ.get("ATTESTLINE_LINEAR_WEBHOOK_SECRET", "").strip()
        ),
        "jira_webhook_secret_configured": bool(
            os.environ.get("ATTESTLINE_JIRA_WEBHOOK_SECRET", "").strip()
        ),
        "github_app_configured": bool(os.environ.get("ATTESTLINE_GITHUB_APP_ID", "").strip()),
        "org_store_configured": bool(os.environ.get("ATTESTLINE_ORG_STORE", "").strip()),
        "sso_configured": default_sso_config(
            os.environ, os.environ.get("ATTESTLINE_API_TOKEN") or None
        )
        is not None,
        "audit_log_configured": bool(os.environ.get("ATTESTLINE_AUDIT_LOG", "").strip()),
    }

    if checks["org_store_configured"]:
        try:
            registry = default_org_registry()
        except OrgRegistryError:
            registry = None
        checks["org_store_healthy"] = False
        if registry is not None:
            try:
                registry.verify()
                checks["org_store_healthy"] = True
            except OrgRegistryError:
                pass

    # Cheap bench-agent signals (no live prompts — bench-doctor --probe for that).
    try:
        agent_checks = check_bench_agents(timeout=15)
    except Exception:  # noqa: BLE001 — diagnostics must never crash doctor
        agent_checks = []
    for chk in agent_checks:
        checks[f"bench_agent_{chk['agent']}"] = str(chk["status"])

    if emit_json:
        print(json.dumps(checks, indent=2))
    else:
        rows = [
            ("python_version", str(checks["python_version"])),
            (
                "server_extra_available",
                "available" if checks["server_extra_available"] else "unavailable",
            ),
            ("plugin_valid", "valid" if checks["plugin_valid"] else "invalid"),
            (
                "api_token_configured",
                "configured" if checks["api_token_configured"] else "unset",
            ),
            (
                "github_webhook_secret_configured",
                "configured" if checks["github_webhook_secret_configured"] else "unset",
            ),
            (
                "linear_webhook_secret_configured",
                "configured" if checks["linear_webhook_secret_configured"] else "unset",
            ),
            (
                "jira_webhook_secret_configured",
                "configured" if checks["jira_webhook_secret_configured"] else "unset",
            ),
            (
                "github_app_configured",
                "configured" if checks["github_app_configured"] else "unset",
            ),
            (
                "org_store_configured",
                "configured" if checks["org_store_configured"] else "unset",
            ),
            (
                "sso_configured",
                "configured" if checks["sso_configured"] else "unset",
            ),
            (
                "audit_log_configured",
                "configured" if checks["audit_log_configured"] else "unset",
            ),
        ]
        if checks["org_store_configured"]:
            rows.append(
                (
                    "org_store_healthy",
                    "healthy" if checks["org_store_healthy"] else "unreadable",
                )
            )
        for chk in agent_checks:
            detail = str(chk["detail"])[:72]
            rows.append(
                (
                    f"bench_agent_{chk['agent']}",
                    f"{chk['status']} ({detail})" if detail else str(chk["status"]),
                )
            )
        width = max(len(key) for key, _ in rows)
        print("Attestline Doctor")
        for key, value in rows:
            print(f"  {key:<{width}} : {value}")

    return 0 if plugin_valid else 1


def _parse_github_pr_target(target: str) -> tuple[str, int]:
    """Parse a GitHub PR target formatted as 'owner/repo#pr_number'."""
    repo_part, sep, pr_part = target.partition("#")
    owner, slash, repo = repo_part.partition("/")
    if not sep or not slash or not owner.strip() or not repo.strip() or not pr_part.strip():
        raise ValueError(
            f"Invalid GitHub target '{target}'. Expected format 'owner/repo#pr_number'."
        )
    try:
        pr_number = int(pr_part)
    except ValueError as exc:
        raise ValueError(
            f"Invalid GitHub PR number in target '{target}': '{pr_part}' is not an integer."
        ) from exc
    if pr_number <= 0:
        raise ValueError(
            f"Invalid GitHub PR number in target '{target}': must be a positive integer."
        )
    return repo_part, pr_number


def _run_publish(
    *,
    provider: str,
    target: str,
    body_file: Path,
    jira_base_url: str | None,
    dry_run: bool,
    emit_json: bool,
) -> int:
    """Publish a comment to GitHub, Linear, or Jira from a markdown/text body file."""
    if not body_file.is_file():
        print(f"Error: Body file '{body_file}' not found.", file=sys.stderr)
        return 2

    try:
        body = body_file.read_text(encoding="utf-8")
        result: PublishResult
        if provider == "github":
            repo_full_name, pr_number = _parse_github_pr_target(target)
            token = (
                None
                if dry_run
                else (os.environ.get("GITHUB_TOKEN") or os.environ.get("ATTESTLINE_GITHUB_TOKEN"))
            )
            result = publish_github_pr_comment(
                repo_full_name,
                pr_number,
                body,
                token=token,
                dry_run=dry_run,
            )
        elif provider == "linear":
            api_key = (
                None
                if dry_run
                else (
                    os.environ.get("LINEAR_API_KEY") or os.environ.get("ATTESTLINE_LINEAR_API_KEY")
                )
            )
            result = publish_linear_comment(
                target,
                body,
                api_key=api_key,
                dry_run=dry_run,
            )
        elif provider == "jira":
            resolved_base_url = (
                jira_base_url or os.environ.get("ATTESTLINE_JIRA_BASE_URL") or ""
            ).strip()
            if not resolved_base_url:
                print(
                    "Error: Missing Jira base URL. Pass --jira-base-url or set ATTESTLINE_JIRA_BASE_URL.",
                    file=sys.stderr,
                )
                return 2
            bearer_token = (
                None
                if dry_run
                else (
                    os.environ.get("JIRA_API_TOKEN") or os.environ.get("ATTESTLINE_JIRA_API_TOKEN")
                )
            )
            result = publish_jira_comment(
                resolved_base_url,
                target,
                body,
                bearer_token=bearer_token,
                dry_run=dry_run,
            )
        else:
            print(f"Error: Unsupported publish provider '{provider}'.", file=sys.stderr)
            return 2
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if emit_json:
        print(result.model_dump_json(indent=2))
    else:
        mode = "dry-run" if result.dry_run else "published"
        print(
            f"[{mode}] {result.provider} {result.target_id} -> {result.url} (status={result.status_code})"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "index":
        repo_path: Path = args.repo
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                "  Try: python3 -m attestline.cli index --repo . --json",
                file=sys.stderr,
            )
            return 2
        repo_map = index_repository(repo_path)
        payload = repo_map.model_dump_json(indent=2)
        if args.output is not None:
            args.output.write_text(payload + "\n", encoding="utf-8")
        if args.json or args.output is None:
            print(payload)
        return 0

    if args.command == "drift":
        prd_path: Path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --md",
        ):
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        report = check_spec_drift(
            prd_md,
            repo_map,
            prd_path=prd_path.as_posix(),
            repo_root=repo_path.resolve(),
        )
        if args.sarif:
            print(json.dumps(drift_report_to_sarif(report), indent=2))
        elif args.json:
            print(report.model_dump_json(indent=2))
        else:
            print(format_drift_report_markdown(report), end="")

        if args.fail_on_drift and report.findings:
            return 1
        return 0

    if args.command == "fix-prd":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli fix-prd --prd PRD.md --repo . --dry-run",
        ):
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        result = fix_prd_markdown(
            prd_md,
            repo_map,
            prd_path=prd_path.as_posix(),
            repo_root=repo_path.resolve(),
        )
        should_write = bool(args.write and not args.dry_run)
        if should_write:
            prd_path.write_text(result.updated_markdown, encoding="utf-8")
            result = result.model_copy(update={"applied": True})

        if args.json:
            print(result.model_dump_json(indent=2))
        else:
            print(result.updated_markdown, end="")
        return 0

    if args.command == "pr-impact":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli pr-impact --prd PROJECT_SPEC.md --repo . --base main",
        ):
            return 2
        if args.diff is not None and not args.diff.is_file():
            print(
                f"Error: Diff file '{args.diff}' not found.\n"
                "  Try: python3 -m attestline.cli pr-impact --prd PROJECT_SPEC.md --repo . --base main",
                file=sys.stderr,
            )
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        try:
            diff_text = _load_diff_text(args.diff, repo_path.resolve(), args.base)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        repo_map = index_repository(repo_path)
        impact = compute_pr_impact(
            prd_md,
            diff_text,
            repo_map,
            prd_path=prd_path.as_posix(),
            org_id=args.org_id,
        )
        if args.json:
            print(impact.model_dump_json(indent=2))
        else:
            print(impact.markdown_comment, end="")
        return 0

    if args.command == "canvas":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli canvas --prd PROJECT_SPEC.md --repo . --output canvas.html",
        ):
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        report = check_spec_drift(
            prd_md,
            repo_map,
            prd_path=prd_path.as_posix(),
            repo_root=repo_path.resolve(),
        )
        html_doc = render_split_pane_canvas(prd_md, repo_map, report)
        output_path: Path = args.output
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(html_doc, encoding="utf-8")
        if args.json:
            print(
                f'{{"output": "{output_path.as_posix()}", "status": "{report.status}", '
                f'"overall_score": {report.alignment_score.overall_score}}}'
            )
        else:
            print(
                f"Canvas written to {output_path.as_posix()} (score: {report.alignment_score.overall_score}/100)"
            )
        return 0

    if args.command == "checklist":
        repo_path = args.repo
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                "  Try: python3 -m attestline.cli checklist --repo .",
                file=sys.stderr,
            )
            return 2
        prd_md_opt: str | None = None
        if args.prd is not None:
            prd_path = args.prd
            if not prd_path.is_file():
                print(
                    f"Error: PRD file '{prd_path}' not found.\n"
                    "  Try: python3 -m attestline.cli checklist --repo . --prd PROJECT_SPEC.md",
                    file=sys.stderr,
                )
                return 2
            prd_md_opt = prd_path.read_text(encoding="utf-8")

        repo_map = index_repository(repo_path)
        checklist = generate_edge_case_checklist(
            repo_map,
            prd_markdown=prd_md_opt,
            repo_root=repo_path.resolve(),
        )
        output_text = checklist.model_dump_json(indent=2) if args.json else checklist.markdown
        if args.output is not None:
            output_path = args.output
            output_path.parent.mkdir(parents=True, exist_ok=True)
            content = output_text if output_text.endswith("\n") else output_text + "\n"
            output_path.write_text(content, encoding="utf-8")
        else:
            print(output_text, end="" if output_text.endswith("\n") else "\n")
        return 0

    if args.command == "validate-plugin":
        validation_result = validate_plugin_manifests(args.repo)
        if args.json:
            print(validation_result.model_dump_json(indent=2))
        else:
            status_str = "VALID" if validation_result.valid else "INVALID"
            print(
                f"Plugin: {validation_result.plugin_name} v{validation_result.version} [{status_str}] "
                f"({len(validation_result.checked_components)} components checked)"
            )
            for err in validation_result.errors:
                print(f"  ERROR: {err}", file=sys.stderr)
        return 0 if validation_result.valid else 1

    if args.command == "eval":
        bench = run_eval_benchmark()
        if args.json:
            print(bench.model_dump_json(indent=2))
        else:
            verdict = "PASS" if bench.passed else "FAIL"
            print(
                f"Eval Benchmark: {verdict} | Recall: {bench.recall * 100:.1f}% "
                f"({bench.detected_mismatches}/{bench.seeded_mismatches}) | "
                f"Fabricated Citations Caught: {bench.detected_fabricated_citations}/{bench.seeded_fabricated_citations} | "
                f"Unflagged Fabricated: {bench.unflagged_fabricated_citations}"
            )
            if bench.semantic is not None:
                sem_verdict = "PASS" if bench.semantic.passed else "FAIL"
                print(
                    f"Semantic Audit: {sem_verdict} | Claims Extracted: "
                    f"{bench.semantic.extracted_claims}/{bench.semantic.seeded_claims} | "
                    f"Fabricated Citations Caught: "
                    f"{bench.semantic.rejected_fabricated_citations}/"
                    f"{bench.semantic.seeded_fabricated_citations} | "
                    f"Coverage: {bench.semantic.coverage_score}%"
                )
        return 0 if bench.passed else 1

    if args.command == "eval-suite":
        suite = run_eval_suite()
        if args.json:
            print(suite.model_dump_json(indent=2))
        else:
            verdict = "PASS" if suite.passed else "FAIL"
            print(f"Eval Suite: {verdict} | {suite.cases_passed}/{suite.cases_total} cases")
            for case in suite.cases:
                mark = "PASS" if case.passed else "FAIL"
                print(f"  [{mark}] {case.name} — {case.detail}")
        return 0 if suite.passed else 1

    if args.command == "ticket-sync":
        body_path: Path = args.body_file
        repo_path = args.repo
        if not body_path.is_file():
            print(
                f"Error: Ticket body file '{body_path}' not found.\n"
                '  Try: python3 -m attestline.cli ticket-sync --id ENG-42 --title "Spec" --body-file ticket.md --repo .',
                file=sys.stderr,
            )
            return 2
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                '  Try: python3 -m attestline.cli ticket-sync --id ENG-42 --title "Spec" --body-file ticket.md --repo .',
                file=sys.stderr,
            )
            return 2

        description = body_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        sync_report = audit_ticket_against_repo(
            args.id,
            args.title,
            description,
            repo_map,
            provider=args.provider,
            repo_root=repo_path.resolve(),
        )
        if args.json:
            print(sync_report.model_dump_json(indent=2))
        else:
            print(sync_report.comment_markdown, end="")

        if args.fail_on_drift and sync_report.drift_report.findings:
            return 1
        return 0

    if args.command == "serve":
        if _run_server is None:
            print(
                "Error: server dependencies are not installed. "
                "Install with: pip install 'attestline[server]'",
                file=sys.stderr,
            )
            return 2
        try:
            _run_server(host=args.host, port=args.port)
        except (RuntimeError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        return 0

    if args.command == "mcp":
        run_mcp_server(allowed_workspace_root=args.workspace_root)
        return 0

    if args.command == "release-notes":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli release-notes --prd PROJECT_SPEC.md --repo . --base HEAD~1",
        ):
            return 2
        if args.diff_file is not None and not args.diff_file.is_file():
            print(
                f"Error: Diff file '{args.diff_file}' not found.\n"
                "  Try: python3 -m attestline.cli release-notes --prd PROJECT_SPEC.md --repo . --base HEAD~1",
                file=sys.stderr,
            )
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        resolved_repo = repo_path.resolve()
        try:
            diff_text = _load_diff_text(args.diff_file, resolved_repo, args.base)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        repo_map = index_repository(repo_path)
        release_report = generate_release_notes_and_coverage(
            prd_md,
            diff_text,
            repo_map,
            prd_path=prd_path.as_posix(),
            version=args.version,
            repo_root=resolved_repo,
        )
        output_text = (
            release_report.model_dump_json(indent=2) if args.json else release_report.markdown
        )
        if args.output is not None:
            output_path = args.output
            output_path.parent.mkdir(parents=True, exist_ok=True)
            content = output_text if output_text.endswith("\n") else output_text + "\n"
            output_path.write_text(content, encoding="utf-8")
        else:
            print(output_text, end="" if output_text.endswith("\n") else "\n")
        return 0

    if args.command == "flags":
        repo_path = args.repo
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                "  Try: python3 -m attestline.cli flags --repo . --json",
                file=sys.stderr,
            )
            return 2
        if args.prd is not None:
            prd_path = args.prd
            if not prd_path.is_file():
                print(
                    f"Error: PRD file '{prd_path}' not found.\n"
                    "  Try: python3 -m attestline.cli flags --repo . --prd PROJECT_SPEC.md",
                    file=sys.stderr,
                )
                return 2
            prd_md = prd_path.read_text(encoding="utf-8")
            flag_report = audit_feature_flags_and_rollout(prd_md, repo_path)
            if args.json:
                print(flag_report.model_dump_json(indent=2))
            else:
                print(
                    flag_report.markdown,
                    end="" if flag_report.markdown.endswith("\n") else "\n",
                )
            return 0

        flags = extract_feature_flags(repo_path)
        if args.json:
            print(json.dumps([f.model_dump() for f in flags], indent=2))
        elif not flags:
            print("No feature flags detected.")
        else:
            for flag in flags:
                print(f"{flag.flag_key} [{flag.provider}] ({flag.citation})")
        return 0

    if args.command == "federate":
        named_roots: list[tuple[str, Path]] = []
        for entry in args.repos:
            alias, sep, raw_path = entry.partition("=")
            clean_alias = alias.strip()
            clean_path = raw_path.strip()
            if not sep or not clean_alias or not clean_path:
                print(
                    f"Error: Invalid --repos entry '{entry}'. Expected alias=path.\n"
                    "  Try: python3 -m attestline.cli federate --repos api=./backend web=./frontend",
                    file=sys.stderr,
                )
                return 2
            root_dir = Path(clean_path)
            if not root_dir.is_dir():
                print(
                    f"Error: Repository directory '{root_dir}' for alias '{clean_alias}' does not exist.\n"
                    "  Try: python3 -m attestline.cli federate --repos api=./backend web=./frontend",
                    file=sys.stderr,
                )
                return 2
            named_roots.append((clean_alias, root_dir))

        federated_map = index_federated_repos(named_roots)
        if args.prd is not None:
            prd_path = args.prd
            if not prd_path.is_file():
                print(
                    f"Error: PRD file '{prd_path}' not found.\n"
                    "  Try: python3 -m attestline.cli federate --repos api=./backend --prd SPEC.md",
                    file=sys.stderr,
                )
                return 2
            prd_md = prd_path.read_text(encoding="utf-8")
            drift_report = annotate_federated_citations(
                check_spec_drift(
                    prd_md,
                    federated_map,
                    prd_path=prd_path.as_posix(),
                ),
                federated_map,
                [alias for alias, _root in named_roots],
            )
            if args.json:
                print(drift_report.model_dump_json(indent=2))
            else:
                print(format_drift_report_markdown(drift_report), end="")
            return 0

        if args.json:
            print(federated_map.model_dump_json(indent=2))
        else:
            print(
                f"Federated RepoMap ({len(named_roots)} repos): "
                f"{len(federated_map.models)} models, "
                f"{len(federated_map.routes)} routes, "
                f"{len(federated_map.telemetry)} telemetry, "
                f"{len(federated_map.adrs)} ADRs"
            )
        return 0

    if args.command == "telemetry-verify":
        repo_path = args.repo
        events_file: Path | None = args.events_file
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                "  Try: python3 -m attestline.cli telemetry-verify --repo . --events-file events.json",
                file=sys.stderr,
            )
            return 2
        if (events_file is None) == (args.source is None):
            print(
                "Error: Provide exactly one of --events-file or --source.\n"
                "  Try: python3 -m attestline.cli telemetry-verify --repo . --source langfuse",
                file=sys.stderr,
            )
            return 2
        if events_file is not None and not events_file.is_file():
            print(
                f"Error: Events file '{events_file}' not found.\n"
                "  Try: python3 -m attestline.cli telemetry-verify --repo . --events-file events.json",
                file=sys.stderr,
            )
            return 2
        try:
            if events_file is not None:
                events = _load_telemetry_events(events_file)
            else:
                events = [
                    e.model_dump()
                    for e in fetch_telemetry_events(args.source, limit=args.limit).events
                ]
        except ConnectorFetchError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            print(f"Error: Invalid telemetry events file '{events_file}': {exc}", file=sys.stderr)
            return 2
        repo_map = index_repository(repo_path)
        try:
            telemetry_report = verify_telemetry_samples(repo_map, events)
        except ValidationError as exc:
            print(
                f"Error: Invalid telemetry event in '{events_file or args.source}': {exc}",
                file=sys.stderr,
            )
            return 2
        if args.json:
            print(telemetry_report.model_dump_json(indent=2))
        else:
            print(
                telemetry_report.markdown,
                end="" if telemetry_report.markdown.endswith("\n") else "\n",
            )
        return 0

    if args.command == "github-app":
        try:
            if args.action == "manifest":
                if not args.webhook_url.strip():
                    print(
                        "Error: --webhook-url is required for the manifest action.\n"
                        "  Try: python3 -m attestline.cli github-app manifest --webhook-url https://pm.example.com/v1/webhooks/github",
                        file=sys.stderr,
                    )
                    return 2
                manifest = build_app_manifest(
                    name=args.name,
                    webhook_url=args.webhook_url,
                    redirect_url=args.redirect_url,
                    homepage_url=args.homepage_url,
                    public=args.public,
                )
                print(json.dumps(manifest, indent=2))
                return 0
            if args.action == "convert":
                creds = exchange_manifest_code(args.code, api_base=args.api_base)
                print(creds.model_dump_json(indent=2))
                return 0
            app_auth = default_github_app()
            if app_auth is None:
                print(
                    "Error: GitHub App is not configured. Set ATTESTLINE_GITHUB_APP_ID and ATTESTLINE_GITHUB_APP_PRIVATE_KEY.",
                    file=sys.stderr,
                )
                return 2
            if args.installation_id <= 0:
                print(
                    "Error: --installation-id is required for the token action.\n"
                    "  Try: python3 -m attestline.cli github-app token --installation-id 12345",
                    file=sys.stderr,
                )
                return 2
            token = app_auth.installation_token(args.installation_id)
            print(token.model_dump_json(indent=2))
            return 0
        except (GitHubAppError, ValueError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

    if args.command == "dashboard":
        repo_path = args.repo
        if not repo_path.is_dir():
            print(
                f"Error: Repository directory '{repo_path}' does not exist.\n"
                "  Try: python3 -m attestline.cli dashboard --repo . --prd PROJECT_SPEC.md",
                file=sys.stderr,
            )
            return 2
        resolved_repo = repo_path.resolve()
        prd_arg: Path = args.prd
        if not prd_arg.is_absolute() and (resolved_repo / prd_arg).is_file():
            prd_md = (resolved_repo / prd_arg).read_text(encoding="utf-8")
            prd_label = prd_arg.as_posix()
        elif prd_arg.is_file():
            prd_md = prd_arg.read_text(encoding="utf-8")
            prd_label = prd_arg.as_posix()
        else:
            prd_md = ""
            prd_label = prd_arg.as_posix()

        repo_map = index_repository(repo_path)
        flags = extract_feature_flags(repo_path)
        drift_report = check_spec_drift(
            prd_md,
            repo_map,
            prd_path=prd_label,
            repo_root=resolved_repo,
        )
        scope_coverage = compute_scope_coverage(prd_md, repo_map)
        checklist = generate_edge_case_checklist(
            repo_map,
            prd_markdown=prd_md or None,
            repo_root=resolved_repo,
        )
        summary = OrgDashboardSummary(
            repo_root=repo_map.repo_root,
            models_count=len(repo_map.models),
            routes_count=len(repo_map.routes),
            telemetry_count=len(repo_map.telemetry),
            adrs_count=len(repo_map.adrs),
            feature_flags_count=len(flags),
            alignment_score=drift_report.alignment_score.overall_score,
            scope_coverage_percent=scope_coverage.coverage_percent,
            p0_checklist_items=checklist.p0_count,
            status=drift_report.status,
        )
        if args.json:
            print(summary.model_dump_json(indent=2))
        else:
            print(
                "\n".join(
                    [
                        "## Attestline Org Alignment Dashboard",
                        f"- **Repo:** `{summary.repo_root}`",
                        (
                            f"- **Status:** `{summary.status}` "
                            f"(Alignment Score: **{summary.alignment_score}/100**, "
                            f"Scope Coverage: **{summary.scope_coverage_percent}%**)"
                        ),
                        (
                            f"- **Contracts:** {summary.models_count} models, "
                            f"{summary.routes_count} routes, "
                            f"{summary.telemetry_count} telemetry, "
                            f"{summary.adrs_count} ADRs, "
                            f"{summary.feature_flags_count} feature flags"
                        ),
                        f"- **P0 Checklist Items:** {summary.p0_checklist_items}",
                    ]
                )
            )
        return 0

    if args.command == "doctor":
        return _run_doctor(args.repo, emit_json=args.json)

    if args.command == "publish":
        return _run_publish(
            provider=args.provider,
            target=args.target,
            body_file=args.body_file,
            jira_base_url=args.jira_base_url,
            dry_run=args.dry_run,
            emit_json=args.json,
        )

    if args.command == "summarize":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli summarize --prd PROJECT_SPEC.md --repo .",
        ):
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        report = check_spec_drift(
            prd_md,
            repo_map,
            prd_path=prd_path.as_posix(),
            repo_root=repo_path.resolve(),
        )
        llm_client = None if args.offline else default_llm_client()
        pm_summary = summarize_drift_report(report, llm_client=llm_client)
        if args.json:
            print(pm_summary.model_dump_json(indent=2))
        else:
            print(pm_summary.narrative_markdown, end="")
            print()
        return 0

    if args.command == "semantic-audit":
        prd_path = args.prd
        repo_path = args.repo
        if not _require_prd_and_repo(
            prd_path,
            repo_path,
            "python3 -m attestline.cli semantic-audit --prd PROJECT_SPEC.md --repo .",
        ):
            return 2

        prd_md = prd_path.read_text(encoding="utf-8")
        repo_map = index_repository(repo_path)
        llm_client = None if args.offline else default_llm_client()
        semantic_report = audit_semantic_drift(
            prd_md,
            repo_map,
            prd_path=prd_path.as_posix(),
            repo_root=repo_path.resolve(),
            llm_client=llm_client,
            embedder=default_embedder(),
        )
        if args.json:
            print(semantic_report.model_dump_json(indent=2))
        else:
            print(format_semantic_report_markdown(semantic_report), end="")
        if args.fail_on_missing and semantic_report.missing_count > 0:
            return 1
        return 0

    if args.command == "audit":
        store = (
            FileAuditStore(Path(args.store).expanduser()) if args.store else default_audit_store()
        )
        if store is None:
            print(
                "Error: no audit log configured — set ATTESTLINE_AUDIT_LOG or pass --store.",
                file=sys.stderr,
            )
            return 2
        if args.limit < 1:
            print("Error: --limit must be at least 1.", file=sys.stderr)
            return 2
        try:
            records = store.query(
                org_id=args.org_id,
                event=args.event,
                since=args.since,
                limit=args.limit,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(
                json.dumps(
                    {"events": [e.model_dump(mode="json") for e in records]},
                    indent=2,
                )
            )
        else:
            for record in records:
                fields = " ".join(f"{k}={v}" for k, v in record.fields.items())
                print(
                    f"{record.timestamp}\t{record.event}"
                    f"\t{record.org_id or '-'}" + (f"\t{fields}" if fields else "")
                )
            if not records:
                print("(no audit events)")
        return 0

    if args.command == "audit-verify":
        store_path = args.store or os.environ.get("ATTESTLINE_AUDIT_LOG", "").strip()
        if not store_path:
            print(
                "Error: no audit log configured — set ATTESTLINE_AUDIT_LOG or pass --store.",
                file=sys.stderr,
            )
            return 2
        checkpoint_seq: int | None = None
        checkpoint_chain: str | None = None
        if args.checkpoint:
            seq_part, sep, chain_part = args.checkpoint.partition(":")
            try:
                checkpoint_seq = int(seq_part)
            except ValueError:
                checkpoint_seq = -1
            checkpoint_chain = chain_part.strip() or None
            if not sep or checkpoint_seq < 0 or checkpoint_chain is None:
                print(
                    "Error: --checkpoint must be SEQ:CHAIN (e.g. 42:9f86d08…).",
                    file=sys.stderr,
                )
                return 2
        verification = verify_audit_chain(
            Path(store_path).expanduser(),
            checkpoint_seq=checkpoint_seq,
            checkpoint_chain=checkpoint_chain,
        )
        if args.json:
            print(json.dumps(verification.model_dump(mode="json"), indent=2))
        else:
            if verification.ok:
                print(
                    f"Audit chain OK — {verification.chained_records} chained records verified"
                    + (
                        f" (seq {verification.first_seq}–{verification.last_seq})"
                        if verification.first_seq is not None
                        else ""
                    )
                    + (
                        f", {verification.unchained_records} pre-chain records"
                        if verification.unchained_records
                        else ""
                    )
                )
                if verification.last_seq is not None and verification.head_chain:
                    print(
                        f"head: {verification.last_seq}:{verification.head_chain}"
                        + (" (checkpoint confirmed)" if checkpoint_seq is not None else "")
                    )
            else:
                print(
                    f"AUDIT CHAIN FAILED — {verification.chained_records} chained records, "
                    f"{len(verification.errors)} anomalies:"
                )
                for error in verification.errors:
                    print(f"  {error}")
        return 0 if verification.ok else 1

    if args.command == "verdict":
        verdict_store = VerdictStore(Path(args.store).expanduser())
        if args.list:
            labels = verdict_store.labels()
            if not labels:
                print("(no verdicts recorded)")
            for label in labels:
                print(
                    f"{label.timestamp}\t{label.fingerprint}\t{label.verdict}"
                    + (f"\t{label.exception_category}" if label.exception_category else "")
                    + (f"\t{label.note}" if label.note else "")
                )
            return 0
        if args.export:
            try:
                rendered = export_labels(verdict_store.store_path, fmt=args.format)
            except ValueError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            if args.out:
                args.out.write_text(rendered, encoding="utf-8")
                print(f"Exported verdicts to {args.out}")
            else:
                print(rendered)
            return 0
        if args.submit:
            if not verdict_store.labels():
                print("(no verdicts recorded — nothing to submit)")
                return 0
            if not args.api_token:
                print(
                    "Error: --submit needs --api-token or ATTESTLINE_API_TOKEN",
                    file=sys.stderr,
                )
                return 2
            try:
                submission = submit_labels(
                    args.api_url,
                    args.api_token,
                    store_path=verdict_store.store_path,
                )
            except RuntimeError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            print(
                f"Submitted {submission.get('accepted', 0)} verdict(s) to {args.api_url} "
                f"(org {submission.get('org_id', '?')}, "
                f"received {submission.get('received_at', '?')})"
            )
            return 0
        if not args.verdict:
            if args.from_drift:
                if not args.from_drift.is_file():
                    print(
                        f"Error: report {args.from_drift} not found.",
                        file=sys.stderr,
                    )
                    return 2
                try:
                    findings = load_report_findings(args.from_drift)
                except (OSError, ValueError) as exc:
                    print(f"Error: cannot parse {args.from_drift}: {exc}", file=sys.stderr)
                    return 2
                if not findings:
                    print("(no findings in report)")
                for index, f in enumerate(findings):
                    print(
                        f"[{index}] {finding_fingerprint(f)}\t{f.category}"
                        f"\t{f.severity}\t{f.spec_reference}"
                        + (f" -> {f.code_citation}" if f.code_citation else "")
                    )
                return 0
            print(
                "Error: --verdict is required to record a label (or pass --list / --export).",
                file=sys.stderr,
            )
            return 2
        finding: DriftFinding | None = None
        fingerprint = args.fingerprint
        if args.from_drift:
            if args.index is None:
                print(
                    "Error: --from-drift requires --index to pick a finding.",
                    file=sys.stderr,
                )
                return 2
            if not args.from_drift.is_file():
                print(
                    f"Error: report {args.from_drift} not found.",
                    file=sys.stderr,
                )
                return 2
            try:
                findings = load_report_findings(args.from_drift)
            except (OSError, ValueError) as exc:
                print(f"Error: cannot parse {args.from_drift}: {exc}", file=sys.stderr)
                return 2
            if not 0 <= args.index < len(findings):
                print(
                    f"Error: --index {args.index} out of range "
                    f"({len(findings)} findings in {args.from_drift}).",
                    file=sys.stderr,
                )
                return 2
            finding = findings[args.index]
            fingerprint = finding_fingerprint(finding)
        if not fingerprint:
            print(
                "Error: pass --fingerprint <id> or --from-drift <report.json> --index N.",
                file=sys.stderr,
            )
            return 2
        try:
            recorded = make_verdict(
                fingerprint=fingerprint,
                verdict=args.verdict,
                exception_category=args.category,
                note=args.note,
                finding=finding,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        audit = default_audit_store()
        verdict_store.record(recorded, audit=audit)
        print(
            f"Recorded {recorded.verdict} verdict for finding {recorded.fingerprint}"
            + (f" ({recorded.exception_category})" if recorded.exception_category else "")
        )
        return 0

    if args.command == "export":
        org_backend = (args.backend or os.environ.get(ENV_ORG_BACKEND, "")).strip().lower()
        org_store_arg = (
            args.store
            if args.store is not None
            else (os.environ.get(ENV_PG_DSN, "") if org_backend == "postgres" else "")
            or os.environ.get(ENV_ORG_STORE, "")
            or str(DEFAULT_STORE_PATH)
        )
        registry: OrgStore | None = None
        try:
            registry = org_registry_for_path(
                org_store_arg if org_backend == "postgres" else Path(org_store_arg),
                args.backend,
            )
        except OrgRegistryError as exc:
            print(f"Warning: org store unavailable — {exc}", file=sys.stderr)
        art_backend = (
            (args.artifacts_backend or os.environ.get(ENV_ARTIFACT_BACKEND, "")).strip().lower()
        )
        art_store_arg = (
            args.artifacts_store
            if args.artifacts_store is not None
            else os.environ.get(ENV_ARTIFACT_STORE, "")
        )
        artifact_store: ArtifactStore | None = None
        try:
            artifact_store = artifact_store_for_path(art_store_arg or None, art_backend or "file")
        except (ArtifactStoreError, OSError) as exc:
            print(f"Warning: artifact store unavailable — {exc}", file=sys.stderr)
        audit_env = os.environ.get("ATTESTLINE_AUDIT_LOG", "").strip()
        audit_path = args.audit_store or (Path(audit_env) if audit_env else None)
        audit_paths = []
        if audit_path is not None:
            audit_paths = [
                audit_path.with_name(audit_path.name + ".1"),
                audit_path,
            ]
        exported = export_bundle(
            org_store=registry,
            artifact_store=artifact_store,
            audit_paths=audit_paths,
            verdict_path=Path(args.verdict_store).expanduser(),
            out_dir=Path(args.out),
            org_id=args.org_id,
        )
        if args.json:
            print(exported.model_dump_json(indent=2, by_alias=True))
        else:
            print(f"Exported to {args.out}:")
            for name, component in exported.components.items():
                print(
                    f"  {name}\t{component.file}\t{component.records} records"
                    f"\t{component.sha256[:12]}…"
                )
            for skipped_item in exported.skipped:
                print(f"  skipped: {skipped_item}")
        return 0

    if args.command == "orgs":
        org_backend = (args.backend or os.environ.get(ENV_ORG_BACKEND, "")).strip().lower()
        store_arg = (
            args.store
            if args.store is not None
            else (os.environ.get(ENV_PG_DSN, "") if org_backend == "postgres" else "")
            or os.environ.get(ENV_ORG_STORE, "")
            or str(DEFAULT_STORE_PATH)
        )
        # Path() would collapse the "://" in a Postgres DSN, so the store
        # argument only becomes a Path for the file/sqlite backends.
        store_path = store_arg if org_backend == "postgres" else Path(store_arg)
        try:
            registry = org_registry_for_path(store_path, args.backend)
            if args.action == "migrate":
                if args.to is None or args.to_store is None:
                    print(
                        "Error: --to and --to-store are required for the "
                        "migrate action.\n"
                        "  Try: python3 -m attestline.cli orgs migrate --to "
                        "sqlite --to-store .attestline/orgs.db",
                        file=sys.stderr,
                    )
                    return 2
                dest = org_registry_for_path(
                    args.to_store if args.to == "postgres" else Path(args.to_store),
                    args.to,
                )
                imported = migrate_registry(registry, dest)
                if args.json:
                    print(
                        json.dumps(
                            {
                                "orgs_imported": imported,
                                "from_store": str(registry.store_path),
                                "to_backend": args.to,
                                "to_store": str(dest.store_path),
                            },
                            indent=2,
                        )
                    )
                else:
                    print(
                        f"Migrated {imported} org(s) "
                        f"{registry.store_path} -> {dest.store_path} ({args.to})"
                    )
                return 0
            if args.action == "create":
                if not args.name.strip():
                    print(
                        "Error: --name is required for the create action.\n"
                        "  Try: python3 -m attestline.cli orgs create --name Acme",
                        file=sys.stderr,
                    )
                    return 2
                org, api_key = registry.create_org(args.name, org_id=args.org_id or None)
                if args.json:
                    print(
                        json.dumps(
                            {
                                "org": org.model_dump(mode="json"),
                                "api_key": api_key,
                            },
                            indent=2,
                        )
                    )
                else:
                    print(f"Created org {org.org_id} ({org.name})")
                    print(f"API key (shown once): {api_key}")
                return 0
            if args.action == "list":
                orgs = registry.list_orgs()
                if args.json:
                    print(
                        json.dumps(
                            {"orgs": [o.model_dump(mode="json") for o in orgs]},
                            indent=2,
                        )
                    )
                else:
                    for o in orgs:
                        active = sum(1 for k in o.keys if not k.revoked)
                        print(
                            f"{o.org_id}\t{o.name}\t{active} active key(s)"
                            f"\t{len(o.workspace_roots)} root(s)"
                            f"\t{len(o.github_orgs)} sso-org(s)"
                            f"\t{len(o.sso_members)} sso-member(s)"
                        )
                    if not orgs:
                        print("(no organizations)")
                return 0
            if args.action == "show":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the show action.",
                        file=sys.stderr,
                    )
                    return 2
                shown = registry.get_org(args.org_id)
                if shown is None:
                    print(
                        f"Error: org {args.org_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                if args.json:
                    print(json.dumps(shown.model_dump(mode="json"), indent=2))
                else:
                    print(f"{shown.org_id}\t{shown.name}\tcreated {shown.created_at}")
                    if shown.workspace_roots:
                        print("roots:")
                        for root in shown.workspace_roots:
                            print(f"  {root}")
                    print(
                        "github_orgs: " + (", ".join(shown.github_orgs) or "(none — SSO disabled)")
                    )
                    print("keys:")
                    for key in shown.keys:
                        status = "revoked" if key.revoked else "active"
                        used = key.last_used_at or "never"
                        print(
                            f"  {key.key_id}\t{key.role}\t{status}"
                            f"\tcreated {key.created_at}\tlast used {used}"
                            + (f"\t{key.label}" if key.label else "")
                        )
                    if not shown.keys:
                        print("  (none)")
                    print("sso members:")
                    for member in shown.sso_members:
                        print(
                            f"  {member.subject}\tfirst {member.first_seen_at}"
                            f"\tlast {member.last_seen_at}"
                            f"\t{member.sign_in_count} sign-in(s)"
                        )
                    if not shown.sso_members:
                        print("  (none)")
                    quota = shown.monthly_request_quota
                    print(
                        f"usage: {shown.usage_count} metered request(s)"
                        f" this month ({shown.usage_period or '—'})"
                        f" — quota {quota or 'unlimited'}"
                        f" — plan {shown.plan}"
                    )
                return 0
            if args.action == "issue-key":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the issue-key action.",
                        file=sys.stderr,
                    )
                    return 2
                api_key = registry.issue_key(args.org_id, label=args.label, role=args.role)
                if args.json:
                    print(
                        json.dumps(
                            {"org_id": args.org_id, "api_key": api_key},
                            indent=2,
                        )
                    )
                else:
                    print(f"API key for {args.org_id} (shown once): {api_key}")
                return 0
            if args.action in {"add-root", "remove-root"}:
                if not args.org_id or not args.root:
                    print(
                        f"Error: --org-id and --root are required for the {args.action} action.",
                        file=sys.stderr,
                    )
                    return 2
                if args.action == "add-root":
                    org = registry.add_workspace_root(args.org_id, args.root)
                else:
                    org = registry.remove_workspace_root(args.org_id, args.root)
                if args.json:
                    print(json.dumps(org.model_dump(mode="json"), indent=2))
                else:
                    print(f"{args.action} {args.org_id}: roots now {org.workspace_roots}")
                return 0
            if args.action == "set-github-orgs":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the "
                        "set-github-orgs action.\n"
                        "  Try: python3 -m attestline.cli orgs set-github-orgs "
                        "--org-id acme --github-org my-company",
                        file=sys.stderr,
                    )
                    return 2
                org = registry.set_github_orgs(args.org_id, list(args.github_org))
                if args.json:
                    print(json.dumps(org.model_dump(mode="json"), indent=2))
                else:
                    print(
                        f"{args.org_id}: GitHub SSO allowlist now "
                        f"{org.github_orgs or '(empty — SSO disabled)'}"
                    )
                return 0
            if args.action == "set-quota":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the "
                        "set-quota action.\n"
                        "  Try: python3 -m attestline.cli orgs set-quota "
                        "--org-id acme --quota 10000",
                        file=sys.stderr,
                    )
                    return 2
                if args.quota is None:
                    print(
                        "Error: --quota is required for the set-quota action.",
                        file=sys.stderr,
                    )
                    return 2
                org = registry.set_monthly_quota(args.org_id, args.quota)
                if args.json:
                    print(json.dumps(org.model_dump(mode="json"), indent=2))
                else:
                    quota = org.monthly_request_quota
                    print(
                        f"{args.org_id}: monthly request quota now "
                        + (str(quota) if quota else "unlimited")
                    )
                return 0
            if args.action == "set-plan":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the "
                        "set-plan action.\n"
                        "  Try: python3 -m attestline.cli orgs set-plan "
                        "--org-id acme --plan team",
                        file=sys.stderr,
                    )
                    return 2
                if args.plan is None:
                    print(
                        "Error: --plan is required for the set-plan action.",
                        file=sys.stderr,
                    )
                    return 2
                org = registry.set_plan(args.org_id, args.plan)
                if args.json:
                    print(json.dumps(org.model_dump(mode="json"), indent=2))
                else:
                    print(f"{args.org_id}: plan now {org.plan}")
                return 0
            if args.action == "revoke-key":
                if not args.key_id:
                    print(
                        "Error: --key-id is required for the revoke-key action.",
                        file=sys.stderr,
                    )
                    return 2
                if not registry.revoke_key(args.key_id):
                    print(
                        f"Error: key id {args.key_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                print(f"Revoked key {args.key_id}")
                return 0
            if args.action == "delete":
                if not args.org_id:
                    print(
                        "Error: --org-id is required for the delete action.\n"
                        "  Try: python3 -m attestline.cli orgs delete "
                        "--org-id acme --purge",
                        file=sys.stderr,
                    )
                    return 2
                target = registry.get_org(args.org_id)
                if target is None:
                    print(f"Error: org {args.org_id!r} not found.", file=sys.stderr)
                    return 2
                astore = default_artifact_store()
                purged = (0, 0)
                if astore is not None:
                    remaining = len(astore.list_artifacts(target.org_id)) + len(
                        astore.list_field_defs(target.org_id)
                    )
                    if remaining and not args.purge:
                        print(
                            f"Error: org {target.org_id!r} owns {remaining} "
                            "artifact/field record(s). Re-run with --purge to "
                            "delete them, or they will be orphaned.",
                            file=sys.stderr,
                        )
                        return 2
                    purged = purge_org_artifacts(astore, target.org_id)
                removed = registry.delete_org(target.org_id)
                if removed is None:
                    print(f"Error: org {args.org_id!r} not found.", file=sys.stderr)
                    return 2
                if args.json:
                    print(
                        json.dumps(
                            {
                                "org_deleted": removed.org_id,
                                "keys_retired": len(removed.keys),
                                "artifacts_deleted": purged[0],
                                "field_defs_deleted": purged[1],
                            },
                            indent=2,
                        )
                    )
                else:
                    print(
                        f"Deleted org {removed.org_id} "
                        f"({len(removed.keys)} key(s) retired, "
                        f"{purged[0]} artifact(s) + {purged[1]} field def(s) purged)"
                    )
                return 0
        except OrgRegistryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        return 2

    if args.command == "artifacts":
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        org_id = args.org_id or os.environ.get("ATTESTLINE_ORG_ID", "") or (DEFAULT_ORG_ID)
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2

        def _emit(art: Any) -> None:
            if args.json:
                print(json.dumps(art.model_dump(mode="json"), indent=2))
            else:
                print(
                    f"{art.artifact_id}\t{art.kind}\t{art.title}"
                    + (f"\t[{art.product}]" if art.product else "")
                )
                for link in art.links:
                    verified = " (verified)" if link.verified_at else ""
                    print(f"  {link.kind}: {link.ref}{verified}")

        def _parse_attrs() -> dict[str, str] | None:
            if not args.attr:
                return None
            out: dict[str, str] = {}
            for pair in args.attr:
                if "=" not in pair:
                    print(
                        f"Error: --attr expects key=value, got {pair!r}.",
                        file=sys.stderr,
                    )
                    return None
                k, v = pair.split("=", 1)
                out[k.strip()] = v
            return out

        try:
            if args.action == "create":
                if not args.kind or not args.title.strip():
                    print(
                        "Error: --kind and --title are required for the "
                        "create action.\n"
                        "  Try: python3 -m attestline.cli artifacts create "
                        "--org-id acme --kind requirement --title '...'",
                        file=sys.stderr,
                    )
                    return 2
                attrs = _parse_attrs()
                if attrs is None and args.attr:
                    return 2
                if attrs is not None:
                    attrs = coerce_attrs_for_fields(
                        astore.list_field_defs(org_id),
                        args.product or "",
                        attrs,
                    )
                art = astore.create_artifact(
                    org_id,
                    args.kind,
                    args.title.strip(),
                    body=args.body or "",
                    product=args.product or "",
                    attrs=attrs,
                    created_by="cli",
                )
                _emit(art)
                return 0
            if args.action == "list":
                arts = astore.list_artifacts(org_id, kind=args.kind, product=args.product)
                if args.json:
                    print(
                        json.dumps(
                            {"artifacts": [a.model_dump(mode="json") for a in arts]},
                            indent=2,
                        )
                    )
                else:
                    for a in arts:
                        print(
                            f"{a.artifact_id}\t{a.kind}\t{a.title}"
                            + (f"\t[{a.product}]" if a.product else "")
                            + f"\t{len(a.links)} link(s)"
                        )
                    if not arts:
                        print("(no artifacts)")
                return 0
            if (
                args.action in ("show", "update", "link", "unlink", "delete")
                and not args.artifact_id
            ):
                print(
                    f"Error: --artifact-id is required for the {args.action} action.",
                    file=sys.stderr,
                )
                return 2
            if args.action == "show":
                shown_art = astore.get_artifact(org_id, args.artifact_id)
                if shown_art is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                _emit(shown_art)
                if not args.json and shown_art.body:
                    print(f"\n{shown_art.body}")
                return 0
            if args.action == "update":
                attrs = _parse_attrs()
                if attrs is None and args.attr:
                    return 2
                if attrs is not None:
                    prior_art = astore.get_artifact(org_id, args.artifact_id)
                    # Distinguish omitted --product (keep current
                    # product's defs) from explicit "" (org-wide).
                    target_product = (
                        args.product
                        if args.product is not None
                        else (prior_art.product if prior_art is not None else "")
                    )
                    attrs = coerce_attrs_for_fields(
                        astore.list_field_defs(org_id),
                        target_product,
                        attrs,
                    )
                updated = astore.update_artifact(
                    org_id,
                    args.artifact_id,
                    title=args.title.strip() or None,
                    body=args.body,
                    product=args.product,
                    attrs=attrs,
                )
                if updated is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                _emit(updated)
                return 0
            if args.action == "link":
                if not args.link_kind or not args.ref:
                    print(
                        "Error: --link-kind and --ref are required for the link action.",
                        file=sys.stderr,
                    )
                    return 2
                link = EvidenceLink(kind=args.link_kind, ref=args.ref, note=args.note)
                if args.verify:
                    try:
                        vroot = Path(args.repo_root).resolve() if args.repo_root else None
                        vmap = index_repository(vroot) if vroot else None
                        link = link.model_copy(
                            update={
                                "verified_at": verify_evidence_link(
                                    astore,
                                    org_id,
                                    link,
                                    repo_map=vmap,
                                    repo_root=vroot,
                                )
                            }
                        )
                    except ArtifactStoreError as exc:
                        print(f"Error: {exc}", file=sys.stderr)
                        return 2
                linked = astore.add_link(org_id, args.artifact_id, link)
                if linked is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                _emit(linked)
                return 0
            if args.action == "unlink":
                if not args.link_kind or not args.ref:
                    print(
                        "Error: --link-kind and --ref are required for the unlink action.",
                        file=sys.stderr,
                    )
                    return 2
                unlinked = astore.remove_link(org_id, args.artifact_id, args.link_kind, args.ref)
                if unlinked is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                _emit(unlinked)
                return 0
            if args.action == "ingest":
                if not args.file:
                    print(
                        "Error: --file is required for the ingest action.",
                        file=sys.stderr,
                    )
                    return 2
                ingest_path = Path(args.file)
                if not ingest_path.is_file():
                    print(
                        f"Error: feedback file {args.file!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                fmt = args.format or format_for_filename(ingest_path.name)
                if fmt is None:
                    print(
                        f"Error: cannot infer format from {ingest_path.name!r} — pass --format.",
                        file=sys.stderr,
                    )
                    return 2
                try:
                    items = parse_feedback(ingest_path.read_text(encoding="utf-8"), fmt)
                except (IngestError, OSError) as exc:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 2
                # Validate the whole batch against field definitions
                # before persisting — a mid-batch failure must not leave
                # a partial import that duplicates on retry.
                # Default attrs satisfy org-wide required field
                # definitions; per-item attrs take precedence.
                default_attrs = _parse_attrs()
                if default_attrs is None and args.attr:
                    return 2
                ingest_product = args.product or ""
                ingest_defs = astore.list_field_defs(org_id)
                if default_attrs is not None:
                    default_attrs = coerce_attrs_for_fields(
                        ingest_defs, ingest_product, default_attrs
                    )
                prepared: list[tuple[Any, dict[str, Any]]] = []
                try:
                    for item in items:
                        attrs = dict(default_attrs or {})
                        attrs.update(item["attrs"])
                        attrs["ingest_format"] = fmt
                        attrs["ingested_from"] = ingest_path.name
                        attrs = coerce_attrs_for_fields(ingest_defs, ingest_product, attrs)
                        validate_attrs_against_fields(
                            effective_fields(ingest_defs, ingest_product),
                            attrs,
                            enforce_required=True,
                        )
                        prepared.append((item, attrs))
                except FieldDefinitionError as exc:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 2
                created_ids: list[str] = []
                for item, attrs in prepared:
                    art = astore.create_artifact(
                        org_id,
                        "source",
                        item["title"],
                        body=item["body"],
                        product=ingest_product,
                        attrs=attrs,
                        created_by="ingest",
                    )
                    created_ids.append(art.artifact_id)
                if args.json:
                    print(
                        json.dumps(
                            {"created": len(created_ids), "artifact_ids": created_ids}, indent=2
                        )
                    )
                else:
                    print(f"ingested {len(created_ids)} source artifact(s) from {ingest_path.name}")
                    for cid in created_ids:
                        print(f"  {cid}")
                return 0
            if args.action in ("score", "scores"):
                if args.action == "score":
                    if not args.artifact_id:
                        print(
                            "Error: --artifact-id is required for the score action.",
                            file=sys.stderr,
                        )
                        return 2
                    sart = astore.get_artifact(org_id, args.artifact_id)
                    if sart is None:
                        print(
                            f"Error: artifact {args.artifact_id!r} not found.",
                            file=sys.stderr,
                        )
                        return 2
                    scored = score_artifact(
                        sart.artifact_id,
                        sart.attrs,
                        link_count=len(sart.links),
                        verified_links=sum(1 for link in sart.links if link.verified_at),
                    )
                    if args.json:
                        _emit(scored)
                    else:
                        if scored.score is None:
                            print(
                                f"{scored.artifact_id}\tnot scorable "
                                f"(missing: {', '.join(scored.missing)})"
                            )
                        else:
                            print(
                                f"{scored.artifact_id}\tscore={scored.score}\t"
                                + " ".join(f"{k}={v:g}" for k, v in scored.factors.items())
                                + f"\t{scored.verified_links}/"
                                f"{scored.link_count} links verified"
                            )
                    return 0
                arts = astore.list_artifacts(org_id, kind=args.kind, product=args.product)
                ranked = sorted(
                    (
                        score_artifact(
                            a.artifact_id,
                            a.attrs,
                            link_count=len(a.links),
                            verified_links=sum(1 for link in a.links if link.verified_at),
                        )
                        for a in arts
                    ),
                    key=lambda sc: (sc.score is not None, sc.score or 0),
                    reverse=True,
                )
                if args.json:
                    print(
                        json.dumps(
                            [r.model_dump(mode="json") for r in ranked],
                            indent=2,
                        )
                    )
                else:
                    for r in ranked:
                        line = (
                            f"{r.artifact_id}\t"
                            + (
                                f"score={r.score}"
                                if r.score is not None
                                else f"not scorable (missing: {', '.join(r.missing)})"
                            )
                            + f"\t{r.verified_links}/{r.link_count} verified"
                        )
                        print(line)
                return 0
            if args.action == "experiment":
                if not args.artifact_id:
                    print(
                        "Error: --artifact-id is required for experiment.",
                        file=sys.stderr,
                    )
                    return 2
                eart = astore.get_artifact(org_id, args.artifact_id)
                if eart is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                emap: RepoMap | None = None
                eroot: Path | None = None
                if args.repo_root:
                    eroot = Path(args.repo_root).resolve()
                    if not eroot.is_dir():
                        print(
                            f"Error: repo root {args.repo_root!r} not found.",
                            file=sys.stderr,
                        )
                        return 2
                    emap = index_repository(eroot)
                erep = compute_experiment(eart, repo_map=emap, repo_root=eroot)
                if args.json:
                    print(json.dumps(erep.model_dump(mode="json"), indent=2))
                else:
                    print(f"{erep.artifact_id}\t{erep.status}\t{erep.detail}")
                    for site in erep.flag_sites:
                        print(f"  flag:{erep.flag_key}\t{site}")
                    for m in erep.metrics_indexed:
                        print(f"  metric:{m}\tindexed")
                    for m in erep.metrics_missing:
                        print(f"  metric:{m}\tnot-indexed")
                return 0
            if args.action == "readiness":
                if not args.artifact_id:
                    print(
                        "Error: --artifact-id is required for readiness.",
                        file=sys.stderr,
                    )
                    return 2
                rart = astore.get_artifact(org_id, args.artifact_id)
                if rart is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                rmap2: RepoMap | None = None
                rroot2: Path | None = None
                if args.repo_root:
                    rroot2 = Path(args.repo_root).resolve()
                    if not rroot2.is_dir():
                        print(
                            f"Error: repo root {args.repo_root!r} not found.",
                            file=sys.stderr,
                        )
                        return 2
                    rmap2 = index_repository(rroot2)
                rdy = compute_readiness(
                    astore,
                    org_id,
                    rart,
                    repo_map=rmap2,
                    repo_root=rroot2,
                )
                if args.json:
                    print(json.dumps(rdy.model_dump(mode="json"), indent=2))
                else:
                    print(f"{rdy.artifact_id}\t{rdy.kind}\t{rdy.verdict}\t{rdy.counts}")
                    for rq in rdy.requirements:
                        ev = f"v{rq.verified_links} s{rq.stale_links} i{rq.inferred_links}"
                        score = f" score={rq.score}" if rq.score is not None else " score=-"
                        print(f"  {rq.artifact_id}\t{rq.status}\t{ev}{score}\t{rq.title}")
                return 0
            if args.action == "supersede":
                if not args.artifact_id or not args.superseded_by:
                    print(
                        "Error: --artifact-id and --superseded-by are required for supersede.",
                        file=sys.stderr,
                    )
                    return 2
                try:
                    old_dec, new_dec = supersede_decision(
                        astore,
                        org_id,
                        args.artifact_id,
                        args.superseded_by,
                    )
                except ArtifactStoreError as exc:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 2
                if args.json:
                    print(
                        json.dumps(
                            {
                                "old": old_dec.model_dump(mode="json"),
                                "new": new_dec.model_dump(mode="json"),
                            },
                            indent=2,
                        )
                    )
                else:
                    print(f"{old_dec.artifact_id}\tsuperseded\t-> {new_dec.artifact_id}")
                return 0
            if args.action == "decisions":
                dlog = decision_log(astore, org_id, product=args.product or "")
                if args.json:
                    print(json.dumps(dlog.model_dump(mode="json"), indent=2))
                else:
                    print(f"{dlog.org_id}\t{dlog.counts}")
                    for e in dlog.entries:
                        chain = ""
                        if e.superseded_by:
                            chain = f" -> {e.superseded_by}"
                        elif e.supersedes:
                            chain = f" <- {', '.join(e.supersedes)}"
                        print(f"  {e.artifact_id}\t{e.status}\t{e.title}{chain}")
                return 0
            if args.action == "freshness":
                if not args.artifact_id:
                    print(
                        "Error: --artifact-id is required for freshness.",
                        file=sys.stderr,
                    )
                    return 2
                fart = astore.get_artifact(org_id, args.artifact_id)
                if fart is None:
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                fmap: RepoMap | None = None
                froot: Path | None = None
                if args.repo_root:
                    froot = Path(args.repo_root).resolve()
                    if not froot.is_dir():
                        print(
                            f"Error: repo root {args.repo_root!r} not found.",
                            file=sys.stderr,
                        )
                        return 2
                    fmap = index_repository(froot)
                results = [
                    check_link_freshness(
                        astore,
                        org_id,
                        link,
                        repo_map=fmap,
                        repo_root=froot,
                    )
                    for link in fart.links
                ]
                counts: dict[str, int] = {}
                for fr in results:
                    counts[fr.status] = counts.get(fr.status, 0) + 1
                    if args.json:
                        continue
                    detail = f" — {fr.detail}" if fr.detail else ""
                    print(f"{fr.link.kind}:{fr.link.ref}\t{fr.status}{detail}")
                if args.json:
                    print(
                        json.dumps(
                            {
                                "artifact_id": fart.artifact_id,
                                "counts": counts,
                                "links": [fr.model_dump(mode="json") for fr in results],
                            },
                            indent=2,
                        )
                    )
                else:
                    fsummary = "  ".join(f"{k}={v}" for k, v in sorted(counts.items()))
                    print(f"{fart.artifact_id}\t{fsummary}")
                return 0
            if args.action == "field-list":
                # Pass --product verbatim: None lists every product's
                # defs, "" lists org-wide defs only.
                defs = astore.list_field_defs(org_id, product=args.product)
                if args.json:
                    print(
                        json.dumps(
                            [f.model_dump(mode="json") for f in defs],
                            indent=2,
                        )
                    )
                else:
                    for fdef in defs:
                        scope = f" [{fdef.product}]" if fdef.product else ""
                        req = " required" if fdef.required else ""
                        opts = f" options={','.join(fdef.options)}" if fdef.options else ""
                        print(
                            f"{fdef.key}{scope}\t{fdef.field_type}{req}"
                            f"{opts}\t{fdef.label or fdef.description}"
                        )
                    if not defs:
                        print("No field definitions.")
                return 0
            if args.action == "field-set":
                if not args.field_key:
                    print(
                        "Error: --field-key is required for field-set.",
                        file=sys.stderr,
                    )
                    return 2
                options = [o.strip() for o in args.field_options.split(",") if o.strip()]
                field = FieldDefinition(
                    org_id=org_id,
                    product=args.product or "",
                    key=args.field_key,
                    label=args.field_label,
                    field_type=args.field_type,
                    options=options,
                    required=args.field_required,
                    description=args.field_desc,
                )
                try:
                    saved = astore.upsert_field_def(field)
                except FieldDefinitionError as exc:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 2
                if args.json:
                    print(json.dumps(saved.model_dump(mode="json"), indent=2))
                else:
                    print(
                        f"Field {saved.key} ({saved.field_type}) "
                        f"set for org {saved.org_id}"
                        + (f" product {saved.product}" if saved.product else "")
                    )
                return 0
            if args.action == "field-delete":
                if not args.field_key:
                    print(
                        "Error: --field-key is required for field-delete.",
                        file=sys.stderr,
                    )
                    return 2
                if not astore.delete_field_def(org_id, args.product or "", args.field_key):
                    print(
                        f"Error: field {args.field_key!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                print(f"Deleted field {args.field_key}")
                return 0
            if args.action == "delete":
                if not astore.delete_artifact(org_id, args.artifact_id):
                    print(
                        f"Error: artifact {args.artifact_id!r} not found.",
                        file=sys.stderr,
                    )
                    return 2
                print(f"Deleted artifact {args.artifact_id}")
                return 0
        except FieldDefinitionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        return 2

    if args.command == "prd":
        if args.prd_action != "draft":
            return 2
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        org_id = args.org_id or os.environ.get("ATTESTLINE_ORG_ID", "") or (DEFAULT_ORG_ID)
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        llm = default_llm_client() if args.llm else None
        draft = draft_prd(astore, org_id, product=args.product or "", llm_client=llm)
        if args.out:
            Path(args.out).write_text(draft.markdown, encoding="utf-8")
            print(
                f"Wrote PRD draft ({draft.method}, "
                f"{draft.artifact_count} artifacts, "
                f"{draft.verified_link_count} verified links) -> {args.out}"
            )
            return 0
        if args.json:
            print(json.dumps(draft.model_dump(mode="json"), indent=2))
        else:
            print(draft.markdown, end="")
        return 0

    if args.command == "handoff":
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        org_id = args.org_id or os.environ.get("ATTESTLINE_ORG_ID", "") or (DEFAULT_ORG_ID)
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        gateway = default_keelway_gateway()
        if gateway is None:
            print(
                "Error: Keelway gateway is not configured — set "
                "ATTESTLINE_KEELWAY_URL and ATTESTLINE_KEELWAY_TOKEN",
                file=sys.stderr,
            )
            return 2
        tool = (args.tool or "").strip() or configured_keelway_tool()
        extra: dict[str, Any] = {}
        for pair in args.arg:
            key, sep, val = pair.partition("=")
            if not sep or not key.strip():
                print(
                    f"Error: --arg expects KEY=VALUE, got {pair!r}",
                    file=sys.stderr,
                )
                return 2
            try:
                extra[key.strip()] = json.loads(val)
            except json.JSONDecodeError:
                extra[key.strip()] = val
        try:
            receipt = handoff_requirement(
                astore,
                org_id,
                args.artifact_id,
                gateway=gateway,
                tool=tool,
                extra_arguments=extra or None,
                gateway_label=(gateway.endpoint if hasattr(gateway, "endpoint") else ""),
            )
        except (ArtifactStoreError, HandoffError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(receipt.model_dump(mode="json"), indent=2))
        else:
            print(
                f"{receipt.artifact_id}\t{receipt.status}\t{receipt.tool}\ttrace={receipt.trace_id}"
            )
            if receipt.detail:
                print(f"  {receipt.detail}")
        return 0 if receipt.status == "dispatched" else 1

    if args.command == "roadmap":
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        org_id = args.org_id or os.environ.get("ATTESTLINE_ORG_ID", "") or (DEFAULT_ORG_ID)
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        view = compute_roadmap(astore, org_id, product=args.product or "")
        if args.json:
            print(json.dumps(view.model_dump(mode="json"), indent=2))
            return 0
        print(f"{view.org_id}\titems={len(view.items)}\t{view.counts}")
        for ritem in view.items:
            rel = f" -> {ritem.release_title}" if ritem.release_title else ""
            reqs = ", ".join(r.title for r in ritem.requirements)
            score_txt = f"score={ritem.score}" if ritem.score is not None else "unscored"
            print(
                f"  [{ritem.horizon}] {ritem.artifact_id}\t{ritem.title}"
                f"{rel}\t{score_txt}\tverified={ritem.verified_links}/"
                f"{ritem.link_count}"
            )
            if reqs:
                print(f"      reqs: {reqs}")
        return 0

    if args.command == "onboard":
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        org_id = args.org_id or os.environ.get("ATTESTLINE_ORG_ID", "") or (DEFAULT_ORG_ID)
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        ostat = compute_onboarding(astore, org_id)
        if args.json:
            print(json.dumps(ostat.model_dump(mode="json"), indent=2))
            return 0
        print(f"{ostat.org_id}\t{ostat.complete}/{ostat.total} steps")
        for step in ostat.steps:
            mark = "x" if step.done else " "
            detail = f"\t{step.detail}" if step.detail else ""
            print(f"  [{mark}] {step.label}{detail}")
        if ostat.next_step:
            print(f"next: {ostat.next_step}")
            print(f"  {ostat.next_command}")
        return 0

    if args.command == "demo":
        art_backend = (
            args.backend
            or os.environ.get(ENV_ARTIFACT_BACKEND, "")
            or os.environ.get(ENV_ORG_BACKEND, "")
        ).strip().lower() or "file"
        store_arg = args.store if args.store is not None else os.environ.get(ENV_ARTIFACT_STORE, "")
        if not store_arg and art_backend == "postgres":
            store_arg = os.environ.get(ENV_PG_DSN, "") or os.environ.get(ENV_ORG_STORE, "")
        store_path = (
            store_arg if art_backend == "postgres" else Path(store_arg) if store_arg else None
        )
        try:
            astore = artifact_store_for_path(store_path, art_backend)
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        drepo_map: RepoMap | None = None
        drepo_root: Path | None = None
        if args.repo_root:
            drepo_root = Path(args.repo_root)
            if not drepo_root.is_dir():
                print(
                    f"Error: repo root {drepo_root} is not a directory",
                    file=sys.stderr,
                )
                return 2
            drepo_map = index_repository(drepo_root)
        try:
            dseed = seed_demo_workspace(
                astore,
                args.org_id,
                product=args.product or "demo",
                repo_map=drepo_map,
                repo_root=drepo_root,
            )
        except ArtifactStoreError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        org_registered = False
        demo_api_key: str | None = None
        d_org_backend = (os.environ.get(ENV_ORG_BACKEND, "")).strip().lower()
        d_org_store_arg = (
            (os.environ.get(ENV_PG_DSN, "") if d_org_backend == "postgres" else "")
            or os.environ.get(ENV_ORG_STORE, "")
            or str(DEFAULT_STORE_PATH)
        )
        try:
            dregistry = org_registry_for_path(
                d_org_store_arg if d_org_backend == "postgres" else Path(d_org_store_arg),
                d_org_backend or None,
            )
            if dregistry.get_org(args.org_id) is None:
                _, demo_api_key = dregistry.create_org(
                    f"Demo Org ({args.org_id})", org_id=args.org_id
                )
                org_registered = True
        except OrgRegistryError as exc:
            print(f"Warning: org registry unavailable — {exc}", file=sys.stderr)
        if args.json:
            demo_out = dseed.model_dump(mode="json")
            demo_out["org_registered"] = org_registered
            if demo_api_key is not None:
                demo_out["api_key"] = demo_api_key
            print(json.dumps(demo_out, indent=2))
            return 0
        if dseed.already_seeded:
            print(f"{dseed.org_id}	already seeded")
        else:
            print(
                f"{dseed.org_id}\tseeded {len(dseed.created)} artifacts"
                f"\tverified_links={dseed.verified_links}"
            )
            for dkey, daid in dseed.created.items():
                print(f"  {dkey}\t{daid}")
        if org_registered:
            print(f"org {args.org_id}	registered (api key: {demo_api_key})")
        if dseed.onboarding is not None:
            onb = dseed.onboarding
            print(f"onboarding: {onb.complete}/{onb.total}\tnext: {onb.next_step or 'complete'}")
        return 0

    if args.command == "bench-run":
        repo_root = Path(args.repo_root)
        if not repo_root.is_dir():
            print(
                f"Error: repo root {repo_root} is not a directory",
                file=sys.stderr,
            )
            return 2
        prd_markdown = ""
        if args.prd_file is not None:
            prd_path_file = Path(args.prd_file)
            if not prd_path_file.is_file():
                print(
                    f"Error: PRD file {prd_path_file} not found",
                    file=sys.stderr,
                )
                return 2
            prd_markdown = prd_path_file.read_text()
        diff_text = ""
        if args.diff_file is not None:
            diff_path = Path(args.diff_file)
            if not diff_path.is_file():
                print(
                    f"Error: diff file {diff_path} not found",
                    file=sys.stderr,
                )
                return 2
            diff_text = diff_path.read_text()
        telemetry_events: list[dict[str, Any]] = []
        if args.telemetry_file is not None:
            tel_path = Path(args.telemetry_file)
            if not tel_path.is_file():
                print(
                    f"Error: telemetry file {tel_path} not found",
                    file=sys.stderr,
                )
                return 2
            try:
                raw_tel = json.loads(tel_path.read_text())
            except json.JSONDecodeError as exc:
                print(f"Error: invalid telemetry JSON: {exc}", file=sys.stderr)
                return 2
            if not isinstance(raw_tel, list):
                print(
                    "Error: telemetry file must contain a JSON list",
                    file=sys.stderr,
                )
                return 2
            telemetry_events = [item for item in raw_tel if isinstance(item, dict)]
        if not agent_available(args.agent):
            print(
                f"Error: agent CLI for '{args.agent}' not found on PATH "
                f"(supported: {', '.join(bench_agent_ids())})",
                file=sys.stderr,
            )
            return 2
        if args.all_tasks:
            task_ids = [t.id for t in bench_task_catalog()]
        elif args.task:
            task_ids = [args.task]
        else:
            print(
                "Error: pass --task <id> or --all-tasks",
                file=sys.stderr,
            )
            return 2
        if args.runs < 1:
            print("Error: --runs must be >= 1", file=sys.stderr)
            return 2
        if args.runs > 1 and not args.all_tasks:
            print("Error: --runs requires --all-tasks", file=sys.stderr)
            return 2

        # Index once for the whole batch when scoring locally.
        shared_repo_map: RepoMap | None = None
        if args.score_local:
            try:
                shared_repo_map = index_repository(repo_root)
            except Exception as exc:  # noqa: BLE001 — warn, run unscored
                print(
                    f"Warning: repo indexing failed, scores disabled: {exc}",
                    file=sys.stderr,
                )

        task_inputs: dict[str, Any] = {
            "prd_markdown": prd_markdown,
            "prd_path": args.prd_path,
            "ticket_id": args.ticket_id,
            "ticket_title": args.ticket_title,
            "ticket_description": args.ticket_description,
            "provider": args.provider,
            "diff_text": diff_text,
            "telemetry_events": telemetry_events or None,
        }
        transcripts: list[AgentTranscript] = []
        scored_runs: list[tuple[str, int]] = []
        failed_counts: dict[str, int] = {}
        reports: list[AgentBenchReport] = []
        had_error = False
        run_plan = [(tid, r) for tid in task_ids for r in range(args.runs)]
        for task_id, run_idx in run_plan:
            run_label = f"{task_id} (run {run_idx + 1}/{args.runs})" if args.runs > 1 else task_id
            try:
                transcript = run_external_agent(
                    args.agent,
                    task_id,
                    repo_root=repo_root,
                    workdir=args.workdir,
                    timeout=args.timeout,
                    manual=args.manual,
                    **task_inputs,
                )
            except (
                ValueError,
                RuntimeError,
                subprocess.TimeoutExpired,
            ) as exc:
                print(f"=== {run_label}: ERROR {exc}", file=sys.stderr)
                failed_counts[task_id] = failed_counts.get(task_id, 0) + 1
                had_error = True
                continue
            transcripts.append(transcript)

            # Some CLIs exit 0 while emitting an auth error as the final
            # answer — score/submitting that poisons the leaderboard.
            auth_failed = transcript_is_auth_failure(transcript)
            if auth_failed:
                print(
                    f"=== {run_label}: AUTH FAILURE — {transcript.final_answer.strip()[:200]}",
                    file=sys.stderr,
                )
                print(
                    f"    fix: {agent_auth_fix(args.agent)}; verify: "
                    f"attestline bench-doctor --agent {args.agent} --probe",
                    file=sys.stderr,
                )
                failed_counts[task_id] = failed_counts.get(task_id, 0) + 1
                had_error = True
                if args.all_tasks:
                    continue

            server_report = None
            if args.submit and not auth_failed:
                if not args.api_token:
                    print(
                        "Warning: --submit needs --api-token or "
                        "ATTESTLINE_API_TOKEN; skipping submission",
                        file=sys.stderr,
                    )
                else:
                    try:
                        server_report = submit_agent_score(
                            args.api_url,
                            args.api_token,
                            task_id=task_id,
                            repo_root=repo_root,
                            transcript=transcript,
                            **task_inputs,
                        )
                    except RuntimeError as exc:
                        print(
                            f"Warning: score submission failed for {task_id}: {exc}",
                            file=sys.stderr,
                        )
                    else:
                        if server_report.scores:
                            print(
                                f"=== {task_id}: submitted → "
                                f"{server_report.scores[0].score}/100 "
                                "(recorded in org score history)"
                            )

            bench_report = None
            if args.score_local and not auth_failed:
                try:
                    bench_report = score_transcript_locally(
                        transcript,
                        repo_root=repo_root,
                        repo_map=shared_repo_map,
                        **task_inputs,
                    )
                except Exception as exc:  # noqa: BLE001 — report, don't crash
                    print(
                        f"Warning: local scoring failed for {task_id}: {exc}",
                        file=sys.stderr,
                    )
            if bench_report is not None:
                reports.append(bench_report)

            if args.all_tasks:
                bench_score = (
                    bench_report.scores[0]
                    if bench_report and bench_report.scores
                    else (
                        server_report.scores[0] if server_report and server_report.scores else None
                    )
                )
                if bench_score is not None:
                    scored_runs.append((task_id, bench_score.score))
                print(
                    f"=== {run_label}: {len(transcript.calls)} call(s), "
                    f"score {bench_score.score if bench_score else '—'}/100"
                )
                continue

            # Single-task mode keeps the verbose transcript dump.
            if args.out is not None:
                args.out.write_text(transcript.model_dump_json(indent=2))
            if args.json:
                bench_payload: dict[str, Any] = {"transcript": transcript.model_dump(mode="json")}
                if bench_report is not None:
                    bench_payload["score"] = bench_report.model_dump(mode="json")
                print(json.dumps(bench_payload, indent=2))
                return 0
            print(f"agent: {transcript.agent}")
            print(f"task:  {transcript.task_id}")
            print(f"calls: {len(transcript.calls)}")
            for call in transcript.calls:
                call_flag = "ERROR" if call.is_error else "ok"
                print(f"  [{call_flag}] {call.tool}")
            print(f"latency_ms: {transcript.latency_ms}")
            if transcript.cost_usd is not None:
                print(f"cost_usd: {transcript.cost_usd:.4f}")
            print("final_answer:")
            print(transcript.final_answer)
            if bench_report is not None and bench_report.scores:
                bench_score = bench_report.scores[0]
                print(
                    f"score: {bench_score.score}/100 "
                    f"(coverage {bench_score.tool_coverage:.0%}, "
                    f"validity {bench_score.call_validity:.0%}, "
                    f"verdict {bench_score.verdict_match:.0%}, "
                    f"efficiency {bench_score.efficiency:.0%})"
                )
                for note in bench_score.notes:
                    print(f"  note: {note}")
            else:
                print("Submit via POST /v1/bench/agents/score or rerun with --score-local.")
            return 0 if not had_error else 1

        # Batch mode summary.
        if not args.all_tasks:
            # Single-task run failed before producing a transcript.
            return 2
        if args.out is not None:
            args.out.write_text(
                json.dumps(
                    {
                        "agent": args.agent,
                        "runs_per_task": args.runs,
                        "transcripts": [t.model_dump(mode="json") for t in transcripts],
                        "scores": [
                            {
                                "task_id": r.task_id,
                                "scores": [s.model_dump(mode="json") for s in r.scores],
                            }
                            for r in reports
                        ],
                    },
                    indent=2,
                )
            )
        if args.json:
            print(
                json.dumps(
                    {
                        "agent": args.agent,
                        "runs_per_task": args.runs,
                        "transcripts": [t.model_dump(mode="json") for t in transcripts],
                        "scores": [
                            {
                                "task_id": r.task_id,
                                "scores": [s.model_dump(mode="json") for s in r.scores],
                            }
                            for r in reports
                        ],
                    },
                    indent=2,
                )
            )
            return 0 if not had_error else 1
        print("\nLeaderboard:")
        task_stats: list[tuple[str, float | None, int, int, int, int]] = []
        for tid in task_ids:
            vals = [sc for t, sc in scored_runs if t == tid]
            failed = failed_counts.get(tid, 0)
            if vals:
                task_stats.append(
                    (tid, sum(vals) / len(vals), min(vals), max(vals), len(vals), failed)
                )
            else:
                task_stats.append((tid, None, 0, 0, 0, failed))
        scored_stats = [t for t in task_stats if t[1] is not None]
        for tid, mean, lo, hi, n_scored, n_failed in sorted(
            task_stats, key=lambda t: (-(t[1] if t[1] is not None else -1.0), t[0])
        ):
            if mean is None:
                print(f"    n/a    {tid} ({n_failed} failed run(s), no score)")
            elif args.runs > 1:
                print(
                    f"  {mean:>5.1f}/100  {tid}  "
                    f"({n_scored} run(s), spread {lo}–{hi}, {n_failed} failed)"
                )
            else:
                print(f"  {mean:>5.1f}/100  {tid}")
        if scored_stats:
            avg = sum(t[1] or 0.0 for t in scored_stats) / len(scored_stats)
            print(f"  mean: {avg:.1f}/100 across {len(scored_stats)} scored task(s)")
        return 0 if not had_error else 1

    if args.command == "bench-leaderboard":
        if not args.api_token:
            print(
                "Error: pass --api-token or set ATTESTLINE_API_TOKEN",
                file=sys.stderr,
            )
            return 2
        try:
            board = fetch_agent_leaderboard(
                args.api_url,
                args.api_token,
                limit=args.limit,
            )
        except RuntimeError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(board.model_dump_json(indent=2))
            return 0
        if not board.configured:
            print("Audit log not configured on this deployment.")
            return 0
        if not board.rows:
            print("No scored runs recorded yet — submit transcripts via")
            print("POST /v1/bench/agents/score or `bench-run --submit`.")
            return 0
        print(f"{'#':>2}  {'agent':<24} {'mean':>6} {'tasks':>6}  best / worst")
        for i, row in enumerate(board.rows, start=1):
            print(
                f"{i:>2}  {row.agent:<24} {row.mean_score:>6.1f} "
                f"{row.tasks_covered:>3}/8   {row.best_task or '—'} / "
                f"{row.worst_task or '—'}  ({row.total_runs} runs)"
            )
        return 0

    if args.command == "bench-doctor":
        try:
            checks = check_bench_agents(
                agent_id=args.agent,
                probe=args.probe,
                timeout=args.timeout,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps(checks, indent=2))
            return 0
        marks = {
            "ready": "✓",
            "unchecked": "?",
            "needs-auth": "✗",
            "probe-failed": "✗",
            "not-installed": "·",
        }
        if not args.probe:
            print("Checking adapters (no live prompt — add --probe to verify):")
        for chk in checks:
            mark = marks.get(str(chk["status"]), "?")
            print(
                f"  {mark} {chk['agent']:<14} {chk['label']:<20} "
                f"{chk['status']:<14} {chk['detail']}"
            )
            if chk["status"] != "ready":
                print(f"      fix: {chk['fix']}")
        return 0

    if args.command == "benchmark":
        repo_root = Path(args.repo).resolve()
        if not repo_root.is_dir():
            print(f"Error: repo path not found: {repo_root}", file=sys.stderr)
            return 2
        try:
            run = run_product_benchmark(
                repo_root,
                environment=args.environment,
                spec_path=Path(args.spec) if args.spec else None,
                skip_perf=args.skip_perf,
                dataset_dir=Path(args.dataset_dir),
            )
        except (OSError, ValueError, ValidationError) as exc:
            print(f"Error: benchmark failed: {exc}", file=sys.stderr)
            return 1
        results_dir = repo_root / RESULTS_DIR_NAME
        recorded_path = None if args.no_record else record_benchmark_run(run, results_dir)
        history = load_benchmark_history(results_dir, environment=args.environment)
        prev = previous_run(history, run)
        delta = compare_benchmark_runs(run, prev) if prev else None
        if args.json:
            out: dict[str, Any] = {"run": run.model_dump(mode="json")}
            if delta is not None:
                out["delta_vs_previous"] = delta.model_dump(mode="json")
            if recorded_path is not None:
                out["recorded_path"] = str(recorded_path)
            print(json.dumps(out, indent=2))
        else:
            print(
                f"benchmark [{run.environment}] {run.recorded_at} "
                f"({run.repo_root_label} @ {run.git_sha or 'nogit'})"
            )
            print(
                f"  eval:   {'PASS' if run.eval_passed else 'FAIL'}  "
                f"recall {run.eval_recall:.0%} "
                f"({run.detected_mismatches}/{run.seeded_mismatches} mismatches, "
                f"{run.unflagged_fabricated_citations} unflagged fabricated citations)"
            )
            print(
                f"  suite:  {'PASS' if run.suite_passed else 'FAIL'}  "
                f"{run.suite_cases_passed}/{run.suite_cases_total} cases"
            )
            if not args.skip_perf:
                print(
                    f"  perf:   cold index {run.cold_index_ms:.0f}ms, "
                    f"warm cache {run.warm_cache_ms:.0f}ms "
                    f"({run.cache_speedup_ratio:.0f}x), "
                    f"drift audit {run.drift_audit_ms:.0f}ms"
                )
            if run.dataset_cases_total is not None:
                ds_ok = (
                    run.dataset_manifest_ok and run.dataset_cases_passed == run.dataset_cases_total
                )
                print(
                    f"  dataset: {'PASS' if ds_ok else 'FAIL'}  "
                    f"manifest {'ok' if run.dataset_manifest_ok else 'CORRUPT'} "
                    f"(v{run.dataset_version}), "
                    f"{run.dataset_cases_passed}/{run.dataset_cases_total} cases"
                )
            if recorded_path is not None:
                print(f"  recorded -> {recorded_path}")
            if delta is not None:
                print(
                    f"  vs previous ({delta.previous_recorded_at}): "
                    f"recall {delta.recall_delta:+.2f}, "
                    f"cold index {delta.cold_index_ms_delta:+.0f}ms, "
                    f"drift audit {delta.drift_audit_ms_delta:+.0f}ms"
                )
                for note in delta.regressions:
                    print(f"  REGRESSION: {note}")
        regressed = delta is not None and delta.regressions
        if not (run.eval_passed and run.suite_passed):
            return 1
        dataset_failed = run.dataset_cases_total is not None and not (
            run.dataset_manifest_ok and run.dataset_cases_passed == run.dataset_cases_total
        )
        if dataset_failed:
            return 1
        if args.fail_on_regression and regressed:
            return 1
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
