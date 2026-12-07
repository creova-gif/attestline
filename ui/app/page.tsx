import Link from "next/link";
import CopyCommand from "@/components/CopyCommand";
import HeroTerminal from "@/components/HeroTerminal";
import Reveal from "@/components/Reveal";

const GITHUB = "https://github.com/creova-gif/attestline";

const FEATURES = [
  {
    n: "01",
    tone: "signal" as const,
    title: "Cites sources or says so.",
    body: "Every requirement in your spec resolves to a file and a line — or the audit says it doesn't. No inferred confidence, no vibes.",
    card: "audit",
  },
  {
    n: "02",
    tone: "azure" as const,
    title: "Drift caught at PR time.",
    body: "The index diff runs in CI. When code moves a cited line, the spec knows before your reviewer does.",
    card: "gate",
  },
  {
    n: "03",
    tone: "lavender" as const,
    title: "AI assist, labeled honestly.",
    body: "Generated checklists and release notes ship in the interface — always marked ◈ unverified, never dressed as evidence.",
    card: "generated",
  },
];

const STEPS = [
  {
    n: "01",
    title: "Index",
    body: "Your repo becomes a local contract graph — symbols, routes, contracts. Nothing leaves the machine.",
    cmd: "$ attestline index .",
    note: "✓ 1,204 files · 214 citations",
    noteTone: "signal" as const,
  },
  {
    n: "02",
    title: "Audit",
    body: "Every claim in the spec is checked against the index. Verified, drifted, stale — or fabricated.",
    cmd: "$ attestline audit spec.md",
    note: "~ 4 drift   ✗ 1 blocking",
    noteTone: "mixed" as const,
  },
  {
    n: "03",
    title: "Gate",
    body: "CI runs the same audit on every PR. Alignment ≥90 with zero blocking findings, or the merge waits.",
    cmd: "checks: ✓ build ✓ test ✗ drift-gate",
    note: "",
    noteTone: "plain" as const,
  },
];

const PLANS = [
  {
    tag: "OPEN SOURCE",
    name: "Community",
    price: "$0",
    priceNote: "",
    features: [
      "Full CLI: index · audit · canvas · serve",
      "Unlimited repos, local index",
      "Drift + fabricated-citation detection",
      "Community support",
    ],
    cta: "pip install attestline",
    ctaHref: "#install",
    highlight: false,
  },
  {
    tag: "TEAM",
    name: "Team",
    price: "$29",
    priceNote: "/mo",
    features: [
      "Everything in Community, plus:",
      "Living PRD workspace (web)",
      "Shared index + CI drift gates",
      "Release readiness score + ship gate",
      "PR annotations",
    ],
    cta: "Open workspace",
    ctaHref: "/workspace",
    highlight: true,
  },
  {
    tag: "ENTERPRISE",
    name: "Enterprise",
    price: "Custom",
    priceNote: "",
    features: [
      "Everything in Team, plus:",
      "SSO / SCIM · audit log export",
      "Self-hosted index service",
      "Spec-as-code policy packs",
      "SLA + dedicated support",
    ],
    cta: "Contact us",
    ctaHref: GITHUB,
    highlight: false,
  },
];

const FAQS = [
  {
    q: "Does it send my code anywhere?",
    a: "No. The index is built and stored locally. The optional AI assist sends only the claim being drafted — never the repo — and its output is quarantined in the lavender GENERATED treatment until a human verifies it.",
  },
  {
    q: "How is this different from an AI that writes docs?",
    a: "Generation tools produce prose. Attestline checks claims deterministically against an index of your actual symbols, routes, and contracts — a fabricated citation fails the audit, it doesn't get published.",
  },
  {
    q: "What does the ship gate actually block on?",
    a: "Alignment below 90, or any blocking finding — e.g., a citation whose symbol doesn't exist in the index. Drift and stale findings warn but don't block. Thresholds are configurable per repo.",
  },
  {
    q: "Can external agents use it too?",
    a: "Yes — Attestline ships an MCP server and a benchmark harness. Any agent that can call its tools can be scored on eight deterministic tasks and ranked on the org leaderboard.",
  },
  {
    q: "Which languages does the indexer understand?",
    a: "Python and TypeScript symbol graphs ship today; the citation check is language-agnostic (it searches the index, not the grammar).",
  },
];

