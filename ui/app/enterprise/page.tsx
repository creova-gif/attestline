import Link from "next/link";
import MkFooter from "@/components/MkFooter";
import MkNav, { GITHUB } from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Enterprise",
  description:
    "Attestline for teams — multi-repo federation, org workspaces with SSO, audit logs, self-hosted API, and procurement-ready deployment.",
};

const CARDS = [
  {
    n: "01",
    hot: true,
    title: "Multi-repo federation",
    body: "One contract graph across every service repo — attestline federate merges RepoMaps so drift in a shared schema surfaces at every consumer, not just the repo that changed.",
    foot: "federate: N repos → 1 graph",
  },
  {
    n: "02",
    title: "Org alignment summaries",
    body: "Portfolio-level alignment across your workspace roots — the same deterministic score per repo, aggregated per org with usage metering against plan quotas.",
    foot: "alignment ≥90 · 0 blocking",
  },
  {
    n: "03",
    title: "SSO + audit log",
    body: "GitHub OAuth SSO for workspace sign-in today; SAML/SCIM is on the enterprise roadmap. Every key issuance, org change, and override lands in an append-only, exportable audit log — attestline audit or GET /v1/audit-log.",
    foot: "immutable events · exportable",
  },
  {
    n: "04",
    title: "Workspace isolation",
    body: "Orgs, workspace roots, per-org API keys, quotas, and GitHub-org allowlists — nothing is shared across orgs unless you wire it. Keys are SHA-256 hashed; revocation is one command.",
    foot: "isolated by default",
  },
];

export default function EnterprisePage() {
  return (
    <main className="mk">
      <MkNav />

      <section className="mk-section mk-enterprise">
        <p className="mk-eyebrow">ENTERPRISE</p>
        <h1 className="mk-enterprise-title">Attestline for organizations.</h1>
        <p className="mk-sub">
          The same deterministic audit, federated across every repo you own.
          Multi-repo contract graphs, org-level alignment summaries, SSO, an
          immutable audit log, and workspace isolation — no new trust required.
        </p>
        <p className="mk-fine mono">
          spec-sheet: self-hosted index · source-available CLI · audit-log export · org quotas
        </p>

        <div className="mk-ent-cards">
          {CARDS.map((c) => (
            <div key={c.n} className={`mk-ent-card${c.hot ? " mk-ent-hot" : ""}`}>
              <div className="mk-ent-n">{c.n}</div>
              <h3 className="mk-ent-title">{c.title}</h3>
              <p className="mk-ent-body">{c.body}</p>
              <div className="mk-ent-foot mono">{c.foot}</div>
            </div>
          ))}
        </div>

        <div className="mk-ent-deploys">
          <span className="mk-eyebrow">DEPLOYMENTS</span>
          <p className="mk-sub">
            Cloud-hosted API, self-hosted <code>attestline serve</code> + Postgres
            backend, or fully local CLI — the index never requires our servers.
          </p>
        </div>

        <div className="mk-ent-cta">
          <a href={`${GITHUB}/issues`} className="mk-btn mk-btn-signal">
            Talk to us
          </a>
          <Link href="/docs" className="mk-btn">
            Start with the CLI
          </Link>
        </div>
      </section>

      <MkFooter />
    </main>
  );
}
