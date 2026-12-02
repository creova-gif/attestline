"use client";

import { useCallback, useState } from "react";
import { getScopeCoverage } from "@/lib/api";
import type { ScopeCoverageDetail, ScopeCoverageItem } from "@/lib/types";

const KIND_LABEL: Record<ScopeCoverageItem["contract_kind"], string> = {
  model: "MODELS",
  route: "ROUTES",
  telemetry: "TELEMETRY",
  adr: "ADRS",
};

const KIND_ORDER: ScopeCoverageItem["contract_kind"][] = [
  "model",
  "route",
  "telemetry",
  "adr",
];

export default function ScopeCoverageView({
  repoRoot,
  prdMarkdown,
}: {
  repoRoot: string;
  prdMarkdown: string;
}) {
  const [report, setReport] = useState<ScopeCoverageDetail | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(
        await getScopeCoverage({ prd_markdown: prdMarkdown, repo_root: repoRoot }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [prdMarkdown, repoRoot]);

  const uncovered = report
    ? report.items.filter((i) => !i.covered).length
    : 0;

  return (
    <section className="pane-spec" aria-labelledby="scope-heading">
      <div className="pane-head">
        <h2 id="scope-heading" className="sr-only">
          Scope coverage
        </h2>
        <span className="tab on">Scope coverage</span>
        <span className="meta-right">
          {report
            ? `${report.covered_contracts}/${report.total_repo_contracts} contracts covered`
            : "repo contracts referenced by the PRD"}
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <div className="scope-head-card">
          <div className="scope-head-row">
            <h3 className="scope-title">Spec scope</h3>
            {report ? (
              <>
                <span className="chip v">
                  ✓ {report.covered_contracts}/{report.total_repo_contracts} covered
                </span>
                <span className="chip d">Δ {uncovered} uncovered</span>
              </>
            ) : null}
            <span className="scope-spacer" />
            <span className="scope-legend mono">✓ covered · Δ uncovered</span>
          </div>
          {report ? (
            <div
              className="scope-bar"
              role="progressbar"
              aria-valuenow={Math.round(report.coverage_percent)}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Scope coverage percent"
            >
              <div
                className={`scope-bar-fill${report.coverage_percent >= 80 ? " ok" : " warn"}`}
                style={{ width: `${Math.min(100, report.coverage_percent)}%` }}
              />
            </div>
          ) : null}
          {report ? (
            <p className="scope-pct mono">
              {report.coverage_percent.toFixed(0)}% of indexed repo contracts are
              referenced by the spec
            </p>
          ) : (
            <p className="field-note">
              Computes which indexed repo contracts (models, routes, telemetry,
              ADRs) the Living PRD references by name or path.
            </p>
          )}
          <div className="scope-actions">
            <button
              type="button"
              className="btn"
              disabled={busy || prdMarkdown.trim() === ""}
              onClick={() => void run()}
            >
              {busy ? "Computing…" : report ? "Recompute coverage" : "Compute coverage"}
            </button>
          </div>
        </div>

        {report ? (
          report.total_repo_contracts === 0 ? (
            <p className="empty-note">
              No contracts in the index yet — index a repository first.
            </p>
          ) : (
            KIND_ORDER.map((kind) => {
              const items = report.items.filter((i) => i.contract_kind === kind);
              if (items.length === 0) return null;
              const kindUncovered = items.filter((i) => !i.covered).length;
              return (
                <div className="scope-group" key={kind}>
                  <div className="scope-group-head">
                    <span className="scope-group-label mono">
                      {KIND_LABEL[kind]}
                    </span>
                    <span className="scope-group-count mono">
                      {items.length - kindUncovered}/{items.length}
                    </span>
                  </div>
                  {items.map((item) => (
                    <div
                      className={`scope-row${item.covered ? "" : " uncovered"}`}
                      key={`${kind}:${item.citation}:${item.name}`}
                    >
                      <span
                        className={`scope-mark mono${item.covered ? " covered" : ""}`}
                      >
                        {item.covered ? "✓" : "Δ"}
                      </span>
                      <span className="scope-name">{item.name}</span>
                      <span className="scope-cite mono">{item.citation}</span>
                    </div>
                  ))}
                </div>
              );
            })
          )
        ) : null}

        {report ? (
          <p className="field-note scope-foot">
            showing {report.items.length} contracts ·{" "}
            {report.coverage_percent.toFixed(0)}% covered · uncovered contracts
            are indexed code the spec does not reference
          </p>
        ) : null}
      </div>
    </section>
  );
}