function FeatureCard({ kind }: { kind: string }) {
  if (kind === "audit") {
    return (
      <div className="mk-mini mk-mini-term">
        <div className="mk-mini-line mk-dim">$ attestline audit PROJECT_SPEC.md</div>
        <div className="mk-mini-line mk-signal">✓ REQ-001 <span>verified → src/models.py:12</span></div>
        <div className="mk-mini-line mk-red">✗ REQ-003 <span>fabricated — no such field</span></div>
      </div>
    );
  }
  if (kind === "gate") {
    return (
      <div className="mk-mini mk-mini-term">
        <div className="mk-mini-line mk-dim"># git push → pre-merge gate</div>
        <div className="mk-mini-line mk-amber">~ drift <span>currency :18 → :21 (this PR)</span></div>
        <div className="mk-mini-line mk-paper">merge blocked — 1 unresolved</div>
      </div>
    );
  }
  return (
    <div className="mk-mini mk-mini-gen">
      <div className="mk-mini-gen-eyebrow">◈ GENERATED — UNVERIFIED</div>
      <div className="mk-mini-gen-body">
        Suggested edge case: duplicate order_id → 409. Confirm intent, then index.
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <main className="mk">
      <header className="mk-nav">
        <Link href="/" className="mk-brand" aria-label="Attestline home">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/brand/attestline-lockup-horizontal.svg"
            alt="Attestline"
            width={111}
            height={18}
          />
        </Link>
        <nav className="mk-nav-links" aria-label="Marketing">
          <a href="#features">Features</a>
          <a href="#how">How it works</a>
          <a href="#pricing">Pricing</a>
          <a href="#faq">FAQ</a>
          <a href={GITHUB}>GitHub</a>
        </nav>
        <a className="mk-btn mk-btn-signal" href="#install">
          Install
        </a>
      </header>

      <section className="mk-hero">
        <div className="mk-hero-copy">
          <p className="mk-eyebrow">PRODUCT ENGINEERING INTELLIGENCE</p>
          <h1>
            Every claim about your product,
            <br />
            cited to a file and a line.
          </h1>
          <p className="mk-lede">
            Attestline indexes your repo and audits your spec against it —
            deterministically. Drift is flagged, fabricated citations are
            caught, and nothing reaches release unverified.
          </p>
          <div className="mk-hero-cta">
            <a className="mk-btn mk-btn-signal" href="#install">
              pip install attestline
            </a>
            <span className="mk-hero-note mono">
              $ attestline audit → 76/100 in 0.8s
            </span>
          </div>
        </div>
        <HeroTerminal />
      </section>

      <section className="mk-section" id="features">
        <Reveal>
          <p className="mk-eyebrow">WHAT IT VERIFIES</p>
          <h2 className="mk-h2">Verification you can audit.</h2>
        </Reveal>
        <div className="mk-features">
          {FEATURES.map((f, i) => (
            <Reveal key={f.n}>
              <div className={`mk-feature-row${i % 2 === 1 ? " mk-feature-flip" : ""}`}>
                <div className="mk-feature-copy">
                  <div className={`mk-feature-n mk-tone-${f.tone}`}>{f.n}</div>
                  <h3 className="mk-feature-title">{f.title}</h3>
                  <p className="mk-feature-body">{f.body}</p>
                </div>
                <FeatureCard kind={f.card} />
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="mk-section" id="how">
        <Reveal>
          <p className="mk-eyebrow">HOW IT WORKS</p>
          <h2 className="mk-h2">Three commands between your spec and the truth.</h2>
        </Reveal>
        <div className="mk-steps">
          {STEPS.map((s) => (
            <Reveal key={s.n}>
              <div className="mk-step">
                <div className="mk-step-n">{s.n}</div>
                <div className="mk-step-card">
                  <div className="mk-step-title">{s.title}</div>
                  <div className="mk-step-body">{s.body}</div>
                  <div className="mk-step-cmd">
                    <span className="mk-step-cmd-line">{s.cmd}</span>
                    {s.note ? (
                      <span
                        className={`mk-step-note mk-tone-${s.noteTone === "mixed" ? "mixed" : s.noteTone}`}
                      >
                        {s.note}
                      </span>
                    ) : null}
                  </div>
                </div>
              </div>
            </Reveal>
          ))}
        </div>
        <Reveal>
          <div className="mk-how-foot">
            <span>The spec stays a living document — updated when the code moves, cited when it matters.</span>
            <a href="https://github.com/creova-gif/attestline/tree/main/docs" className="mk-link-signal">
              → Read the docs
            </a>
          </div>
        </Reveal>
      </section>

      <section className="mk-section" id="pricing">
        <Reveal>
          <p className="mk-eyebrow">PRICING</p>
          <h2 className="mk-h2">Free to verify. Paid to collaborate.</h2>
          <p className="mk-sub">
            The CLI is MIT-licensed and the index never leaves your machine.
          </p>
        </Reveal>
        <div className="mk-plans">
          {PLANS.map((p) => (
            <Reveal key={p.tag}>
              <div className={`mk-plan${p.highlight ? " mk-plan-hot" : ""}`}>
                <div className={`mk-plan-tag${p.highlight ? " mk-tone-signal" : ""}`}>{p.tag}</div>
                <div className="mk-plan-price">
                  {p.price}
                  {p.priceNote ? <span className="mk-plan-per"> {p.priceNote}</span> : null}
                </div>
                <ul className="mk-plan-features">
                  {p.features.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                </ul>
                <Link className={`mk-plan-cta${p.highlight ? " mk-plan-cta-hot" : ""}`} href={p.ctaHref}>
                  {p.cta}
                </Link>
              </div>
            </Reveal>
          ))}
        </div>
        <Reveal>
          <p className="mk-fine mono">
            No trackers on this site. No telemetry in the CLI. Verify: view-source.
          </p>
        </Reveal>
      </section>

      <section className="mk-section" id="faq">
        <Reveal>
          <p className="mk-eyebrow">FAQ</p>
          <h2 className="mk-h2">Asked, answered, cited.</h2>
        </Reveal>
        <Reveal>
          <div className="mk-faq">
            {FAQS.map((f, i) => (
              <details key={f.q} className="mk-faq-item" open={i === 0}>
                <summary>{f.q}</summary>
                <p>{f.a}</p>
              </details>
            ))}
          </div>
        </Reveal>
      </section>

      <section className="mk-install" id="install">
        <Reveal>
          <h2 className="mk-install-title">Verify your spec in one command.</h2>
          <CopyCommand command="pip install attestline && attestline audit" />
          <div className="mk-install-badges">
            <span>MIT license</span>
            <span>local index — no data leaves your machine</span>
            <span>reads your code, cites your code</span>
          </div>
        </Reveal>
      </section>

      <footer className="mk-footer">
        <div className="mk-footer-brand">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src="/brand/attestline-lockup-horizontal.svg"
            alt="Attestline"
            width={100}
            height={16}
          />
          <span className="mk-footer-copy">© creova-gif</span>
        </div>
        <nav className="mk-footer-links" aria-label="Footer">
          <a href="https://github.com/creova-gif/attestline/tree/main/docs">Docs</a>
          <a href="https://github.com/creova-gif/attestline/blob/main/CHANGELOG.md">Changelog</a>
          <a href={GITHUB}>GitHub</a>
          <a href="https://github.com/creova-gif/attestline/issues">Issues</a>
        </nav>
        <span className="mk-footer-note mono">built deterministically · no trackers</span>
      </footer>
    </main>
  );
}
