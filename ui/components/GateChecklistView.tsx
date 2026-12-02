"use client";

import { useCallback, useState } from "react";
import {
  generateChecklist,
  getScopeCoverage,
  runFlagAudit,
  verifyTelemetry,
} from "@/lib/api";
import type {
  DriftReport,
  EdgeCaseChecklist,
  FlagAuditReport,
  ScopeCoverageDetail,
  TelemetryVerificationReport,
} from "@/lib/types";

type GateStatus = "pass" | "fail" | "warn" | "pending" | "skipped";

const STATUS_META: Record<GateStatus, { icon: string; label: string; cls: string }> = {
  pass: { icon: "✓", label: "pass", cls: "v" },
  fail: { icon: "×", label: "fail", cls: "b" },
  warn: { icon: "Δ", label: "warn", cls: "d" },
  pending: { icon: "◌", label: "pending", cls: "u" },
  skipped: { icon: "◌", label: "no data", cls: "u" },
};

interface GateResult {
  id: string;
  name: string;
  detail: string;
  metric: string;
  status: GateStatus;
  evidence: string[];
}

interface RunState {
  flags: FlagAuditReport | null;
  telemetry: TelemetryVerificationReport | null;
  checklist: EdgeCaseChecklist | null;
  coverage: ScopeCoverageDetail | null;
  flagsError: string | null;
  telemetryError: string | null;
  checklistError: string | null;
  coverageError: string | null;
}

const EMPTY_RUN: RunState = {
  flags: null,
  telemetry: null,
  checklist: null,
  coverage: null,
  flagsError: null,
  telemetryError: null,
  checklistError: null,
  coverageError: null,
};

function pct(part: number, whole: number): number {
  return whole === 0 ? 0 : Math.round((part / whole) * 100);
}

