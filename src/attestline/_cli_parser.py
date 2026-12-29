from __future__ import annotations

import argparse
import os
from pathlib import Path

from attestline.bench_runner import bench_agent_ids
from attestline.feedback import DEFAULT_VERDICT_STORE, ExceptionCategory, Verdict

CLI_EPILOG = """Examples:
  python3 -m attestline.cli index --repo . --json
  python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --md
  python3 -m attestline.cli fix-prd --prd PROJECT_SPEC.md --repo . --dry-run
  python3 -m attestline.cli pr-impact --prd PROJECT_SPEC.md --repo . --base main
  python3 -m attestline.cli canvas --prd PROJECT_SPEC.md --repo . --output canvas.html
  python3 -m attestline.cli checklist --repo . --prd PROJECT_SPEC.md --output checklist.md
  python3 -m attestline.cli ticket-sync --id ENG-42 --title "Add auth" --body-file ticket.md --repo .
  python3 -m attestline.cli serve --host 127.0.0.1 --port 8000
  python3 -m attestline.cli mcp
  python3 -m attestline.cli validate-plugin --repo .
  python3 -m attestline.cli doctor --repo .
  python3 -m attestline.cli eval --json
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="attestline",
        description="Attestline: spec-vs-code verification — every claim cited to a file and a line.",
        epilog=CLI_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    index_parser = subparsers.add_parser(
        "index",
        help="Index Pydantic, Zod, OpenAPI, SQL, telemetry, and ADR contracts into a JSON RepoMap.",
        epilog="Examples:\n  python3 -m attestline.cli index --repo . --json\n  python3 -m attestline.cli index --repo . --output repo_map.json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    index_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory to index (default: .)",
    )
    index_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the JSON RepoMap",
    )
    index_parser.add_argument(
        "--json",
        action="store_true",
        help="Print JSON RepoMap to stdout",
    )

    drift_parser = subparsers.add_parser(
        "drift",
        help="Check a PRD or spec markdown file for schema/route/telemetry drift and fabricated file:line citations.",
        epilog="Examples:\n  python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --md\n  python3 -m attestline.cli drift --prd PROJECT_SPEC.md --repo . --json --fail-on-drift",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    drift_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD or markdown specification file",
    )
    drift_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    drift_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )
    drift_parser.add_argument(
        "--md",
        action="store_true",
        help="Emit formatted Markdown report (default)",
    )
    drift_parser.add_argument(
        "--sarif",
        action="store_true",
        help="Print SARIF 2.1.0 JSON report to stdout",
    )
    drift_parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit with code 1 if any drift finding or fabricated citation is detected",
    )

    fix_parser = subparsers.add_parser(
        "fix-prd",
        help="Repair shifted file:line citations and mismatched Model.field types in a PRD.",
        epilog="Examples:\n  python3 -m attestline.cli fix-prd --prd PRD.md --repo . --dry-run\n  python3 -m attestline.cli fix-prd --prd PRD.md --repo . --write --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    fix_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD markdown file",
    )
    fix_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    fix_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview repairs without modifying the PRD file (default)",
    )
    fix_parser.add_argument(
        "--write",
        action="store_true",
        help="Write repaired markdown back to --prd",
    )
    fix_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON FixPrdResult",
    )

    impact_parser = subparsers.add_parser(
        "pr-impact",
        help="Map a unified git diff to impacted RepoMap contracts and PRD references.",
        epilog="Examples:\n  python3 -m attestline.cli pr-impact --prd PRD.md --repo . --base main\n  python3 -m attestline.cli pr-impact --prd PRD.md --repo . --diff pr.diff --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    impact_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD markdown file",
    )
    impact_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    impact_parser.add_argument(
        "--diff",
        type=Path,
        default=None,
        help="Path to a unified diff file (defaults to `git diff <base>...HEAD`)",
    )
    impact_parser.add_argument(
        "--base",
        type=str,
        default="main",
        help="Base git ref for diff calculation when --diff is omitted (default: main)",
    )
    impact_parser.add_argument(
        "--org-id",
        type=str,
        default="default",
        help="Tenant organization identifier (default: default)",
    )
    impact_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON PRImpactReport",
    )
    impact_parser.add_argument(
        "--md",
        action="store_true",
        help="Emit GitHub PR Markdown comment (default)",
    )

    canvas_parser = subparsers.add_parser(
        "canvas",
        help="Generate an interactive split-pane HTML spec-vs-code canvas.",
        epilog="Examples:\n  python3 -m attestline.cli canvas --prd PRD.md --repo . --output canvas.html",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    canvas_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD markdown file",
    )
    canvas_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    canvas_parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output HTML file path",
    )
    canvas_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON summary of generated canvas",
    )

    checklist_parser = subparsers.add_parser(
        "checklist",
        help="Generate a RepoMap-backed edge-case and test checklist.",
        epilog="Examples:\n  python3 -m attestline.cli checklist --repo .\n  python3 -m attestline.cli checklist --repo . --prd PROJECT_SPEC.md --output checklist.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    checklist_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    checklist_parser.add_argument(
        "--prd",
        type=Path,
        default=None,
        help="Optional path to a PRD markdown file for tailored edge cases",
    )
    checklist_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the checklist output",
    )
    checklist_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON EdgeCaseChecklist",
    )

    plugin_parser = subparsers.add_parser(
        "validate-plugin",
        help="Validate .cursor-plugin/plugin.json and .claude-plugin/plugin.json manifests and components.",
        epilog="Examples:\n  python3 -m attestline.cli validate-plugin --repo .\n  python3 -m attestline.cli validate-plugin --repo . --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    plugin_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root containing .cursor-plugin/plugin.json (default: .)",
    )
    plugin_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON validation result",
    )

    eval_parser = subparsers.add_parser(
        "eval",
        help="Run deterministic evaluation benchmark (verifying 0 fabricated paths and >=85%% drift recall).",
        epilog="Examples:\n  python3 -m attestline.cli eval --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    eval_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON evaluation result",
    )

    eval_suite_parser = subparsers.add_parser(
        "eval-suite",
        help="Run the deterministic eval suite across all moat capabilities.",
        epilog="Examples:\n  python3 -m attestline.cli eval-suite --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    eval_suite_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON suite result",
    )

    ticket_parser = subparsers.add_parser(
        "ticket-sync",
        help="Audit a Linear or Jira ticket body against RepoMap contracts.",
        epilog='Examples:\n  python3 -m attestline.cli ticket-sync --id ENG-42 --title "Add auth" --body-file ticket.md --repo .',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ticket_parser.add_argument(
        "--id",
        type=str,
        required=True,
        help="Ticket identifier (e.g. ENG-42)",
    )
    ticket_parser.add_argument(
        "--title",
        type=str,
        required=True,
        help="Ticket title",
    )
    ticket_parser.add_argument(
        "--body-file",
        type=Path,
        required=True,
        help="Path to the markdown file containing the ticket description",
    )
    ticket_parser.add_argument(
        "--provider",
        choices=["linear", "jira"],
        default="linear",
        help="Ticket provider (default: linear)",
    )
    ticket_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    ticket_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON TicketSyncReport",
    )
    ticket_parser.add_argument(
        "--md",
        action="store_true",
        help="Emit formatted Markdown ticket comment (default)",
    )
    ticket_parser.add_argument(
        "--fail-on-drift",
        action="store_true",
        help="Exit with code 1 if any drift finding or fabricated citation is detected",
    )

    serve_parser = subparsers.add_parser(
        "serve",
        help="Start the Attestline FastAPI server.",
        epilog="Examples:\n  python3 -m attestline.cli serve --host 127.0.0.1 --port 8000",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    serve_parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Bind host address (default: 127.0.0.1)",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind port number (default: 8000)",
    )

    mcp_parser = subparsers.add_parser(
        "mcp",
        help="Start the Attestline stdio MCP server.",
        epilog="Examples:\n  python3 -m attestline.cli mcp\n  python3 -m attestline.cli mcp --workspace-root .",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mcp_parser.add_argument(
        "--workspace-root",
        type=Path,
        default=None,
        help="Optional workspace root directory to confine MCP tool repo_root arguments",
    )

    release_notes_parser = subparsers.add_parser(
        "release-notes",
        help="Generate release notes and PRD scope coverage from a git diff or diff file.",
        epilog="Examples:\n  python3 -m attestline.cli release-notes --prd PRD.md --repo . --base HEAD~1\n  python3 -m attestline.cli release-notes --prd PRD.md --repo . --diff-file pr.diff --version v1.2.0 --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    release_notes_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD markdown file",
    )
    release_notes_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    release_notes_parser.add_argument(
        "--base",
        type=str,
        default="HEAD~1",
        help="Base git ref for diff calculation when --diff-file is omitted (default: HEAD~1)",
    )
    release_notes_parser.add_argument(
        "--diff-file",
        type=Path,
        default=None,
        help="Path to a unified diff file (defaults to `git diff <base>...HEAD`)",
    )
    release_notes_parser.add_argument(
        "--version",
        type=str,
        default="Unreleased",
        help="Release version label (default: Unreleased)",
    )
    release_notes_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional file path to write the release notes report",
    )
    release_notes_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON ReleaseNotesReport",
    )

    flags_parser = subparsers.add_parser(
        "flags",
        help="Extract feature flags or audit PRD flag & rollback coverage against a repository.",
        epilog="Examples:\n  python3 -m attestline.cli flags --repo . --json\n  python3 -m attestline.cli flags --repo . --prd PROJECT_SPEC.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    flags_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    flags_parser.add_argument(
        "--prd",
        type=Path,
        default=None,
        help="Optional path to a PRD markdown file for rollout & flag audit",
    )
    flags_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )

    federate_parser = subparsers.add_parser(
        "federate",
        help="Index and merge multiple repositories under alias=path prefixes, optionally checking PRD drift.",
        epilog="Examples:\n  python3 -m attestline.cli federate --repos api=./backend web=./frontend --json\n  python3 -m attestline.cli federate --repos api=./backend web=./frontend --prd SPEC.md",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    federate_parser.add_argument(
        "--repos",
        nargs="+",
        required=True,
        help="List of alias=path repository entries",
    )
    federate_parser.add_argument(
        "--prd",
        type=Path,
        default=None,
        help="Optional path to a PRD markdown file to run drift checks against the federated RepoMap",
    )
    federate_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )

    telemetry_parser = subparsers.add_parser(
        "telemetry-verify",
        help="Verify observed runtime telemetry samples against indexed TelemetryContract definitions.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli telemetry-verify --repo . --events-file events.json\n"
            "  python3 -m attestline.cli telemetry-verify --repo . --source langfuse --limit 200\n"
            "  python3 -m attestline.cli telemetry-verify --repo . --source bigquery --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    telemetry_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    telemetry_parser.add_argument(
        "--events-file",
        type=Path,
        default=None,
        help="Path to a JSON array or NDJSON file of observed telemetry events",
    )
    telemetry_parser.add_argument(
        "--source",
        choices=["langfuse", "bigquery"],
        default=None,
        help="Fetch observed events from a live telemetry source instead of a file",
    )
    telemetry_parser.add_argument(
        "--limit",
        type=int,
        default=500,
        help="Maximum number of events to fetch when using --source (default: 500)",
    )
    telemetry_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON TelemetryVerificationReport",
    )

    dashboard_parser = subparsers.add_parser(
        "dashboard",
        help="Compute an organization alignment summary across contracts, flags, drift, coverage, and checklist.",
        epilog="Examples:\n  python3 -m attestline.cli dashboard --repo . --prd PROJECT_SPEC.md\n  python3 -m attestline.cli dashboard --repo . --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    dashboard_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    dashboard_parser.add_argument(
        "--prd",
        type=Path,
        default=Path("PROJECT_SPEC.md"),
        help="Path to the PRD markdown file (default: PROJECT_SPEC.md)",
    )
    dashboard_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON OrgDashboardSummary",
    )

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Run environment, plugin, and configuration diagnostics.",
        epilog="Examples:\n  python3 -m attestline.cli doctor --repo .\n  python3 -m attestline.cli doctor --repo . --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    doctor_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory to inspect (default: .)",
    )
    doctor_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON diagnostic report",
    )

    publish_parser = subparsers.add_parser(
        "publish",
        help="Publish a comment to a GitHub PR, Linear issue, or Jira issue.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli publish --provider github --target owner/repo#42 --body-file comment.md --dry-run\n"
            "  python3 -m attestline.cli publish --provider linear --target ENG-42 --body-file comment.md --json\n"
            "  python3 -m attestline.cli publish --provider jira --target ENG-42 --jira-base-url https://jira.example.com --body-file comment.md"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    publish_parser.add_argument(
        "--provider",
        choices=["github", "linear", "jira"],
        required=True,
        help="Target issue/PR provider",
    )
    publish_parser.add_argument(
        "--target",
        type=str,
        required=True,
        help="Target identifier (owner/repo#42 for github, ISSUE-ID for linear/jira)",
    )
    publish_parser.add_argument(
        "--body-file",
        type=Path,
        required=True,
        help="Path to markdown/text file containing the comment body",
    )
    publish_parser.add_argument(
        "--jira-base-url",
        type=str,
        default=None,
        help="Jira base URL (or set ATTESTLINE_JIRA_BASE_URL)",
    )
    publish_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and build payload without sending an HTTP request",
    )
    publish_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON PublishResult",
    )

    summarize_parser = subparsers.add_parser(
        "summarize",
        help="Summarize a PRD drift audit into a PM-facing narrative (Claude when configured, deterministic otherwise).",
        epilog="Examples:\n  python3 -m attestline.cli summarize --prd PROJECT_SPEC.md --repo .\n  python3 -m attestline.cli summarize --prd PROJECT_SPEC.md --repo . --offline --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    summarize_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD or markdown specification file",
    )
    summarize_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    summarize_parser.add_argument(
        "--offline",
        action="store_true",
        help="Force the deterministic template summary even when Claude is configured",
    )
    summarize_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON PMDriftSummary",
    )

    semantic_parser = subparsers.add_parser(
        "semantic-audit",
        help="Judge whether code behavior implements each normative spec claim (Claude when configured; deterministic evidence-only otherwise).",
        epilog="Examples:\n  python3 -m attestline.cli semantic-audit --prd PROJECT_SPEC.md --repo . --md\n  python3 -m attestline.cli semantic-audit --prd PROJECT_SPEC.md --repo . --json --fail-on-missing\n  python3 -m attestline.cli semantic-audit --prd PROJECT_SPEC.md --repo . --offline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    semantic_parser.add_argument(
        "--prd",
        type=Path,
        required=True,
        help="Path to the PRD or markdown specification file",
    )
    semantic_parser.add_argument(
        "--repo",
        type=Path,
        default=Path("."),
        help="Repository root directory (default: .)",
    )
    semantic_parser.add_argument(
        "--offline",
        action="store_true",
        help="Deterministic mode: extract claims and candidate evidence without LLM verdicts",
    )
    semantic_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )
    semantic_parser.add_argument(
        "--md",
        action="store_true",
        help="Emit formatted Markdown report (default)",
    )
    semantic_parser.add_argument(
        "--fail-on-missing",
        action="store_true",
        help="Exit with code 1 if any claim verdict is 'missing'",
    )

    github_app_parser = subparsers.add_parser(
        "github-app",
        help="GitHub App manifest flow and installation tokens.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli github-app manifest --webhook-url https://pm.example.com/v1/webhooks/github\n"
            "  python3 -m attestline.cli github-app convert --code abc123\n"
            "  python3 -m attestline.cli github-app token --installation-id 12345"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    github_app_parser.add_argument(
        "action",
        choices=["manifest", "convert", "token"],
        help="manifest: emit app creation JSON; convert: exchange a manifest code; token: mint an installation token",
    )
    github_app_parser.add_argument(
        "--webhook-url",
        default="",
        help="Public URL for /v1/webhooks/github (manifest action)",
    )
    github_app_parser.add_argument(
        "--redirect-url",
        default=None,
        help="URL GitHub redirects to after app creation (manifest action)",
    )
    github_app_parser.add_argument(
        "--name",
        default="attestline-drift",
        help="GitHub App name (manifest action, default: attestline-drift)",
    )
    github_app_parser.add_argument(
        "--homepage-url",
        default="https://github.com/creova-gif/attestline",
        help="GitHub App homepage URL (manifest action)",
    )
    github_app_parser.add_argument(
        "--public",
        action="store_true",
        help="Mark the app public in the manifest (default: private)",
    )
    github_app_parser.add_argument(
        "--code",
        default="",
        help="Manifest conversion code from the GitHub redirect (convert action)",
    )
    github_app_parser.add_argument(
        "--installation-id",
        type=int,
        default=0,
        help="GitHub App installation ID (token action)",
    )
    github_app_parser.add_argument(
        "--api-base",
        default="https://api.github.com",
        help="GitHub API base URL (GitHub Enterprise)",
    )
    github_app_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON (always on for manifest/convert/token output)",
    )

    orgs_parser = subparsers.add_parser(
        "orgs",
        help="Manage team organizations and their API keys.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli orgs create --name Acme\n"
            "  python3 -m attestline.cli orgs list --json\n"
            "  python3 -m attestline.cli orgs show --org-id acme\n"
            "  python3 -m attestline.cli orgs issue-key --org-id acme --label ci\n"
            "  python3 -m attestline.cli orgs revoke-key --key-id ab12cd34\n"
            "  python3 -m attestline.cli orgs delete --org-id acme --purge\n"
            "  python3 -m attestline.cli orgs migrate --to sqlite --to-store .attestline/orgs.db"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    orgs_parser.add_argument(
        "action",
        choices=[
            "create",
            "list",
            "show",
            "issue-key",
            "revoke-key",
            "add-root",
            "remove-root",
            "set-github-orgs",
            "set-quota",
            "set-plan",
            "migrate",
            "delete",
        ],
        help="create: register an org and print its first key; list: show orgs; "
        "show: detail for one org (keys, roots, allowlist, SSO members); "
        "issue-key: mint an additional key; revoke-key: revoke a key by id; "
        "add-root/remove-root: manage org workspace roots (per-tenant repo access); "
        "set-github-orgs: replace the GitHub-org SSO allowlist; "
        "set-quota: set the org's monthly metered-request quota (0 = unlimited); "
        "set-plan: set the org's billing plan id (see attestline.billing.PLANS); "
        "migrate: copy the registry to another backend preserving key hashes; "
        "delete: dissolve an org — retires its keys; --purge also deletes its artifacts",
    )
    orgs_parser.add_argument(
        "--store",
        default=None,
        help="Org registry store path (default: ATTESTLINE_ORG_STORE or "
        ".attestline/orgs.json); for the postgres backend this is the DSN",
    )
    orgs_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Org registry backend (default: ATTESTLINE_ORG_BACKEND or file; "
        "sqlite supports multi-worker/multi-process deployments; "
        "postgres for a shared database — with postgres, --store is a DSN)",
    )
    orgs_parser.add_argument(
        "--name",
        default="",
        help="Organization display name (create action)",
    )
    orgs_parser.add_argument(
        "--org-id",
        default=None,
        help="Organization id (create/show/issue-key actions; derived from --name when omitted)",
    )
    orgs_parser.add_argument(
        "--key-id",
        default="",
        help="Key id to revoke (revoke-key action)",
    )
    orgs_parser.add_argument(
        "--root",
        default="",
        help="Repo-root path to grant or revoke (add-root/remove-root actions)",
    )
    orgs_parser.add_argument(
        "--github-org",
        action="append",
        default=[],
        help="GitHub org slug allowed to SSO into the org "
        "(set-github-orgs action; repeat for several)",
    )
    orgs_parser.add_argument(
        "--quota",
        type=int,
        default=None,
        help="Monthly metered-request quota for the org (set-quota action; 0 = unlimited)",
    )
    orgs_parser.add_argument(
        "--plan",
        default=None,
        help="Billing plan id for the org (set-plan action; "
        "community/team/enterprise — see attestline.billing.PLANS)",
    )
    orgs_parser.add_argument(
        "--label",
        default="",
        help="Key label (issue-key action)",
    )
    orgs_parser.add_argument(
        "--role",
        choices=["member", "admin"],
        default="member",
        help="Key role (issue-key action): member=repo access only, "
        "admin=may also issue/revoke keys and edit roots for its org",
    )
    orgs_parser.add_argument(
        "--to",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Destination backend (migrate action)",
    )
    orgs_parser.add_argument(
        "--to-store",
        default=None,
        help="Destination store path — must be empty (migrate action); "
        "for --to postgres this is the DSN",
    )
    orgs_parser.add_argument(
        "--purge",
        action="store_true",
        help="Also delete the org's artifacts and field definitions "
        "(delete action; required when the org owns any)",
    )
    orgs_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output",
    )

    artifacts_parser = subparsers.add_parser(
        "artifacts",
        help="Manage org-owned product artifacts (feedback, requirements, decisions).",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli artifacts create --org-id acme "
            "--kind source --title 'Churn risk from billing page'\n"
            "  python3 -m attestline.cli artifacts list --org-id acme --kind requirement\n"
            "  python3 -m attestline.cli artifacts link --org-id acme "
            "--artifact-id REQ-a1b2c3 --link-kind artifact --ref OPP-d4e5f6\n"
            "  python3 -m attestline.cli artifacts show --org-id acme --artifact-id REQ-a1b2c3 --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    artifacts_parser.add_argument(
        "action",
        choices=[
            "create",
            "list",
            "show",
            "update",
            "link",
            "unlink",
            "delete",
            "ingest",
            "score",
            "scores",
            "freshness",
            "readiness",
            "experiment",
            "supersede",
            "decisions",
            "field-list",
            "field-set",
            "field-delete",
        ],
        help="create: add an artifact; list: filter by kind/product; "
        "show: one artifact with links; update: edit title/body/product/attrs; "
        "link/unlink: manage evidence links; delete: remove an artifact; "
        "ingest: parse a feedback file into source artifacts; "
        "score: RICE score for one artifact; scores: ranked leaderboard; "
        "freshness: re-check verified links against the repo; "
        "readiness: release readiness across linked requirements; "
        "experiment: verify declared flag/metric bindings; "
        "supersede: retire a decision behind a successor; "
        "decisions: decision log with lifecycle; "
        "field-list: show custom field definitions; "
        "field-set: declare/update a typed attr field; "
        "field-delete: remove a field definition",
    )
    artifacts_parser.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or "
        ".attestline/artifacts.json); for the postgres backend this is the DSN",
    )
    artifacts_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: ATTESTLINE_ARTIFACT_BACKEND, "
        "then ATTESTLINE_ORG_BACKEND, then file; with postgres --store is a DSN)",
    )
    artifacts_parser.add_argument(
        "--org-id",
        default=None,
        help="Owning organization id (default: ATTESTLINE_ORG_ID or 'default')",
    )
    artifacts_parser.add_argument(
        "--artifact-id",
        default="",
        help="Artifact id (show/update/link/unlink/delete actions)",
    )
    artifacts_parser.add_argument(
        "--kind",
        choices=[
            "source",
            "insight",
            "opportunity",
            "requirement",
            "roadmap_item",
            "experiment",
            "release",
            "decision",
        ],
        default=None,
        help="Artifact kind (create; list filter)",
    )
    artifacts_parser.add_argument(
        "--title",
        default="",
        help="Artifact title (create/update)",
    )
    artifacts_parser.add_argument(
        "--body",
        default=None,
        help="Artifact body text (create/update)",
    )
    artifacts_parser.add_argument(
        "--product",
        default=None,
        help="Product/workspace slug (create/update; list filter)",
    )
    artifacts_parser.add_argument(
        "--attr",
        action="append",
        default=[],
        help="Kind-specific attribute as key=value (create/update; repeatable)",
    )
    artifacts_parser.add_argument(
        "--link-kind",
        choices=["artifact", "contract", "telemetry", "external"],
        default=None,
        help="Evidence link kind (link/unlink actions)",
    )
    artifacts_parser.add_argument(
        "--ref",
        default="",
        help="Evidence link target — artifact id, file:line, event name, URL (link/unlink actions)",
    )
    artifacts_parser.add_argument(
        "--note",
        default="",
        help="Evidence link note (link action)",
    )
    artifacts_parser.add_argument(
        "--verify",
        action="store_true",
        help="Validate the link ref before storing (link action): artifact "
        "refs must exist in the org; contract refs resolve file:line against "
        "--repo-root; telemetry refs must name an indexed event",
    )
    artifacts_parser.add_argument(
        "--repo-root",
        default="",
        help="Repo to verify contract/telemetry refs against (link action)",
    )
    artifacts_parser.add_argument(
        "--file",
        default="",
        help="Feedback file to ingest (ingest action): .md/.txt bullets or "
        "lines, .json string/object lists, .csv with a title column",
    )
    artifacts_parser.add_argument(
        "--format",
        choices=["markdown", "text", "json", "csv"],
        default=None,
        help="Feedback file format (ingest; default: inferred from --file extension)",
    )
    artifacts_parser.add_argument(
        "--superseded-by",
        default="",
        help="Successor decision id (supersede action)",
    )
    artifacts_parser.add_argument(
        "--field-key",
        default="",
        help="Custom field key (field-set/field-delete actions)",
    )
    artifacts_parser.add_argument(
        "--field-type",
        choices=["string", "number", "boolean", "select"],
        default="string",
        help="Custom field value type (field-set action)",
    )
    artifacts_parser.add_argument(
        "--field-options",
        default="",
        help="Comma-separated options for a select field (field-set)",
    )
    artifacts_parser.add_argument(
        "--field-label",
        default="",
        help="Display label for a custom field (field-set action)",
    )
    artifacts_parser.add_argument(
        "--field-required",
        action="store_true",
        help="Mark a custom field as required on artifact create (field-set)",
    )
    artifacts_parser.add_argument(
        "--field-desc",
        default="",
        help="Description for a custom field (field-set action)",
    )
    artifacts_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output",
    )

    prd_parser = subparsers.add_parser(
        "prd",
        help="Draft a PRD from the org artifact graph.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli prd draft --org-id acme --product web\n"
            "  python3 -m attestline.cli prd draft --org-id acme --out PRD.md"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    prd_sub = prd_parser.add_subparsers(dest="prd_action", required=True)
    prd_draft = prd_sub.add_parser("draft", help="Render artifact graph as PRD markdown")
    prd_draft.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    prd_draft.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: env resolution)",
    )
    prd_draft.add_argument(
        "--org-id",
        default=None,
        help="Owning organization id (default: ATTESTLINE_ORG_ID or 'default')",
    )
    prd_draft.add_argument(
        "--product",
        default="",
        help="Product/workspace slug filter",
    )
    prd_draft.add_argument(
        "--llm",
        action="store_true",
        help="Use the configured LLM for the executive summary "
        "(ANTHROPIC_API_KEY / attestline[llm]); deterministic otherwise",
    )
    prd_draft.add_argument(
        "--out",
        default="",
        help="Write the draft to this file instead of stdout",
    )
    prd_draft.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON metadata (markdown included) instead of raw markdown",
    )

    handoff_parser = subparsers.add_parser(
        "handoff",
        help="Hand a requirement artifact to Keelway as a gated task.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli handoff REQ-abc123 --org-id acme\n"
            "  python3 -m attestline.cli handoff REQ-abc123 --tool tasks__create_task"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    handoff_parser.add_argument(
        "artifact_id",
        help="Requirement artifact id (e.g. REQ-abc123)",
    )
    handoff_parser.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    handoff_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: env resolution)",
    )
    handoff_parser.add_argument(
        "--org-id",
        default=None,
        help="Owning organization id (default: ATTESTLINE_ORG_ID or 'default')",
    )
    handoff_parser.add_argument(
        "--tool",
        default=None,
        help="Keelway federated tool name (default: ATTESTLINE_KEELWAY_TOOL, "
        "e.g. 'tasks__create_task')",
    )
    handoff_parser.add_argument(
        "--arg",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Extra tools/call argument (repeatable; JSON values parsed, else string)",
    )
    handoff_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the receipt as JSON",
    )

    roadmap_parser = subparsers.add_parser(
        "roadmap",
        help="Show the org roadmap — horizon-grouped items with releases and linked requirements.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli roadmap --org-id acme\n"
            "  python3 -m attestline.cli roadmap --org-id acme --product web --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    roadmap_parser.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    roadmap_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: env resolution)",
    )
    roadmap_parser.add_argument(
        "--org-id",
        default=None,
        help="Owning organization id (default: ATTESTLINE_ORG_ID or 'default')",
    )
    roadmap_parser.add_argument(
        "--product",
        default="",
        help="Product/workspace slug filter",
    )
    roadmap_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the roadmap as JSON",
    )

    onboard_parser = subparsers.add_parser(
        "onboard",
        help="Show the org's onboarding checklist — funnel steps computed from stored artifacts.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli onboard --org-id acme\n"
            "  python3 -m attestline.cli onboard --org-id acme --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    onboard_parser.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    onboard_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: env resolution)",
    )
    onboard_parser.add_argument(
        "--org-id",
        default=None,
        help="Owning organization id (default: ATTESTLINE_ORG_ID or 'default')",
    )
    onboard_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the checklist as JSON",
    )

    demo_parser = subparsers.add_parser(
        "demo",
        help="Seed a demo org with the full evidence chain (idempotent; default org 'demo').",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli demo\n"
            "  python3 -m attestline.cli demo --org-id demo --repo-root . --json"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    demo_parser.add_argument(
        "--store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    demo_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: env resolution)",
    )
    demo_parser.add_argument(
        "--org-id",
        default="demo",
        help="Organization id to seed (default: 'demo')",
    )
    demo_parser.add_argument(
        "--product",
        default="demo",
        help="Product/workspace slug for seeded artifacts",
    )
    demo_parser.add_argument(
        "--repo-root",
        default="",
        help="Repo root to index — enables verified contract/telemetry "
        "links on the seeded requirement",
    )
    demo_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the seed report as JSON",
    )

    audit_parser = subparsers.add_parser(
        "audit",
        help="Query the persisted audit log (ATTESTLINE_AUDIT_LOG store).",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli audit\n"
            "  python3 -m attestline.cli audit --org-id acme --limit 50\n"
            "  python3 -m attestline.cli audit --event org_key_issued --json\n"
            "  python3 -m attestline.cli audit --since 2026-01-01T00:00:00Z\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    audit_parser.add_argument(
        "--store",
        default=None,
        help="Audit log file path (default: ATTESTLINE_AUDIT_LOG)",
    )
    audit_parser.add_argument(
        "--org-id",
        default=None,
        help="Only show events for this org",
    )
    audit_parser.add_argument(
        "--event",
        default=None,
        help="Only show this event name (e.g. org_key_issued)",
    )
    audit_parser.add_argument(
        "--since",
        default=None,
        help="Only show events at or after this ISO-8601 timestamp",
    )
    audit_parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Maximum events to print, newest first (default: 50)",
    )
    audit_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output",
    )

    audit_verify_parser = subparsers.add_parser(
        "audit-verify",
        help="Verify the audit log's tamper-evident hash chain.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli audit-verify\n"
            "  python3 -m attestline.cli audit-verify --store /var/log/audit.jsonl\n"
            "  python3 -m attestline.cli audit-verify --checkpoint 42:9f86d08…\n"
            "  python3 -m attestline.cli audit-verify --json\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    audit_verify_parser.add_argument(
        "--store",
        default=None,
        help="Audit log file path (default: ATTESTLINE_AUDIT_LOG)",
    )
    audit_verify_parser.add_argument(
        "--checkpoint",
        default=None,
        metavar="SEQ:CHAIN",
        help=(
            "Verify against a previously recorded head: the record at SEQ must still "
            "carry CHAIN (rewrites fail) and the store must not end before it "
            "(tail truncation fails). A matching rotation anchor also confirms."
        ),
    )
    audit_verify_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output",
    )

    verdict_parser = subparsers.add_parser(
        "verdict",
        help="Record an opt-in verdict on a drift finding (true/false positive, wont-fix, fixed, duplicate) and export the local label store.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli drift --prd PRD.md --repo . --json > report.json\n"
            "  python3 -m attestline.cli verdict --from-drift report.json --index 0 "
            "--verdict false_positive --category vendored_code --note 'generated file'\n"
            "  python3 -m attestline.cli verdict --list\n"
            "  python3 -m attestline.cli verdict --export --format json --out verdicts.json\n"
            "  python3 -m attestline.cli verdict --submit --api-url https://partner.example --api-token alk_...\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    verdict_parser.add_argument(
        "--from-drift",
        type=Path,
        default=None,
        metavar="REPORT.json",
        help="Drift report JSON to label a finding from (use with --index)",
    )
    verdict_parser.add_argument(
        "--index",
        type=int,
        default=None,
        help="Index into the report's findings list (0-based)",
    )
    verdict_parser.add_argument(
        "--fingerprint",
        default=None,
        help="Finding fingerprint (16-hex, printed by verdict --list or computed from a report)",
    )
    verdict_parser.add_argument(
        "--verdict",
        choices=[v.value for v in Verdict],
        default=None,
        help="Outcome verdict for the finding",
    )
    verdict_parser.add_argument(
        "--category",
        choices=[c.value for c in ExceptionCategory],
        default=None,
        help="Exception taxonomy category explaining the verdict",
    )
    verdict_parser.add_argument(
        "--note",
        default="",
        help="Free-text note (max 1000 chars)",
    )
    verdict_parser.add_argument(
        "--list",
        action="store_true",
        help="Print recorded verdicts",
    )
    verdict_parser.add_argument(
        "--export",
        action="store_true",
        help="Export the verdict store (explicit user action — labels never leave the machine unless exported or submitted)",
    )
    verdict_parser.add_argument(
        "--submit",
        action="store_true",
        help=(
            "POST the verdict store to /v1/feedback/verdicts on --api-url "
            "(authorized design-partner collection; the same document "
            "--export produces is what gets submitted)"
        ),
    )
    verdict_parser.add_argument(
        "--api-url",
        default=os.environ.get("ATTESTLINE_API_URL", "http://localhost:8000"),
        help="Attestline API base URL for --submit (env: ATTESTLINE_API_URL)",
    )
    verdict_parser.add_argument(
        "--api-token",
        default=os.environ.get("ATTESTLINE_API_TOKEN", ""),
        help="API token/org key for --submit (env: ATTESTLINE_API_TOKEN)",
    )
    verdict_parser.add_argument(
        "--format",
        choices=["json", "jsonl"],
        default="json",
        help="Export format (default: json)",
    )
    verdict_parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Export destination (default: stdout)",
    )
    verdict_parser.add_argument(
        "--store",
        type=Path,
        default=DEFAULT_VERDICT_STORE,
        help="Verdict store path (default: .attestline/finding-verdicts.jsonl)",
    )

    export_parser = subparsers.add_parser(
        "export",
        help="Export all customer data (orgs, artifacts, audit log, verdict labels) into a portable, hash-manifested directory.",
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli export --out ./attestline-export\n"
            "  python3 -m attestline.cli export --out ./export --org-id acme --json\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    export_parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Export destination directory (created if missing)",
    )
    export_parser.add_argument(
        "--org-id",
        default=None,
        help="Scope the export to a single org (default: all orgs)",
    )
    export_parser.add_argument(
        "--store",
        default=None,
        help="Org registry store path or postgres DSN (default: ATTESTLINE_ORG_STORE or .attestline/orgs.json)",
    )
    export_parser.add_argument(
        "--backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Org registry backend (default: ATTESTLINE_ORG_BACKEND or file)",
    )
    export_parser.add_argument(
        "--artifacts-store",
        default=None,
        help="Artifact store path (default: ATTESTLINE_ARTIFACT_STORE or .attestline/artifacts.json)",
    )
    export_parser.add_argument(
        "--artifacts-backend",
        choices=["file", "sqlite", "postgres"],
        default=None,
        help="Artifact store backend (default: ATTESTLINE_ARTIFACT_BACKEND or file)",
    )
    export_parser.add_argument(
        "--audit-store",
        type=Path,
        default=None,
        help="Audit log path (default: ATTESTLINE_AUDIT_LOG; rotated generation included automatically)",
    )
    export_parser.add_argument(
        "--verdict-store",
        type=Path,
        default=DEFAULT_VERDICT_STORE,
        help="Verdict store path (default: .attestline/finding-verdicts.jsonl)",
    )
    export_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the export manifest as JSON",
    )

    bench_run_parser = subparsers.add_parser(
        "bench-run",
        help=(
            "Run an external agent CLI (codex, claude) against an "
            "agent-benchmark task and capture its transcript."
        ),
        epilog=(
            "Examples:\n"
            "  python3 -m attestline.cli bench-run --agent codex "
            "--task repo-index-report --repo-root .\n"
            "  python3 -m attestline.cli bench-run --agent claude "
            "--task spec-drift-audit --repo-root . --prd-file PRD.md "
            "--score-local --out transcript.json\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    bench_run_parser.add_argument(
        "--agent",
        required=True,
        choices=bench_agent_ids(),
        help="External agent CLI to drive",
    )
    bench_run_parser.add_argument(
        "--task",
        default=None,
        help="Benchmark task id (see GET /v1/bench/agents/tasks)",
    )
    bench_run_parser.add_argument(
        "--all-tasks",
        action="store_true",
        help="Run every benchmark task and print a per-task score table",
    )
    bench_run_parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path("."),
        help="Repository root the agent should audit (default: .)",
    )
    bench_run_parser.add_argument(
        "--prd-file",
        type=Path,
        default=None,
        help="Path to the PRD markdown file supplied to the task",
    )
    bench_run_parser.add_argument(
        "--prd-path",
        default="PRD.md",
        help="Logical spec path reported to tools (default: PRD.md)",
    )
    bench_run_parser.add_argument("--ticket-id", default="")
    bench_run_parser.add_argument("--ticket-title", default="")
    bench_run_parser.add_argument("--ticket-description", default="")
    bench_run_parser.add_argument(
        "--provider",
        choices=["linear", "jira"],
        default="linear",
    )
    bench_run_parser.add_argument(
        "--diff-file",
        type=Path,
        default=None,
        help="Unified diff file for release-notes-coverage",
    )
    bench_run_parser.add_argument(
        "--telemetry-file",
        type=Path,
        default=None,
        help="JSON file with a list of telemetry event samples",
    )
    bench_run_parser.add_argument(
        "--workdir",
        type=Path,
        default=None,
        help="Working directory for the agent (default: temp dir)",
    )
    bench_run_parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Max seconds to wait for the agent (default: 600)",
    )
    bench_run_parser.add_argument(
        "--score-local",
        action="store_true",
        help="Score the transcript locally against recomputed ground truth",
    )
    bench_run_parser.add_argument(
        "--manual",
        action="store_true",
        help=(
            "Comparative baseline arm: run the same task with no Attestline "
            "MCP tools wired in — the agent answers with its native "
            "file/shell tools. Transcript is labeled '<agent> (manual)'."
        ),
    )
    bench_run_parser.add_argument(
        "--submit",
        action="store_true",
        help=(
            "POST each transcript to /v1/bench/agents/score on --api-url "
            "(repo_root must be visible to that Attestline instance)"
        ),
    )
    bench_run_parser.add_argument(
        "--api-url",
        default=os.environ.get("ATTESTLINE_API_URL", "http://localhost:8000"),
        help="Attestline API base URL for --submit (env: ATTESTLINE_API_URL)",
    )
    bench_run_parser.add_argument(
        "--api-token",
        default=os.environ.get("ATTESTLINE_API_TOKEN", ""),
        help="API token/org key for --submit (env: ATTESTLINE_API_TOKEN)",
    )
    bench_run_parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write the transcript JSON to this path",
    )
    bench_run_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the transcript (and score, with --score-local) as JSON",
    )
    bench_run_parser.add_argument(
        "--runs",
        type=int,
        default=1,
        metavar="N",
        help=(
            "Repeat each task N times and report mean/spread per task "
            "(requires --all-tasks; default: 1)"
        ),
    )

    bench_leaderboard_parser = subparsers.add_parser(
        "bench-leaderboard",
        help=(
            "Print the cross-agent benchmark leaderboard from a Attestline "
            "API instance (latest score per agent×task, ranked by mean)"
        ),
    )
    bench_leaderboard_parser.add_argument(
        "--api-url",
        default=os.environ.get("ATTESTLINE_API_URL", "http://localhost:8000"),
        help="Attestline API base URL (env: ATTESTLINE_API_URL)",
    )
    bench_leaderboard_parser.add_argument(
        "--api-token",
        default=os.environ.get("ATTESTLINE_API_TOKEN", ""),
        help="API token/org key (env: ATTESTLINE_API_TOKEN)",
    )
    bench_leaderboard_parser.add_argument(
        "--limit",
        type=int,
        default=200,
        help="Max audit events to aggregate (default: 200)",
    )
    bench_leaderboard_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the leaderboard response as JSON",
    )

    bench_doctor_parser = subparsers.add_parser(
        "bench-doctor",
        help=(
            "Health-check the external agent CLIs used by bench-run: binary "
            "on PATH, auth signal, and (with --probe) a live minimal prompt"
        ),
    )
    bench_doctor_parser.add_argument(
        "--agent",
        default=None,
        choices=bench_agent_ids(),
        help="Check a single agent (default: all)",
    )
    bench_doctor_parser.add_argument(
        "--probe",
        action="store_true",
        help="Send a real minimal prompt through each agent CLI",
    )
    bench_doctor_parser.add_argument(
        "--timeout",
        type=int,
        default=90,
        help="Max seconds per probe (default: 90)",
    )
    bench_doctor_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the doctor report as JSON",
    )

    benchmark_parser = subparsers.add_parser(
        "benchmark",
        help=(
            "Run the reproducible product benchmark (eval + suite + perf) "
            "and record the result under benchmarks/results/ with an "
            "environment tier for M3-gate evidence"
        ),
    )
    benchmark_parser.add_argument(
        "--repo",
        default=".",
        help="Repository to index for the perf legs (default: current dir)",
    )
    benchmark_parser.add_argument(
        "--environment",
        default="laboratory",
        choices=["synthetic", "laboratory", "pilot", "production"],
        help=(
            "Honesty tier stamped on the recorded run per "
            "docs/evaluation/EVALUATION_METHODOLOGY.md (default: laboratory)"
        ),
    )
    benchmark_parser.add_argument(
        "--spec",
        default=None,
        help="Spec/PRD file for the drift-audit perf leg (default: <repo>/PROJECT_SPEC.md)",
    )
    benchmark_parser.add_argument(
        "--skip-perf",
        action="store_true",
        help="Run only the deterministic eval legs (no indexing)",
    )
    benchmark_parser.add_argument(
        "--no-record",
        action="store_true",
        help="Do not persist the run artifact under benchmarks/results/",
    )
    benchmark_parser.add_argument(
        "--fail-on-regression",
        action="store_true",
        help="Exit 1 when the run regresses vs the previous same-tier record",
    )
    benchmark_parser.add_argument(
        "--dataset-dir",
        default="evals/dataset",
        help=(
            "Versioned benchmark dataset to verify + execute "
            "(default: evals/dataset; skipped when absent)"
        ),
    )
    benchmark_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the run (and delta vs previous) as JSON",
    )

    return parser
