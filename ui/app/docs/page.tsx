import Link from "next/link";
import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Docs",
  description:
    "Attestline documentation — install, index, drift checks, spec format with file-and-line citations, the full CLI command reference, MCP tools, and the HTTP API.",
};

const GITHUB = "https://github.com/creova-gif/attestline";

const SECTIONS: { group: string; items: { id?: string; href?: string; label: string }[] }[] = [
  {
    group: "PAGES",
    items: [
      { href: "/docs/cli", label: "CLI reference" },
      { href: "/docs/contracts", label: "Contracts & citations" },
    ],
  },
  {
    group: "DOCS",
    items: [
      { id: "getting-started", label: "Getting started" },
      { id: "index", label: "attestline index" },
      { id: "canvas", label: "attestline canvas" },
      { id: "serve", label: "attestline serve" },
    ],
  },
  {
    group: "REFERENCE",
    items: [
      { id: "spec-format", label: "Spec format & citations" },
      { id: "mcp", label: "MCP tools" },
      { id: "http-api", label: "HTTP API" },
    ],
  },
];

const CLI_COMMANDS: [string, string][] = [
  ["index", "Build a local RepoMap — symbols, routes, contracts, ADRs — as JSON."],
  ["drift", "Check every claim in a spec against the index (--prd). Verified, drift, stale, or fabricated."],
  ["fix-prd", "Apply citation repairs to a spec — the only server-side spec write."],
  ["canvas", "Serve the contract graph as an interactive local canvas."],
  ["checklist", "Generate an acceptance-criteria checklist from a spec."],
  ["release-notes", "Draft release notes from merged changes — labeled unverified."],
  ["flags", "Extract feature flags and their guard sites from the index."],
  ["federate", "Merge RepoMaps across repos into one contract graph."],
  ["semantic-audit", "LLM-assisted claim→evidence matching (optional embedder)."],
  ["serve", "Run the FastAPI service: orgs, artifacts, billing, benchmarks."],
  ["mcp", "Run the MCP server — 8 tools any agent CLI can call."],
  ["bench-run", "Drive codex/claude/cursor-agent/gemini/goose against benchmark tasks."],
  ["bench-leaderboard", "Print cross-agent standings from score history."],
  ["orgs", "Create orgs, issue/revoke API keys, manage workspace roots."],
  ["artifacts", "Store and query org artifacts (requirements, decisions, releases)."],
  ["audit", "Read the append-only audit log (--event/--since/--org-id filters, --json)."],
  ["doctor", "Check local install, config, and connectivity."],
  ["demo", "Walk the evidence chain on a bundled sample repo."],
];

const MCP_TOOLS = [
  "attestline_index",
  "attestline_drift",
  "attestline_checklist",
  "attestline_release_notes",
  "attestline_ticket_sync",
  "attestline_flags",
  "attestline_telemetry_verify",
  "attestline_semantic_audit",
];

