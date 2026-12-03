"use client";

import { useMemo, useState } from "react";
import type {
  DriftFinding,
  DriftReport,
  RepoMap,
  SeverityLevel,
} from "@/lib/types";
import type { View } from "@/components/Workspace";

interface Criterion {
  text: string;
  citation: string | null;
}

interface Requirement {
  id: string;
  section: string;
  text: string;
  line: number;
  citations: string[];
  criteria: Criterion[];
}

const PATH_CITE = /[\w./-]+\.[a-z]+(?::\d+)?/i;
const ROUTE_CITE = /\b(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(\/[\w./:{}-]*)/gi;
const BACKTICK = /`([^`]+)`/g;

function extractCitations(text: string): string[] {
  const out: string[] = [];
  for (const m of text.matchAll(ROUTE_CITE)) {
    out.push(`${m[1].toUpperCase()} ${m[2]}`);
  }
  for (const m of text.matchAll(BACKTICK)) {
    if (PATH_CITE.test(m[1])) out.push(m[1]);
  }
  for (const m of text.matchAll(/[\w./-]+\.[a-z]+:\d+/gi)) {
    out.push(m[0]);
  }
  return [...new Set(out)];
}

/** Same bullet-under-heading extraction as RequirementsView, plus indented
 *  sub-bullets captured as acceptance criteria. */
function parseRequirements(markdown: string): Requirement[] {
  const reqs: Requirement[] = [];
  let section = "General";
  let seq = 0;
  let current: Requirement | null = null;
  let pendingCriteria = false;
  for (const [idx, raw] of markdown.split("\n").entries()) {
    const line = raw.trimEnd();
    const trimmed = line.trim();
    const heading = /^#{2,6}\s+(.+)/.exec(trimmed);
    if (heading) {
      section = heading[1].trim();
      current = null;
      pendingCriteria = false;
      continue;
    }
    const sub = /^\s+[-*]\s+(.+)/.exec(line);
    if (sub && current && pendingCriteria) {
      const text = sub[1].trim();
      const cites = extractCitations(text);
      current.criteria.push({
        text,
        citation: cites.find((c) => PATH_CITE.test(c)) ?? cites[0] ?? null,
      });
      continue;
    }
    const bullet = /^[-*]\s+(.+)/.exec(trimmed);
    if (!bullet) {
      pendingCriteria = false;
      continue;
    }
    seq += 1;
    const text = bullet[1].trim();
    current = {
      id: `REQ-${String(seq).padStart(3, "0")}`,
      section,
      text,
      line: idx + 1,
      citations: extractCitations(text),
      criteria: [],
    };
    reqs.push(current);
    pendingCriteria = true;
  }
  return reqs;
}

function findingHitsReq(specReference: string, req: Requirement): boolean {
  const ref = specReference.toLowerCase();
  const hay = `${req.section} ${req.text}`.toLowerCase();
  const refPath = ref.split(":")[0];
  if (
    req.citations.some(
      (c) =>
        ref.includes(c.toLowerCase()) ||
        (refPath.includes("/") && c.toLowerCase().includes(refPath)),
    )
  ) {
    return true;
  }
  const head = ref.split(/[.:\s]+/)[0];
  return head.length >= 3 && hay.includes(head);
}

type Chip = "v" | "d" | "b" | "u";

const SEVERITY_ORDER: SeverityLevel[] = ["critical", "high", "medium", "low"];

function worstSeverity(findings: DriftFinding[]): SeverityLevel {
  return findings.reduce<SeverityLevel>(
    (acc, f) =>
      SEVERITY_ORDER.indexOf(f.severity) < SEVERITY_ORDER.indexOf(acc)
        ? f.severity
        : acc,
    "low",
  );
}

function reqChip(req: Requirement, report: DriftReport | null): Chip {
  if (!report) return "u";
  const hits = report.findings.filter((f) => findingHitsReq(f.spec_reference, req));
  if (hits.length > 0) {
    const sev = worstSeverity(hits);
    return sev === "critical" || sev === "high" ? "b" : "d";
  }
  return req.citations.some((c) => /:\d+$/.test(c) || c.includes("/"))
    ? "v"
    : "u";
}

type CiteState = "verified" | "no-route" | "unverified" | "uncited";

function citeState(cite: string | null, repoMap: RepoMap | null): CiteState {
  if (!cite) return "uncited";
  if (!repoMap) return "unverified";
  const route = /^(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(\/\S+)$/.exec(cite);
  if (route) {
    const method = route[1];
    const path = route[2].replace(/\/+$/, "") || "/";
    const hit = repoMap.routes.some(
      (r) =>
        r.method.toUpperCase() === method &&
        r.path.replace(/\/+$/, "") === path,
    );
    return hit ? "verified" : "no-route";
  }
  const file = cite.split(":")[0];
  const base = file.split("/").pop() ?? file;
  const hit = repoMap.indexed_files.some(
    (f) => f === file || f.endsWith(`/${file}`) || f.endsWith(base),
  );
  return hit ? "verified" : "unverified";
}

function chipLabel(chip: Chip): string {
  switch (chip) {
    case "v":
      return "✓ VERIFIED";
    case "d":
      return "Δ DRIFT";
    case "b":
      return "× BLOCKING";
    case "u":
      return "○ UNVERIFIED";
    default: {
      const _exhaustive: never = chip;
      return _exhaustive;
    }
  }
}

const CHIP_CLASS: Record<Chip, string> = {
  v: "reqd-chip ok",
  d: "reqd-chip warn",
  b: "reqd-chip bad",
  u: "reqd-chip dim",
};

/** Renders the requirement text with citations pulled out as inline chips and
 *  modal verbs highlighted, matching the Paper spec-excerpt treatment. */
function SpecExcerpt({ req }: { req: Requirement }) {
  const parts = useMemo(() => {
    const tokens: { text: string; kind: "cite" | "modal" | "plain" }[] = [];
    const pattern = new RegExp(
      `${ROUTE_CITE.source}|\`([^\`]+)\`|[\\w./-]+\\.[a-z]+:\\d+|\\b(MUST|SHALL|SHOULD|MAY|REQUIRED|MUST NOT)\\b`,
      "gi",
    );
    let last = 0;
    for (const m of req.text.matchAll(pattern)) {
      const start = m.index ?? 0;
      if (start > last) {
        tokens.push({ text: req.text.slice(last, start), kind: "plain" });
      }
      const raw = m[0];
      const isModal = /^(MUST|SHALL|SHOULD|MAY|REQUIRED|MUST NOT)$/i.test(raw);
      const isBacktick = raw.startsWith("`");
      const citeText = isBacktick ? raw.slice(1, -1) : raw;
      tokens.push({
        text: isBacktick ? citeText : raw,
        kind: isModal ? "modal" : "cite",
      });
      last = start + raw.length;
    }
    if (last < req.text.length) {
      tokens.push({ text: req.text.slice(last), kind: "plain" });
    }
    return tokens;
  }, [req.text]);

  return (
    <>
      {parts.map((p, i) =>
        p.kind === "cite" ? (
          <span key={i} className="reqd-inline-cite">
            {p.text}
          </span>
        ) : p.kind === "modal" ? (
          <strong key={i} className="reqd-modal">
            {p.text}
          </strong>
        ) : (
          <span key={i}>{p.text}</span>
        ),
      )}
    </>
  );
}

