import Link from "next/link";
import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "CLI reference",
  description:
    "Every attestline subcommand — usage, flags, and examples verified against the engine's --help output. Real CLI output only.",
};

const GITHUB = "https://github.com/creova-gif/attestline";

type Cmd = { name: string; desc: string; example: string };
type Group = { label: string; cmds: Cmd[] };

const GROUPS: Group[] = [
  {
    label: "VERIFY",
    cmds: [
      {
        name: "index",
        desc: "Index Pydantic, Zod, OpenAPI, SQL, telemetry, and ADR contracts into a JSON RepoMap.",
        example: "attestline index --repo . --json",
      },
      {
        name: "drift",
        desc: "Check a PRD or spec markdown file for schema/route/telemetry drift and fabricated file:line citations. --fail-on-drift exits 1 on findings; --sarif emits SARIF 2.1.0.",
        example: "attestline drift --prd PROJECT_SPEC.md --repo . --fail-on-drift",
      },
      {
        name: "fix-prd",
        desc: "Repair shifted file:line citations and mismatched Model.field types in a PRD. Dry-run by default; --write applies repairs.",
        example: "attestline fix-prd --prd PRD.md --repo . --write --json",
      },
      {
        name: "semantic-audit",
        desc: "Judge whether code behavior implements each normative spec claim — Claude when configured, deterministic evidence-only with --offline.",
        example: "attestline semantic-audit --prd PROJECT_SPEC.md --repo . --md",
      },
      {
        name: "summarize",
        desc: "Summarize a PRD drift audit into a PM-facing narrative (Claude when configured, deterministic otherwise).",
        example: "attestline summarize --prd PROJECT_SPEC.md --repo . --offline",
      },
      {
        name: "pr-impact",
        desc: "Map a unified git diff to impacted RepoMap contracts and PRD references. Emits a GitHub PR Markdown comment by default.",
        example: "attestline pr-impact --prd PRD.md --repo . --base main",
      },
      {
        name: "release-notes",
        desc: "Generate release notes and PRD scope coverage from a git diff or diff file.",
        example: "attestline release-notes --prd PRD.md --repo . --diff-file pr.diff --version v1.2.0",
      },
      {
        name: "ticket-sync",
        desc: "Audit a Linear or Jira ticket body against RepoMap contracts. --fail-on-drift exits 1 on findings.",
        example: "attestline ticket-sync --id ENG-42 --title \"Add auth\" --body-file ticket.md --repo .",
      },
      {
        name: "checklist",
        desc: "Generate an edge-case checklist for a repo, optionally tailored by a PRD.",
        example: "attestline checklist --repo . --prd PROJECT_SPEC.md --output checklist.md",
      },
      {
        name: "flags",
        desc: "Extract feature flags or audit PRD flag & rollback coverage against a repository.",
        example: "attestline flags --repo . --prd PROJECT_SPEC.md",
      },
      {
        name: "federate",
        desc: "Index and merge multiple repositories under alias=path prefixes, optionally checking PRD drift against the federated RepoMap.",
        example: "attestline federate --repos api=./backend web=./frontend --prd SPEC.md",
      },
      {
        name: "telemetry-verify",
        desc: "Verify observed runtime telemetry samples against indexed TelemetryContract definitions — from a JSON/NDJSON file or live Langfuse/BigQuery.",
        example: "attestline telemetry-verify --repo . --events-file events.json",
      },
    ],
  },
  {
    label: "BUILD & INSPECT",
    cmds: [
      {
        name: "canvas",
        desc: "Render PRD claims, repo contracts, routes, and citations as an interactive HTML canvas.",
        example: "attestline canvas --prd PRD.md --repo . --output canvas.html",
      },
      {
        name: "dashboard",
        desc: "Compute an organization alignment summary across contracts, flags, drift, coverage, and checklist.",
        example: "attestline dashboard --repo . --prd PROJECT_SPEC.md --json",
      },
      {
        name: "doctor",
        desc: "Run environment, plugin, and configuration diagnostics — Python version, extras, secrets, and store wiring.",
        example: "attestline doctor --repo .",
      },
      {
        name: "validate-plugin",
        desc: "Validate a .cursor-plugin/plugin.json manifest against the repo.",
        example: "attestline validate-plugin --repo . --json",
      },
    ],
  },
  {
    label: "EVALS",
    cmds: [
      {
        name: "eval",
        desc: "Run the deterministic evaluation suite and emit the result.",
        example: "attestline eval --json",
      },
      {
        name: "eval-suite",
        desc: "Run the full eval suite including the agent-benchmark harness checks.",
        example: "attestline eval-suite --json",
      },
    ],
  },
  {
    label: "SERVE & AGENTS",
    cmds: [
      {
        name: "serve",
        desc: "Start the Attestline FastAPI server (orgs, artifacts, billing, benchmarks, webhooks).",
        example: "attestline serve --host 127.0.0.1 --port 8000",
      },
      {
        name: "mcp",
        desc: "Start the Attestline stdio MCP server — eight tools for indexing, drift, flags, release notes, telemetry, semantic audit, and PR impact. --workspace-root confines repo_root arguments.",
        example: "attestline mcp --workspace-root .",
      },
    ],
  },
  {
    label: "ORG & ARTIFACTS",
    cmds: [
      {
        name: "orgs",
        desc: "Manage team organizations and API keys — create, list, issue-key, revoke-key, roots, GitHub-org SSO allowlist, quota, plan, backend migrate (file/sqlite/postgres).",
        example: "attestline orgs create --name Acme && attestline orgs issue-key --org-id acme --label ci",
      },
      {
        name: "artifacts",
        desc: "Manage org-owned product artifacts — source/insight/opportunity/requirement/roadmap_item/experiment/release/decision — with evidence links, RICE scoring, freshness re-checks, and custom fields.",
        example: "attestline artifacts create --org-id acme --kind requirement --title \"SSO login\"",
      },
      {
        name: "prd",
        desc: "Draft a PRD markdown document from the org artifact graph (prd draft).",
        example: "attestline prd draft --org-id acme --product web --out PRD.md",
      },
      {
        name: "handoff",
        desc: "Hand a requirement artifact to Keelway as a gated task; prints a receipt.",
        example: "attestline handoff REQ-abc123 --org-id acme",
      },
      {
        name: "roadmap",
        desc: "Show the org roadmap — horizon-grouped items with releases and linked requirements.",
        example: "attestline roadmap --org-id acme --json",
      },
      {
        name: "onboard",
        desc: "Show the org's onboarding checklist — funnel steps computed from stored artifacts.",
        example: "attestline onboard --org-id acme",
      },
      {
        name: "demo",
        desc: "Seed a demo org with the full evidence chain (idempotent; default org 'demo'). --repo-root enables verified contract/telemetry links.",
        example: "attestline demo --repo-root . --json",
      },
    ],
  },
  {
    label: "INTEGRATIONS",
    cmds: [
      {
        name: "publish",
        desc: "Publish a comment to a GitHub PR, Linear issue, or Jira issue. --dry-run validates without sending.",
        example: "attestline publish --provider github --target owner/repo#42 --body-file comment.md --dry-run",
      },
      {
        name: "github-app",
        desc: "GitHub App manifest flow — manifest (emit creation JSON), convert (exchange code), token (mint installation token).",
        example: "attestline github-app manifest --webhook-url https://example.com/v1/webhooks/github",
      },
    ],
  },
  {
    label: "BENCHMARKS",
    cmds: [
      {
        name: "bench-run",
        desc: "Drive an external agent CLI (codex, claude, cursor-agent, gemini, goose) against a benchmark task, capture its transcript, score locally, and optionally --submit to the org leaderboard. --all-tasks runs the full catalog; --runs N repeats for mean/spread.",
        example: "attestline bench-run --agent codex --all-tasks --runs 3 --score-local --submit",
      },
      {
        name: "bench-leaderboard",
        desc: "Print the cross-agent benchmark leaderboard — latest score per agent×task, ranked by mean.",
        example: "attestline bench-leaderboard --api-url https://attestline.vercel.app --api-token <org-key>",
      },
      {
        name: "bench-doctor",
        desc: "Health-check the external agent CLIs used by bench-run: binary on PATH, cheap auth signal (status command or API-key env), and — with --probe — a real minimal prompt through each agent.",
        example: "attestline bench-doctor --probe",
      },
      {
        name: "benchmark",
        desc: "Run the reproducible product benchmark (eval + suite + perf legs + versioned dataset cases via --dataset-dir), record an environment-tiered artifact under benchmarks/results/, and diff against the previous same-tier run — the M3-gate evidence harness.",
        example: "attestline benchmark --repo . --environment pilot --fail-on-regression",
      },
    ],
  },
  {
    label: "AUDIT LOG",
    cmds: [
      {
        name: "audit",
        desc: "Query the persisted audit log (ATTESTLINE_AUDIT_LOG store) — filter by org, event name, and since-timestamp.",
        example: "attestline audit --org-id acme --event org_key_issued --limit 50",
      },
      {
        name: "audit-verify",
        desc: "Verify the audit log's tamper-evident hash chain — detects edited, deleted, or reordered records across rotated generations.",
        example: "attestline audit-verify --store /var/log/audit.jsonl",
      },
      {
        name: "verdict",
        desc: "Record an opt-in verdict on a drift finding (true/false positive, wont-fix, fixed, duplicate) into a local label store; --export produces a portable schema-versioned taxonomy file. Labels never leave the machine unless you export them.",
        example: "attestline verdict --from-drift report.json --index 0 --verdict false_positive --category vendored_code",
      },
      {
        name: "export",
        desc: "Export all customer data — org registry, artifacts, audit log generations, verdict labels — into a portable directory with a sha256 manifest. Data portability by design; nothing is locked in.",
        example: "attestline export --out ./attestline-export --org-id acme",
      },
    ],
  },
];

