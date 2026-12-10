import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Changelog",
  description:
    "Every Attestline release, cited. Version history for the CLI, MCP server, and workspace — from the first index to agent benchmarking.",
};

const GITHUB = "https://github.com/creova-gif/attestline";

const LATEST = {
  version: "Unreleased",
  date: "main",
  highlights: [
    "PMCursor → Attestline rename across package, CLI, MCP tools, env vars, and brand",
    "Marketing site: docs, changelog, compare, security, and enterprise pages",
    "bench-run --runs N for variance-aware agent benchmarking",
    "Agent leaderboard: API, Benchmarks UI card, and bench-leaderboard CLI",
    "Vercel API deploy fix — fastapi moved to core dependencies",
  ],
};

const VERSIONS: { version: string; date: string; highlights: string[] }[] = [
  {
    version: "0.5.1",
    date: "2026-12-01",
    highlights: [
      "Production billing: Team plan $29/mo self-serve via Stripe Checkout, customer portal, cancel/resume, signature-verified webhooks",
      "Vercel serverless deployment backed by Neon Postgres",
      "Stripe Tax at checkout (automatic_tax + billing address collection)",
    ],
  },
  {
    version: "0.5.0",
    date: "2026-12-01",
    highlights: [
      "Repo disconnect: revoke a workspace root, purge cached indexes, audit-logged",
      "Disconnect flow in the workspace UI with exports and re-verify notes",
    ],
  },
  {
    version: "0.4.0",
    date: "2026-11-29",
    highlights: [
      "Embedding-based evidence retrieval for semantic-audit (OpenAI-compatible /embeddings)",
      "PostgreSQL org-registry backend for multi-replica deployments",
      "Workspace views: PRD editor, repo list, system states, members & roles",
    ],
  },
  {
    version: "0.3.0",
    date: "2026-11-28",
    highlights: [
      "Hardened CI supply chain: SHA-pinned actions, least-privilege tokens",
      "ADR index and contract explorer in the workspace",
    ],
  },
  {
    version: "0.2.0",
    date: "2026-11-28",
    highlights: [
      "GitHub App PR automation: merge-queue checks, check-run reruns, drift comment upserts",
      "App manifest requests least-privilege permissions only",
    ],
  },
  {
    version: "0.1.0",
    date: "2026-11-25",
    highlights: [
      "Contract extractors: Pydantic, FastAPI, Zod, Next.js routes, OpenAPI, SQL DDL",
      "Telemetry contract indexing + PRD telemetry drift checks",
      "PR impact analysis and automated PRD repair (fix-prd)",
    ],
  },
];

export default function ChangelogPage() {
  return (
    <main className="mk">
      <MkNav />

      <section className="mk-section mk-changelog">
        <p className="mk-eyebrow">CHANGELOG</p>
        <h1 className="mk-changelog-title">Every release, cited.</h1>
        <p className="mk-sub">
          The same discipline we sell, applied to ourselves: every entry links to the
          code that shipped it.{" "}
          <a href={`${GITHUB}/blob/main/CHANGELOG.md`}>Full changelog on GitHub →</a>
        </p>

        <div className="mk-cl-card mk-cl-latest">
          <div className="mk-cl-head">
            <span className="mk-cl-version">{LATEST.version}</span>
            <span className="mk-cl-date mono">{LATEST.date}</span>
            <span className="mk-cl-tag mk-tone-signal">LATEST</span>
          </div>
          <ul className="mk-cl-items">
            {LATEST.highlights.map((h) => (
              <li key={h}>{h}</li>
            ))}
          </ul>
        </div>

        {VERSIONS.map((v) => (
          <div key={v.version} className="mk-cl-card">
            <div className="mk-cl-head">
              <span className="mk-cl-version">{v.version}</span>
              <span className="mk-cl-date mono">{v.date}</span>
            </div>
            <ul className="mk-cl-items">
              {v.highlights.map((h) => (
                <li key={h}>{h}</li>
              ))}
            </ul>
          </div>
        ))}
      </section>

      <MkFooter />
    </main>
  );
}
