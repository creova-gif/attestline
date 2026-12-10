import Link from "next/link";
import MkFooter from "@/components/MkFooter";
import MkNav from "@/components/MkNav";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Security",
  description:
    "Attestline security posture — local-first indexing, hashed API keys, least-privilege GitHub App scopes, HMAC webhooks, and honest gaps.",
};

const GITHUB = "https://github.com/creova-gif/attestline";

const CARDS = [
  {
    n: "01",
    title: "Data handling",
    body: "The index is built and stored locally — project state lives under .attestline/ or a store path you configure. The hosted API receives only what you explicitly send it: org metadata, artifacts, and audit events. No telemetry, no trackers, no phone-home.",
    foot: "egress: your API endpoint only",
  },
  {
    n: "02",
    title: "Access & credentials",
    body: "Org API keys are stored as SHA-256 hashes — the plaintext is shown once at issuance and never persisted. The GitHub App requests least-privilege scopes (contents:read, pull_requests/issues/checks:write, merge_queues:read — no Actions, no Secrets, no org admin). Webhook payloads are verified with HMAC-SHA256 signatures before anything is trusted.",
    foot: "verify: src/attestline/tenancy.py · github_app.py",
  },
  {
    n: "03",
    title: "Honesty",
    body: "We don't claim certifications we don't have. There is no SOC 2 report yet — the threat model and security policy are public, and every audit finding the product emits is reproducible from the repo itself.",
    foot: "disclose: GitHub Security Advisories",
  },
];

export default function SecurityPage() {
  return (
    <main className="mk">
      <MkNav />

      <section className="mk-section mk-security">
        <p className="mk-eyebrow">SECURITY</p>
        <h1 className="mk-security-title">
          Verification shouldn&apos;t require trust.
        </h1>
        <p className="mk-sub">
          Attestline audits claims about your product. The same standard applies to
          Attestline itself — so here is exactly what the system does and doesn&apos;t
          do, with pointers to the code that proves it.
        </p>

        <div className="mk-sec-cards">
          {CARDS.map((c) => (
            <div key={c.n} className="mk-sec-card">
              <div className="mk-sec-n">{c.n}</div>
              <h3 className="mk-sec-title">{c.title}</h3>
              <p className="mk-sec-body">{c.body}</p>
              <div className="mk-sec-foot mono">{c.foot}</div>
            </div>
          ))}
        </div>

        <div className="mk-sec-links">
          <a href={`${GITHUB}/blob/main/SECURITY.md`} className="mk-link-signal">
            → Security policy &amp; threat model
          </a>
          <a href={`${GITHUB}/security/advisories`} className="mk-link-signal">
            → Report a vulnerability
          </a>
          <Link href="/docs" className="mk-link-signal">
            → Self-hosting guide
          </Link>
        </div>
      </section>

      <MkFooter />
    </main>
  );
}
