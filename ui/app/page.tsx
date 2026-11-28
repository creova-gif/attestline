import Link from "next/link";

const FEATURES: { title: string; body: string }[] = [
  {
    title: "Drift audit",
    body: "Compares spec-declared models, routes, and fields against the indexed AST contracts and reports what drifted.",
  },
  {
    title: "Citation verification",
    body: "Every file:line claim in the spec is resolved against the repo. Fabricated citations are flagged, not trusted.",
  },
  {
    title: "Flag audit",
    body: "Cross-references feature flags in the spec against call sites in the code — in both directions.",
  },
  {
    title: "Telemetry verify",
    body: "Checks the spec's event taxonomy against instrumentation actually emitted by the codebase.",
  },
  {
    title: "Release notes",
    body: "Generates covered/uncovered release entries from a diff, labeled so nothing unverified ships as confirmed.",
  },
  {
    title: "Ticket sync",
    body: "Audits a Linear or Jira ticket body against repo contracts and produces a comment for review.",
  },
];

const STEPS = [
  { cmd: "pip install pmcursor", note: "install the CLI" },
  { cmd: "pmcursor index --repo .", note: "index repo contracts" },
  { cmd: "pmcursor drift --prd PROJECT_SPEC.md", note: "audit the spec" },
];

export default function Page() {
  return (
    <main className="landing">
      <header className="landing-nav">
        <span className="brand">
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="4" width="2.5" height="16" fill="#B9F76B" />
            <rect x="8" y="7" width="13" height="2.5" fill="#F1F5EF" />
            <rect x="8" y="14.5" width="13" height="2.5" fill="#F1F5EF" />
          </svg>
          pmcursor
        </span>
        <Link className="btn" href="/workspace">
          Open workspace
        </Link>
      </header>

      <section className="hero">
        <p className="eyebrow">spec-vs-code verification</p>
        <h1>
          The spec says what should exist.
          <br />
          Prove what does.
        </h1>
        <p className="lede">
          PMCursor indexes the contracts in a repository — models, routes,
          telemetry, ADRs — and audits the spec against them, including
          checking whether its citations are real.
        </p>
        <div className="hero-cta">
          <Link className="btn" href="/workspace">
            Open the workspace
          </Link>
          <a className="btn ghost" href="#install">
            Install the CLI
          </a>
        </div>
      </section>

      <section className="install" id="install">
        <h2 className="section-title">From zero to audit</h2>
        <div className="term">
          {STEPS.map((s) => (
            <div className="term-line" key={s.cmd}>
              <span className="term-prompt">$</span>
              <code>{s.cmd}</code>
              <span className="term-note">{s.note}</span>
            </div>
          ))}
        </div>
      </section>

      <section>
        <h2 className="section-title">What it verifies</h2>
        <div className="card-grid">
          {FEATURES.map((f) => (
            <div className="ev-card" key={f.title}>
              <div className="ev-head">{f.title}</div>
              <div className="ev-body">{f.body}</div>
            </div>
          ))}
        </div>
      </section>

      <footer className="landing-footer">
        <p>
          Local-first — the spec stays on this machine unless you explicitly
          publish. Claude mode sends drift findings to Anthropic. Deterministic
          checks are labeled; LLM output is always marked ai-assisted.
        </p>
        <p className="mono">pmcursor · ui 0.3.0 · api v1</p>
      </footer>
    </main>
  );
}