export default function RequirementDetailView({
  active,
  prdMarkdown,
  prdPath,
  report,
  repoMap,
  busy,
  onRunAudit,
  onNavigate,
}: {
  active: boolean;
  prdMarkdown: string;
  prdPath: string;
  report: DriftReport | null;
  repoMap: RepoMap | null;
  busy: "audit" | "checklist" | null;
  onRunAudit: () => void;
  onNavigate: (view: View) => void;
}) {
  const reqs = useMemo(() => parseRequirements(prdMarkdown), [prdMarkdown]);
  const [reqId, setReqId] = useState<string | null>(null);
  const req = reqs.find((r) => r.id === reqId) ?? reqs[0] ?? null;

  const findings = useMemo(
    () =>
      req && report
        ? report.findings.filter((f) => findingHitsReq(f.spec_reference, req))
        : [],
    [req, report],
  );
  const chip = req ? reqChip(req, report) : "u";

  const linkedContracts = useMemo(() => {
    if (!req || !repoMap) return [];
    const hay = `${req.section} ${req.text} ${req.citations.join(" ")}`.toLowerCase();
    const out: {
      kind: "model" | "route" | "telemetry" | "adr";
      name: string;
      detail: string;
      icon: string;
    }[] = [];
    for (const m of repoMap.models) {
      if (hay.includes(m.name.toLowerCase()) || req.citations.some((c) => c.includes(m.file_path))) {
        out.push({ kind: "model", name: m.name, detail: `model · ${m.file_path}:${m.line}`, icon: "{ }" });
      }
    }
    for (const r of repoMap.routes) {
      const full = `${r.method} ${r.path}`.toLowerCase();
      if (hay.includes(full) || req.citations.some((c) => c.toLowerCase().includes(r.path))) {
        out.push({ kind: "route", name: `${r.method} ${r.path}`, detail: `route · ${r.file_path}:${r.line}`, icon: "→" });
      }
    }
    for (const t of repoMap.telemetry) {
      if (hay.includes(t.event_name.toLowerCase())) {
        out.push({ kind: "telemetry", name: t.event_name, detail: `${t.source_kind} · ${t.file_path}:${t.line}`, icon: "◉" });
      }
    }
    for (const a of repoMap.adrs) {
      if (hay.includes(a.adr_id.toLowerCase()) || hay.includes(a.title.toLowerCase())) {
        out.push({ kind: "adr", name: a.adr_id, detail: `adr · ${a.file_path}:${a.line}`, icon: "§" });
      }
    }
    return out.slice(0, 12);
  }, [req, repoMap]);

  if (!active) return null;

  return (
    <section className="reqd" aria-labelledby="reqd-heading">
      <div className="reqd-head">
        <button
          type="button"
          className="reqd-back"
          onClick={() => onNavigate("requirements")}
        >
          ← Requirements
        </button>
        <span className="reqd-crumb">/</span>
        <span className="reqd-crumb-id mono">{req?.id ?? "—"}</span>
        <span className={CHIP_CLASS[chip]}>{chipLabel(chip)}</span>
        <span className="reqd-index-chip">
          <span className="reqd-dot" />
          {repoMap ? `INDEXED · ${repoMap.indexed_files.length} FILES` : "NOT INDEXED"}
        </span>
        <span className="reqd-flex" />
        <span className="reqd-rev mono">
          {report ? `audited · score ${report.alignment_score.overall_score}` : "no audit yet"}
        </span>
        <button
          type="button"
          className="reqd-btn ghost"
          onClick={() => onNavigate("history")}
        >
          History
        </button>
        <button
          type="button"
          className="reqd-btn primary"
          disabled={busy === "audit"}
          onClick={onRunAudit}
        >
          {busy === "audit" ? "Auditing…" : "Run audit"}
        </button>
      </div>

      <div className="reqd-body">
        <div className="reqd-main">
          {reqs.length === 0 || !req ? (
            <div className="reqd-card">
              <p className="reqd-empty">
                No bullet requirements found in the spec. Add `- ` items under
                headings in the Living PRD, or import a spec.
              </p>
            </div>
          ) : (
            <>
              <div className="reqd-picker" role="tablist" aria-label="Requirements">
                {reqs.map((r) => (
                  <button
                    key={r.id}
                    type="button"
                    role="tab"
                    aria-selected={r.id === req?.id}
                    className={`reqd-req-chip mono${r.id === req?.id ? " on" : ""}`}
                    onClick={() => setReqId(r.id)}
                  >
                    {r.id}
                  </button>
                ))}
              </div>

              <div className="reqd-title-row">
                <span className="reqd-reqid mono">{req.id}</span>
                <h1 className="reqd-title">{req.text}</h1>
                <span className={CHIP_CLASS[chip]}>{chipLabel(chip)}</span>
              </div>
              <div className="reqd-meta">
                Requirement · {req.section} · line {req.line} of {prdPath}
                {report
                  ? ` · ${report.total_citations_checked} citations checked · ${report.fabricated_citations_count} fabricated`
                  : " · run an audit to verify"}
              </div>

              <div className="reqd-card">
                <div className="reqd-card-head">
                  <span className="reqd-label">SPEC EXCERPT</span>
                  <span className="reqd-card-meta mono">
                    {prdPath} · {req.section} · line {req.line}
                  </span>
                </div>
                <div className="reqd-excerpt">
                  <SpecExcerpt req={req} />
                </div>
                {req.citations.length > 0 ? (
                  <div className="reqd-cites">
                    {req.citations.map((c, i) => {
                      const state = citeState(c, repoMap);
                      return (
                        <div key={i} className="reqd-cite-row">
                          <span className={`reqd-cite-n ${state === "verified" ? "ok" : state === "no-route" ? "bad" : ""}`}>
                            [{i + 1}]
                          </span>
                          <span className="reqd-cite mono">{c}</span>
                          <span
                            className={`reqd-cite-state mono ${
                              state === "verified"
                                ? "ok"
                                : state === "no-route"
                                  ? "bad"
                                  : "warn"
                            }`}
                          >
                            {state === "verified"
                              ? "✓ resolves in index"
                              : state === "no-route"
                                ? "Δ no matching route"
                                : state === "unverified"
                                  ? "○ not found in index"
                                  : "—"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="reqd-note">No citations in this requirement — it cannot be verified against code.</p>
                )}
              </div>

              <div className="reqd-card">
                <div className="reqd-card-head">
                  <span className="reqd-label">ACCEPTANCE CRITERIA</span>
                  <span className="reqd-card-meta">
                    {req.criteria.length > 0
                      ? `${req.criteria.filter((c) => citeState(c.citation, repoMap) === "verified").length} OF ${req.criteria.length} RESOLVED`
                      : "PARSED FROM SUB-BULLETS"}
                  </span>
                </div>
                {req.criteria.length === 0 ? (
                  <p className="reqd-note">
                    No indented sub-bullets under this requirement. Add `  - `
                    items beneath it in the spec to track verifiable criteria.
                  </p>
                ) : (
                  <div className="reqd-ac">
                    {req.criteria.map((c, i) => {
                      const state = citeState(c.citation, repoMap);
                      const ok = state === "verified";
                      return (
                        <div key={i} className="reqd-ac-row">
                          <span className={`reqd-ac-box ${ok ? "ok" : ""}`}>
                            {ok ? "✓" : "○"}
                          </span>
                          <span className="reqd-ac-text">{c.text}</span>
                          {c.citation ? (
                            <span className={`reqd-ac-cite mono ${ok ? "" : "warn"}`}>
                              {c.citation}
                            </span>
                          ) : null}
                          <span className={`reqd-ac-state mono ${ok ? "ok" : "warn"}`}>
                            {ok ? "✓" : state === "no-route" ? "no route" : "unverified"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="reqd-card">
                <div className="reqd-card-head">
                  <span className="reqd-label">LINKED CONTRACTS</span>
                  <span className="reqd-card-meta mono">
                    {linkedContracts.length} linked
                  </span>
                </div>
                {linkedContracts.length === 0 ? (
                  <p className="reqd-note">
                    No indexed contract names or files are referenced by this
                    requirement.{" "}
                    <button
                      type="button"
                      className="reqd-link"
                      onClick={() => onNavigate("contracts")}
                    >
                      Browse contracts →
                    </button>
                  </p>
                ) : (
                  <div className="reqd-contracts">
                    {linkedContracts.map((c, i) => (
                      <div key={i} className="reqd-contract-row">
                        <span className="reqd-contract-icon mono">{c.icon}</span>
                        <span className="reqd-contract-main">
                          <span className="reqd-contract-name mono">{c.name}</span>
                          <span className="reqd-contract-detail">{c.detail}</span>
                        </span>
                        <span className="reqd-verified">✓ VERIFIED</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        <div className="reqd-side">
          <div className="reqd-card">
            <div className="reqd-label reqd-card-pad">EVIDENCE CHAIN</div>
            <div className="reqd-chain">
              <div className="reqd-chain-row">
                <span className={`reqd-chain-glyph ${req?.citations.length ? "ok" : ""}`}>
                  {req?.citations.length ? "✓" : "—"}
                </span>
                <span className="reqd-chain-main">
                  <span className="reqd-chain-kind">CITATION</span>
                  <span className="reqd-chain-val mono">
                    {req?.citations[0] ?? "none cited"}
                  </span>
                  <span className={`reqd-chain-state mono ${citeState(req?.citations[0] ?? null, repoMap) === "verified" ? "ok" : ""}`}>
                    {citeState(req?.citations[0] ?? null, repoMap) === "verified"
                      ? "verified in index"
                      : req?.citations.length
                        ? "unverified"
                        : "no citation"}
                  </span>
                </span>
              </div>
              <div className="reqd-chain-row">
                <span className={`reqd-chain-glyph ${linkedContracts.some((c) => c.kind === "telemetry") ? "ok" : ""}`}>
                  {linkedContracts.some((c) => c.kind === "telemetry") ? "✓" : "—"}
                </span>
                <span className="reqd-chain-main">
                  <span className="reqd-chain-kind">TELEMETRY</span>
                  <span className="reqd-chain-val mono">
                    {linkedContracts.find((c) => c.kind === "telemetry")?.name ??
                      "none referenced"}
                  </span>
                  <span className="reqd-chain-state mono">
                    {linkedContracts.some((c) => c.kind === "telemetry")
                      ? "indexed"
                      : "no telemetry contract linked"}
                  </span>
                </span>
              </div>
              <div className="reqd-chain-row">
                <span className={`reqd-chain-glyph ${findings.length ? "warn" : "ok"}`}>
                  {findings.length ? "Δ" : "✓"}
                </span>
                <span className="reqd-chain-main">
                  <span className="reqd-chain-kind">FINDINGS</span>
                  <span className="reqd-chain-val mono">
                    {findings.length === 0
                      ? "none — no drift findings reference this requirement"
                      : `${findings.length} open`}
                  </span>
                </span>
              </div>
            </div>
          </div>

          <div className="reqd-card">
            <div className="reqd-card-head">
              <span className="reqd-label">OPEN FINDINGS</span>
              <span className="reqd-card-meta mono warn">
                {findings.length}
              </span>
            </div>
            {findings.length === 0 ? (
              <p className="reqd-note reqd-card-pad">
                {report
                  ? "No findings reference this requirement in the last audit."
                  : "Run an audit to compute findings."}
              </p>
            ) : (
              <div className="reqd-findings">
                {findings.slice(0, 6).map((f, i) => (
                  <div
                    key={i}
                    className={`reqd-finding ${f.severity === "critical" || f.severity === "high" ? "bad" : "warn"}`}
                  >
                    <span className="reqd-finding-sev mono">
                      {f.severity === "critical" || f.severity === "high"
                        ? "× BLOCKING"
                        : "Δ DRIFT"}
                    </span>
                    <span className="reqd-finding-msg">{f.message}</span>
                    {f.code_citation ? (
                      <span className="reqd-finding-cite mono">{f.code_citation}</span>
                    ) : null}
                    <span className="reqd-finding-ref">{f.spec_reference}</span>
                  </div>
                ))}
                {findings.length > 6 ? (
                  <button
                    type="button"
                    className="reqd-link reqd-card-pad"
                    onClick={() => onNavigate("evidence")}
                  >
                    + {findings.length - 6} more in evidence inspector →
                  </button>
                ) : null}
              </div>
            )}
          </div>

          <div className="reqd-card">
            <div className="reqd-card-head">
              <span className="reqd-label">HISTORY</span>
            </div>
            <p className="reqd-note reqd-card-pad">
              Spec revisions are not tracked — the index stores citations and
              audit results, not spec versions. The current buffer is compared
              against the last audited revision (dirty state shown in the
              header).{" "}
              <button
                type="button"
                className="reqd-link"
                onClick={() => onNavigate("history")}
              >
                Audit history →
              </button>
            </p>
          </div>

          <div className="reqd-card">
            <div className="reqd-label reqd-card-pad">ACTIONS</div>
            <div className="reqd-actions">
              <button
                type="button"
                className="reqd-btn ghost"
                onClick={() => onNavigate("prd-editor")}
              >
                Edit requirement →
              </button>
              <button
                type="button"
                className="reqd-btn ghost"
                onClick={() => onNavigate("evidence")}
              >
                Open evidence inspector →
              </button>
            </div>
            <p className="reqd-note reqd-card-pad">
              There is no AI-analysis endpoint — verification is deterministic
              citation resolution only.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