function buildGates(
  report: DriftReport | null,
  run: RunState,
): GateResult[] {
  const gates: GateResult[] = [];

  // 1 — Specification alignment (from the drift audit already run)
  if (!report) {
    gates.push({
      id: "alignment",
      name: "Specification alignment",
      detail: "run a drift audit to evaluate spec↔code alignment",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    const verifiedPct = pct(report.matched_contracts, report.total_spec_contracts);
    const score = Math.round(report.alignment_score.overall_score);
    gates.push({
      id: "alignment",
      name: "Specification alignment",
      detail: `${report.matched_contracts}/${report.total_spec_contracts} spec contracts matched · threshold ≥80%`,
      metric: `${score}/100`,
      status: verifiedPct >= 80 ? "pass" : "fail",
      evidence: [
        `spec: ${report.prd_path}`,
        `index: ${report.total_citations_checked} citations checked`,
        `${report.fabricated_citations_count} fabricated citations found`,
      ],
    });
  }

  // 2 — Citation integrity (fabricated citations must be zero)
  if (!report) {
    gates.push({
      id: "citations",
      name: "Citation integrity",
      detail: "requires a drift audit report",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    const fabricated = report.fabricated_citations_count;
    gates.push({
      id: "citations",
      name: "Citation integrity",
      detail: `${report.total_citations_checked} citations checked · fabricated must be 0`,
      metric: fabricated === 0 ? "clean" : `${fabricated} fabricated`,
      status: fabricated === 0 ? "pass" : "fail",
      evidence: report.findings
        .filter((f) => f.code_citation)
        .slice(0, 3)
        .map((f) => `${f.spec_reference} → ${f.code_citation}`),
    });
  }

  // 3 — Blocking findings
  if (!report) {
    gates.push({
      id: "blocking",
      name: "Blocking findings",
      detail: "requires a drift audit report",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    const blocking = report.findings.filter((f) => f.severity === "critical");
    gates.push({
      id: "blocking",
      name: "Blocking findings",
      detail: "critical-severity findings must be 0 to ship",
      metric: `${blocking.length} open`,
      status: blocking.length === 0 ? "pass" : "fail",
      evidence: blocking
        .slice(0, 3)
        .map((f) => `${f.spec_reference} — ${f.message}`),
    });
  }

  // 4 — Feature flags
  if (run.flagsError) {
    gates.push({
      id: "flags",
      name: "Feature flags",
      detail: `flag audit failed: ${run.flagsError}`,
      metric: "error",
      status: "skipped",
      evidence: [],
    });
  } else if (!run.flags) {
    gates.push({
      id: "flags",
      name: "Feature flags",
      detail: "spec-declared flags vs repo call sites",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    const drift =
      run.flags.missing_prd_flags.length + run.flags.undocumented_repo_flags.length;
    gates.push({
      id: "flags",
      name: "Feature flags",
      detail: `${run.flags.total_repo_flags} call sites · ${run.flags.referenced_flags.length} referenced in spec`,
      metric: drift === 0 ? "aligned" : `${drift} drift`,
      status: drift === 0 ? "pass" : "fail",
      evidence: [
        ...run.flags.missing_prd_flags.map((f) => `spec'd, absent in code: ${f}`),
        ...run.flags.undocumented_repo_flags
          .slice(0, 2)
          .map((f) => `in code, not in spec: ${f}`),
        run.flags.rollback_ready
          ? "rollback section documented"
          : "no rollback section",
      ],
    });
  }

  // 5 — Telemetry coverage
  if (run.telemetryError) {
    gates.push({
      id: "telemetry",
      name: "Telemetry coverage",
      detail: `telemetry verification failed: ${run.telemetryError}`,
      metric: "error",
      status: "skipped",
      evidence: [],
    });
  } else if (!run.telemetry) {
    gates.push({
      id: "telemetry",
      name: "Telemetry coverage",
      detail: "observed event samples vs code contracts",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else if (run.telemetry.total_observed_events === 0) {
    gates.push({
      id: "telemetry",
      name: "Telemetry coverage",
      detail: `${run.telemetry.total_code_events} emit sites indexed · no observed samples supplied`,
      metric: "no samples",
      status: "skipped",
      evidence: [
        "supply observed events in the Telemetry verification view to evaluate this gate",
      ],
    });
  } else {
    const matchedPct = pct(
      run.telemetry.matched_events,
      run.telemetry.total_observed_events,
    );
    gates.push({
      id: "telemetry",
      name: "Telemetry coverage",
      detail: `${run.telemetry.matched_events}/${run.telemetry.total_observed_events} observed events matched · ${run.telemetry.total_code_events} emit sites indexed`,
      metric: `${matchedPct}%`,
      status: matchedPct === 100 ? "pass" : "warn",
      evidence: run.telemetry.items
        .filter((i) => i.status !== "matched")
        .slice(0, 3)
        .map((i) => `${i.event_name} — ${i.status}`),
    });
  }

  // 6 — Edge cases
  if (run.checklistError) {
    gates.push({
      id: "edge-cases",
      name: "Edge cases",
      detail: `checklist generation failed: ${run.checklistError}`,
      metric: "error",
      status: "skipped",
      evidence: [],
    });
  } else if (!run.checklist) {
    gates.push({
      id: "edge-cases",
      name: "Edge cases",
      detail: "generated checklist — P0 items must be 0",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    gates.push({
      id: "edge-cases",
      name: "Edge cases",
      detail: `${run.checklist.total_items} items generated · ${run.checklist.p0_count} P0`,
      metric: `${run.checklist.p0_count} P0`,
      status: run.checklist.p0_count === 0 ? "pass" : "fail",
      evidence: run.checklist.items
        .filter((i) => i.priority === "P0")
        .slice(0, 3)
        .map((i) => `${i.contract_name} — ${i.scenario}`),
    });
  }

  // 7 — Scope coverage
  if (run.coverageError) {
    gates.push({
      id: "scope",
      name: "Scope coverage",
      detail: `coverage check failed: ${run.coverageError}`,
      metric: "error",
      status: "skipped",
      evidence: [],
    });
  } else if (!run.coverage) {
    gates.push({
      id: "scope",
      name: "Scope coverage",
      detail: "indexed repo contracts covered by the spec · threshold ≥80%",
      metric: "—",
      status: "pending",
      evidence: [],
    });
  } else {
    gates.push({
      id: "scope",
      name: "Scope coverage",
      detail: `${run.coverage.covered_contracts}/${run.coverage.total_repo_contracts} repo contracts covered by spec`,
      metric: `${run.coverage.coverage_percent}%`,
      status:
        run.coverage.coverage_percent >= 80 ? "pass" : "warn",
      evidence: [
        `uncovered models: ${run.coverage.uncovered_models.length}`,
        `uncovered routes: ${run.coverage.uncovered_routes.length}`,
        `uncovered telemetry: ${run.coverage.uncovered_telemetry.length}`,
        `uncovered ADRs: ${run.coverage.uncovered_adrs.length}`,
      ],
    });
  }

  return gates;
}

export default function GateChecklistView({
  repoRoot,
  prdMarkdown,
  report,
}: {
  repoRoot: string;
  prdMarkdown: string;
  report: DriftReport | null;
}) {
  const [run, setRun] = useState<RunState>(EMPTY_RUN);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [evaluatedAt, setEvaluatedAt] = useState<string | null>(null);

  const evaluate = useCallback(async () => {
    setBusy(true);
    setError(null);
    setRun(EMPTY_RUN);
    setSelected(null);
    const [flags, telemetry, checklist, coverage] = await Promise.allSettled([
      runFlagAudit({ prd_markdown: prdMarkdown, repo_root: repoRoot }),
      verifyTelemetry({ repo_root: repoRoot, events: [] }),
      generateChecklist({ prd_markdown: prdMarkdown, repo_root: repoRoot }),
      getScopeCoverage({ prd_markdown: prdMarkdown, repo_root: repoRoot }),
    ]);
    setRun({
      flags: flags.status === "fulfilled" ? flags.value : null,
      telemetry: telemetry.status === "fulfilled" ? telemetry.value : null,
      checklist: checklist.status === "fulfilled" ? checklist.value : null,
      coverage: coverage.status === "fulfilled" ? coverage.value : null,
      flagsError: flags.status === "rejected" ? String(flags.reason) : null,
      telemetryError:
        telemetry.status === "rejected" ? String(telemetry.reason) : null,
      checklistError:
        checklist.status === "rejected" ? String(checklist.reason) : null,
      coverageError:
        coverage.status === "rejected" ? String(coverage.reason) : null,
    });
    setEvaluatedAt(new Date().toISOString().slice(11, 16) + " UTC");
    setBusy(false);
  }, [prdMarkdown, repoRoot]);

  const gates = buildGates(report, run);
  const hasRun = evaluatedAt !== null;
  const evaluated = gates.filter(
    (g) => g.status === "pass" || g.status === "fail" || g.status === "warn",
  );
  const passing = evaluated.filter((g) => g.status === "pass").length;
  const failing = evaluated.filter((g) => g.status === "fail").length;
  const allClear =
    hasRun && failing === 0 && evaluated.length === gates.length;
  const active = gates.find((g) => g.id === selected) ?? gates[0];

  return (
    <section className="pane-spec" aria-labelledby="gate-checklist-heading">
      <div className="pane-head">
        <h2 id="gate-checklist-heading" className="sr-only">
          Release gate checklist
        </h2>
        <span className="tab on">Gate checklist</span>
        <span className="meta-right">
          {hasRun
            ? `${gates.length} gates · ${passing} passing · ${failing} failing`
            : "explainable verdicts"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="gate-head">
          <div>
            <div className="gate-eyebrow mono">
              RELEASE GATE · explainable verdicts
            </div>
            <p className="field-note" style={{ margin: "4px 0 0" }}>
              Every gate shows WHY — each status links to the evidence behind
              it. Verdicts recompute on the next evaluation.
            </p>
          </div>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => void evaluate()}
          >
            {busy ? "Evaluating…" : hasRun ? "Re-evaluate gates" : "Evaluate gates"}
          </button>
        </div>

        {!hasRun && !busy ? (
          <p className="empty-note">
            Run the gate evaluation to check alignment, citations, blocking
            findings, flags, telemetry, edge cases, and scope coverage. Drift
            gates use the latest audit report — run an audit first for full
            coverage.
          </p>
        ) : null}

        <div className="gate-grid">
          <div className="gate-list">
            {gates.map((gate) => {
              const meta = STATUS_META[gate.status];
              const isActive = active?.id === gate.id;
              return (
                <button
                  key={gate.id}
                  type="button"
                  className={`gate-row${isActive ? " active" : ""}`}
                  onClick={() => setSelected(gate.id)}
                >
                  <span className={`gate-icon ${meta.cls}`}>{meta.icon}</span>
                  <span className="gate-main">
                    <span className="gate-name">{gate.name}</span>
                    <span className="gate-detail">{gate.detail}</span>
                  </span>
                  <span className={`gate-metric chip ${meta.cls}`}>
                    {gate.metric}
                  </span>
                  <span className="gate-chevron">›</span>
                </button>
              );
            })}
          </div>

          {active ? (
            <div className="gate-evidence">
              <div className="gate-evidence-head mono">
                EVIDENCE · {active.name.toUpperCase()}
              </div>
              <div className="gate-evidence-status">
                <span className={`gate-icon ${STATUS_META[active.status].cls}`}>
                  {STATUS_META[active.status].icon}
                </span>
                <span>{active.detail}</span>
              </div>
              {active.evidence.length > 0 ? (
                <ol className="gate-steps">
                  {active.evidence.map((line, i) => (
                    <li key={i} className="gate-step mono">
                      <span className="gate-step-num">{String(i + 1).padStart(2, "0")}</span>
                      {line}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="empty-note">
                  No evidence recorded for this gate yet — evaluate gates or
                  run the underlying audit.
                </p>
              )}
            </div>
          ) : null}
        </div>

        {hasRun ? (
          <div className={`gate-verdict ${allClear ? "clear" : "blocked"}`}>
            <div>
              <div className="gate-verdict-title">
                {allClear
                  ? "ALL GATES PASSING — ready for review"
                  : `${failing} gate${failing === 1 ? "" : "s"} failing — not ready`}
              </div>
              <div className="gate-verdict-sub">
                {evaluatedAt
                  ? `evaluated ${evaluatedAt} · verdicts recompute on next run`
                  : ""}
              </div>
            </div>
            <div className="gate-verdict-note">
              Alignment ≠ security / test / perf / compliance approval
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