const DOCTOR_OUTPUT = `Attestline Doctor
  python_version                   : 3.11.7
  server_extra_available           : available
  plugin_valid                     : valid
  api_token_configured             : unset
  github_webhook_secret_configured : unset
  linear_webhook_secret_configured : unset
  jira_webhook_secret_configured   : unset
  github_app_configured            : unset
  org_store_configured             : unset
  sso_configured                   : unset
  audit_log_configured             : unset`;

const ONBOARD_OUTPUT = `docs-demo\t8/9 steps
  [x] Ingest customer feedback as source artifacts\tSRC-c08d73
  [x] Turn feedback into a requirement\tREQ-5806d4
  [x] Link the requirement to evidence\tINS-a5908f
  [x] Verify a link against the repo index\tINS-a5908f
  [x] Score an artifact (RICE attrs complete)\tREQ-5806d4
  [x] Place work on the roadmap\tRMP-c8310c
  [x] Scope a release to requirements\tREL-32bc9f
  [x] Record a product decision\tDEC-c2c76e
  [ ] Hand a requirement to engineering (Keelway)
next: handed_off
  attestline handoff <requirement-id>`;

const NAV = [
  { href: "/docs", label: "Docs home" },
  { href: "/docs/cli", label: "CLI reference" },
  { href: "/docs/contracts", label: "Contracts & citations" },
  { href: "/changelog", label: "Changelog" },
];