export default function DocsPage() {
  return (
    <main className="mk">
      <MkNav />

      <div className="mk-docs">
        <aside className="mk-docs-side">
          {SECTIONS.map((g) => (
            <div key={g.group} className="mk-docs-group">
              <div className="mk-docs-group-label">{g.group}</div>
              {g.items.map((i) => (
                <Link
                  key={i.id ?? i.href}
                  href={i.href ?? `#${i.id}`}
                  className="mk-docs-link"
                >
                  {i.label}
                </Link>
              ))}
            </div>
          ))}
          <div className="mk-docs-group">
            <div className="mk-docs-group-label">MORE</div>
            <a href={`${GITHUB}/tree/main/docs`} className="mk-docs-link">
              Full docs on GitHub →
            </a>
            <a href="https://attestline.vercel.app/docs" className="mk-docs-link">
              OpenAPI reference →
            </a>
          </div>
        </aside>

        <article className="mk-docs-body">
          <p className="mk-eyebrow">DOCS</p>
          <h1 className="mk-docs-title">Verify your spec in one command.</h1>
          <p className="mk-docs-lede">
            Attestline turns your repo into a local contract graph, then audits every
            claim in your spec against it. Everything below runs on your machine —
            the index never leaves it.
          </p>

          <section id="getting-started" className="mk-docs-section">
            <h2>Getting started</h2>
            <div className="mk-docs-term">
              <div>$ pip install attestline</div>
              <div>$ attestline index --repo ./your-repo</div>
              <div className="mk-docs-term-dim">$ attestline drift --prd PROJECT_SPEC.md</div>
            </div>
            <p>
              Three commands take you from zero to a cited audit. <code>index</code>{" "}
              scans the repo and writes a RepoMap (JSON); <code>drift</code> checks each
              spec claim against that map and reports verified, drifted, stale, or
              fabricated citations. Add <code>--json</code>, <code>--md</code>, or{" "}
              <code>--sarif</code> for machine-readable output;{" "}
              <code>--fail-on-drift</code> exits 1 on any blocking finding — the CI gate.{" "}
              <code>attestline demo</code> walks the whole flow on a bundled sample.
            </p>
          </section>

          <section id="index" className="mk-docs-section">
            <h2>attestline index</h2>
            <div className="mk-docs-term">
              <div>$ attestline index --repo . --output repo_map.json</div>
            </div>
            <p>
              Extracts contracts from Pydantic models, FastAPI routes, Zod schemas,
              Next.js App Router routes, OpenAPI specs, SQL DDL, telemetry calls, and
              ADRs. Files over 2&nbsp;MB are skipped; the map is deterministic — same
              repo, same index, every time.
            </p>
          </section>

          <section id="canvas" className="mk-docs-section">
            <h2>attestline canvas</h2>
            <div className="mk-docs-term">
              <div>$ attestline canvas --prd PRD.md --repo . --output canvas.html</div>
            </div>
            <p>
              Serves the contract graph as an interactive local canvas — symbols,
              routes, and contracts as nodes, citations as edges. Useful for seeing
              which spec claims depend on which code before a refactor.
            </p>
          </section>

          <section id="serve" className="mk-docs-section">
            <h2>attestline serve</h2>
            <div className="mk-docs-term">
              <div>$ attestline serve --port 8000</div>
            </div>
            <p>
              Runs the FastAPI service locally: orgs and API keys, artifacts,
              drift/audit endpoints, billing, benchmarks, and the GitHub App webhook
              receiver. Configure with <code>ATTESTLINE_*</code> env vars — see{" "}
              <code>.env.example</code>. The hosted instance is at{" "}
              <a href="https://attestline.vercel.app/docs">attestline.vercel.app/docs</a>.
            </p>
          </section>

          <section id="spec-format" className="mk-docs-section">
            <h2>Spec format &amp; citations</h2>
            <p>
              Specs are markdown. Claims live as bullets under headings; each claim
              that references code carries a citation in <code>path/to/file:line</code>{" "}
              format. The audit resolves every citation against the index — a path or
              symbol that doesn&apos;t exist is a <strong>fabricated</strong> finding,
              not a warning.
            </p>
            <div className="mk-docs-term">
              <div>- Orders API returns 409 on duplicate order_id</div>
              <div className="mk-docs-term-dim">  → src/api/orders.py:142</div>
            </div>
            <p>
              Acceptance criteria follow the gstack card format:{" "}
              <code>protects=&lt;behavior&gt;; fails_when=&lt;condition&gt;; no_claim=&lt;scope&gt;</code>.
              Contract kinds and verdicts: <Link href="/docs/contracts">Contracts &amp; citations</Link>. Full rules:{" "} <a href={`${GITHUB}/blob/main/rules/attestline-citations.mdc`}>attestline-citations.mdc</a>.
            </p>
          </section>

          <section id="cli" className="mk-docs-section">
            <h2>CLI commands</h2>
            <p>
              Twenty-eight subcommands — the table shows the most-used; the{" "}
              <Link href="/docs/cli">full CLI reference</Link> lists every command
              with flags and examples verified against <code>--help</code>.
            </p>
            <div className="mk-docs-table">
              {CLI_COMMANDS.map(([cmd, desc]) => (
                <div key={cmd} className="mk-docs-row">
                  <code className="mk-docs-cmd">attestline {cmd}</code>
                  <span className="mk-docs-desc">{desc}</span>
                </div>
              ))}
            </div>
            <p className="mk-docs-note">
              Every command supports <code>--help</code> and most support{" "}
              <code>--json</code>. Agents: prefer non-interactive flags and piped
              output — see the cli-for-agents conventions in the repo rules.
            </p>
          </section>

          <section id="mcp" className="mk-docs-section">
            <h2>MCP tools</h2>
            <p>
              <code>attestline mcp</code> exposes eight tools over stdio so any MCP
              client — Cursor, Claude Code, Codex, Gemini — can index, audit, and
              score against your repo:
            </p>
            <div className="mk-docs-chips">
              {MCP_TOOLS.map((t) => (
                <code key={t} className="mk-docs-chip">
                  {t}
                </code>
              ))}
            </div>
            <p>
              The Benchmarks view in the workspace shows the live tool catalog from{" "}
              <code>GET /v1/mcp/tools</code>, plus per-agent leaderboards fed by{" "}
              <code>bench-run --submit</code>.
            </p>
          </section>

          <section id="http-api" className="mk-docs-section">
            <h2>HTTP API</h2>
            <p>
              The hosted API serves 80+ endpoints under <code>/v1</code> — orgs, keys,
              workspace roots, artifacts, drift/audit runs, billing (Stripe), GitHub
              App, webhooks, benchmarks, and federation. Authenticate with an org key
              (<code>X-Attestline-Token</code>) or deployment token.
            </p>
            <p>
              Interactive reference:{" "}
              <a href="https://attestline.vercel.app/docs">attestline.vercel.app/docs</a>{" "}
              · machine-readable:{" "}
              <a href="https://attestline.vercel.app/openapi.json">openapi.json</a> ·
              deeper guides in{" "}
              <a href={`${GITHUB}/tree/main/docs`}>docs/ on GitHub</a>.
            </p>
          </section>

          <p className="mk-docs-foot">
            Something missing or wrong?{" "}
            <a href={`${GITHUB}/issues`}>Open an issue</a> — the audit trail for this
            page is the repo itself.
          </p>
        </article>
      </div>

      <MkFooter />
    </main>
  );
}
