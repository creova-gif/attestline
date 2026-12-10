import Link from "next/link";
import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Contracts & citations",
  description:
    "What attestline indexes — model, route, telemetry, and ADR contracts — and the file:line citation syntax every spec claim must carry.",
};

const GITHUB = "https://github.com/creova-gif/attestline";

const CONTRACTS = [
  {
    name: "ModelContract",
    source: "Pydantic models (also Zod schemas, SQL tables)",
    fields: "name, file_path, line, base_classes, fields[]",
    example: "class Order(BaseModel) → api/orders.py:42",
  },
  {
    name: "RouteContract",
    source: "FastAPI / framework routes",
    fields: "method, path, function_name, file_path, line, request_model, response_model",
    example: "POST /v1/orders → api/routes.py:118",
  },
  {
    name: "TelemetryContract",
    source: "Telemetry event definitions in code",
    fields: "event_name, source_kind, properties[], file_path, line",
    example: "track('checkout_completed') → src/telemetry.ts:77",
  },
  {
    name: "ADRContract",
    source: "docs/adr/*.md decision records",
    fields: "adr_id, title, status, file_path, line",
    example: "ADR-040 → docs/adr/040-citation-repair-flow.md:1",
  },
];

const VERDICTS = [
  {
    verdict: "verified",
    color: "var(--pmc-signal, #b9f76b)",
    desc: "The claim's citation resolves and the referenced contract matches what the spec asserts.",
  },
  {
    verdict: "drift",
    color: "#FFB454",
    desc: "The citation resolves but the contract has moved — renamed field, changed type, shifted line, removed route.",
  },
  {
    verdict: "stale",
    color: "#C4B5FD",
    desc: "The cited file:line no longer points at the claimed symbol — the code moved on.",
  },
  {
    verdict: "fabricated",
    color: "#FF8585",
    desc: "The citation does not resolve at all — the path, symbol, or line does not exist in the index.",
  },
  {
    verdict: "unverified",
    color: "#93A1B5",
    desc: "No citation was provided, so the claim cannot be checked — reported honestly, never guessed.",
  },
];

const NAV = [
  { href: "/docs", label: "Docs home" },
  { href: "/docs/cli", label: "CLI reference" },
  { href: "/docs/contracts", label: "Contracts & citations" },
  { href: "/changelog", label: "Changelog" },
];

export default function ContractsDocsPage() {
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
            <div className="mk-docs-group-label">ON THIS PAGE</div>
            <a href="#contracts" className="mk-docs-link">Contract kinds</a>
            <a href="#citations" className="mk-docs-link">Citation syntax</a>
            <a href="#verdicts" className="mk-docs-link">Verdicts</a>
            <a href="#acceptance" className="mk-docs-link">Acceptance cards</a>
          </div>
          <div className="mk-docs-group">
            <div className="mk-docs-group-label">MORE</div>
            <a href={`${GITHUB}/blob/main/rules/attestline-citations.mdc`} className="mk-docs-link">
              Citation rules →
            </a>
            <a href={`${GITHUB}/tree/main/docs/adr`} className="mk-docs-link">
              ADRs →
            </a>
          </div>
        </aside>
        <article className="mk-docs-body">
          <p className="mk-eyebrow">REFERENCE</p>
          <h1 className="mk-docs-title">Contracts &amp; citations</h1>
          <p className="mk-docs-lede">
            Attestline does not read prose — it resolves claims against an index of
            machine-checkable contracts. This page documents what gets indexed and
            the citation syntax specs must use.
          </p>

          <section id="contracts" className="mk-docs-section">
            <h2>Contract kinds</h2>
            <p>
              <code>attestline index</code> walks the repo and extracts four contract
              families. Every contract carries a <code>file_path</code> and{" "}
              <code>line</code>, which is what makes citations resolvable.
            </p>
            <div className="mk-docs-table">
              {CONTRACTS.map((c) => (
                <div key={c.name} className="mk-docs-row mk-docs-row-col">
                  <div className="mk-docs-cmd-row">
                    <code className="mk-docs-cmd">{c.name}</code>
                    <code className="mk-docs-example">{c.example}</code>
                  </div>
                  <span className="mk-docs-desc">
                    <strong>{c.source}.</strong> {c.fields}.
                  </span>
                </div>
              ))}
            </div>
            <p>
              Model fields nest inside their model as <code>FieldContract</code>{" "}
              entries, so a spec can cite a specific field —{" "}
              <code>Order.total_cents</code> — not just the class.
            </p>
          </section>

          <section id="citations" className="mk-docs-section">
            <h2>Citation syntax</h2>
            <p>
              Any claim about code carries a citation in{" "}
              <code>path/to/file:line</code> format. The audit resolves every
              citation against the index — a path or line that does not resolve is
              reported as fabricated, not silently dropped.
            </p>
            <div className="mk-docs-term">
              <div className="mk-docs-term-dim"># in your spec</div>
              <div>
                Orders are capped at $500 per transaction{" "}
                <span className="mk-docs-cmd">→ src/api/orders.py:142</span>
              </div>
              <div className="mk-docs-term-dim"># what drift checks</div>
              <div>
                Does <code>src/api/orders.py</code> line 142 still define the
                order-creation route, and does its contract match the claim?
              </div>
            </div>
            <p>
              Full rules — including the zero-fabricated-citations policy and the
              contract-first verification workflow — live in{" "}
              <a href={`${GITHUB}/blob/main/rules/attestline-citations.mdc`}>
                rules/attestline-citations.mdc
              </a>
              , which ships as a Cursor rule so agents enforce it while writing.
            </p>
          </section>

          <section id="verdicts" className="mk-docs-section">
            <h2>Verdicts</h2>
            <p>
              <code>attestline drift</code> and <code>semantic-audit</code> classify
              every claim into one of five verdicts:
            </p>
            <div className="mk-docs-table">
              {VERDICTS.map((v) => (
                <div key={v.verdict} className="mk-docs-row">
                  <code className="mk-docs-cmd" style={{ color: v.color }}>
                    {v.verdict}
                  </code>
                  <span className="mk-docs-desc">{v.desc}</span>
                </div>
              ))}
            </div>
            <p>
              Drift findings and fabricated citations are deterministic — the same
              spec against the same repo always produces the same verdicts.{" "}
              <code>semantic-audit --offline</code> extracts claims and candidate
              evidence without LLM verdicts; the LLM pass is opt-in.
            </p>
          </section>

          <section id="acceptance" className="mk-docs-section">
            <h2>Acceptance criteria cards</h2>
            <p>
              Every acceptance test in a spec states its verification card so a
              reviewer — human or agent — knows what passing actually proves:
            </p>
            <div className="mk-docs-term">
              <div>
                protects=&lt;observable behavior&gt;; fails_when=&lt;broken
                condition&gt;; no_claim=&lt;what passing does not prove&gt;
              </div>
            </div>
            <p>
              Example:{" "}
              <code>
                protects=orders above $500 are rejected; fails_when=the cap check is
                removed; no_claim=does not prove currency conversion is correct
              </code>
              .
            </p>
          </section>

          <p className="mk-docs-note">
            Machine-readable details: <code>RepoMap</code>, <code>DriftReport</code>,
            and friends are Pydantic models in{" "}
            <a href={`${GITHUB}/blob/main/src/attestline/models.py`}>src/attestline/models.py</a>.
          </p>
        </article>
      </div>
      <MkFooter />
    </div>
  );
}