export default function CliDocsPage() {
  return (
    <div className="mk-page">
      <MkNav />
      <div className="mk-docs">
        <aside className="mk-docs-side">
          <div className="mk-docs-group">
            <div className="mk-docs-group-label">DOCS</div>
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className="mk-docs-link">
                {n.label}
              </Link>
            ))}
          </div>
          <div className="mk-docs-group">
            <div className="mk-docs-group-label">REFERENCE</div>
            <a href="#top" className="mk-docs-link">
              CLI commands
            </a>
            <a href="#real-output" className="mk-docs-link">
              Real output
            </a>
          </div>
          <div className="mk-docs-group">
            <div className="mk-docs-group-label">MORE</div>
            <a href={`${GITHUB}/tree/main/docs`} className="mk-docs-link">
              Repo docs →
            </a>
            <a href="https://attestline.vercel.app/docs" className="mk-docs-link">
              HTTP API →
            </a>
          </div>
        </aside>
        <article className="mk-docs-body" id="top">
          <p className="mk-eyebrow">REFERENCE</p>
          <h1 className="mk-docs-title">CLI reference</h1>
          <p className="mk-docs-lede">
            Thirty-five subcommands, every flag verified against{" "}
            <code>attestline &lt;cmd&gt; --help</code>. Install with{" "}
            <code>pip install attestline</code> or run from a checkout with{" "}
            <code>uv run attestline</code>.
          </p>

          {GROUPS.map((g) => (
            <section key={g.label} className="mk-docs-section">
              <h2>{g.label.toLowerCase()}</h2>
              <div className="mk-docs-table">
                {g.cmds.map((c) => (
                  <div key={c.name} className="mk-docs-row mk-docs-row-col">
                    <div className="mk-docs-cmd-row">
                      <code className="mk-docs-cmd">attestline {c.name}</code>
                      <code className="mk-docs-example">{c.example}</code>
                    </div>
                    <span className="mk-docs-desc">{c.desc}</span>
                  </div>
                ))}
              </div>
            </section>
          ))}

          <section id="real-output" className="mk-docs-section">
            <h2>Real output</h2>
            <p>
              Captured from <code>attestline doctor</code> and{" "}
              <code>attestline demo</code> + <code>attestline onboard</code> — no
              mocked terminals.
            </p>
            <div className="mk-docs-term">
              <div>$ attestline doctor --repo .</div>
              <pre>{DOCTOR_OUTPUT}</pre>
            </div>
            <div className="mk-docs-term">
              <div>$ attestline demo --store /tmp/demo.json --org-id docs-demo --repo-root .</div>
              <div>$ attestline onboard --store /tmp/demo.json --org-id docs-demo</div>
              <pre>{ONBOARD_OUTPUT}</pre>
            </div>
          </section>

          <p className="mk-docs-note">
            Every command also runs through the MCP server — see{" "}
            <Link href="/docs#mcp">MCP tools</Link> — and the HTTP API at{" "}
            <a href="https://attestline.vercel.app/docs">attestline.vercel.app/docs</a>.
          </p>
        </article>
      </div>
      <MkFooter />
    </div>
  );
}
