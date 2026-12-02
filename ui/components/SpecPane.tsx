"use client";

import { useState, type ReactNode } from "react";
import type {
  DriftFinding,
  DriftReport,
  EdgeCaseChecklist,
  SeverityLevel,
} from "@/lib/types";

export type SpecTab = "spec" | "findings" | "checklist";

const SEVERITY_ORDER: SeverityLevel[] = ["critical", "high", "medium", "low"];

function severityRank(severity: SeverityLevel): number {
  return SEVERITY_ORDER.indexOf(severity);
}

function reqClass(severity: SeverityLevel): string {
  if (severity === "critical") return "req blocking";
  if (severity === "high" || severity === "medium") return "req drift";
  return "req";
}

function citeClass(finding: DriftFinding): string {
  if (finding.category === "fabricated_citation") return "cite bad";
  if (finding.code_citation) return "cite";
  return "cite stale";
}

/** Minimal markdown renderer: # / ## headings, - bullets, `code`, paragraphs. */
function inlineMarkdown(text: string): ReactNode {
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, i) =>
    part.startsWith("`") && part.endsWith("`") ? (
      <code key={i}>{part.slice(1, -1)}</code>
    ) : (
      part
    ),
  );
}

function SpecDocument({ markdown }: { markdown: string }) {
  const lines = markdown.split("\n");
  const blocks: ReactNode[] = [];
  let list: string[] = [];

  const flushList = (key: string) => {
    if (list.length === 0) return;
    blocks.push(
      <ul key={key}>
        {list.map((item, i) => (
          <li key={i}>{inlineMarkdown(item)}</li>
        ))}
      </ul>,
    );
    list = [];
  };

  lines.forEach((raw, index) => {
    const line = raw.trimEnd();
    if (line.startsWith("## ")) {
      flushList(`ul-${index}`);
      blocks.push(<h2 key={index}>{inlineMarkdown(line.slice(3))}</h2>);
    } else if (line.startsWith("# ")) {
      flushList(`ul-${index}`);
      blocks.push(<h1 key={index}>{inlineMarkdown(line.slice(2))}</h1>);
    } else if (line.startsWith("- ")) {
      list.push(line.slice(2));
    } else if (line === "") {
      flushList(`ul-${index}`);
    } else {
      flushList(`ul-${index}`);
      blocks.push(<p key={index}>{inlineMarkdown(line)}</p>);
    }
  });
  flushList("ul-end");

  return <div className="doc">{blocks}</div>;
}

export default function SpecPane({
  prdMarkdown,
  onPrdChange,
  report,
  checklist,
  activeTab,
  onTabChange,
}: {
  prdMarkdown: string;
  onPrdChange: (value: string) => void;
  report: DriftReport | null;
  checklist: EdgeCaseChecklist | null;
  activeTab: SpecTab;
  onTabChange: (tab: SpecTab) => void;
}) {
  const findings = report
    ? [...report.findings].sort(
        (a, b) => severityRank(a.severity) - severityRank(b.severity),
      )
    : [];

  type FindingFilter = "all" | "blocking" | "drift" | "low";
  const [findingFilter, setFindingFilter] = useState<FindingFilter>("all");

  const filterMatch = (finding: DriftFinding): boolean => {
    if (findingFilter === "all") return true;
    if (findingFilter === "blocking") return finding.severity === "critical";
    if (findingFilter === "drift")
      return finding.severity === "high" || finding.severity === "medium";
    return finding.severity === "low";
  };

  const visibleFindings = findings.filter(filterMatch);
  const filterCounts: Record<FindingFilter, number> = {
    all: findings.length,
    blocking: findings.filter((f) => f.severity === "critical").length,
    drift: findings.filter(
      (f) => f.severity === "high" || f.severity === "medium",
    ).length,
    low: findings.filter((f) => f.severity === "low").length,
  };

  return (
    <section className="pane-spec" aria-labelledby="prd-pane-heading">
      <div className="pane-head">
        <h2 id="prd-pane-heading" className="sr-only">
          Living PRD
        </h2>
        <button
          type="button"
          className={`tab${activeTab === "spec" ? " on" : ""}`}
          onClick={() => onTabChange("spec")}
        >
          Specification
        </button>
        <button
          type="button"
          className={`tab${activeTab === "findings" ? " on" : ""}`}
          onClick={() => onTabChange("findings")}
        >
          Findings{report ? ` (${findings.length})` : ""}
        </button>
        <button
          type="button"
          className={`tab${activeTab === "checklist" ? " on" : ""}`}
          onClick={() => onTabChange("checklist")}
        >
          Checklist{checklist ? ` (${checklist.total_items})` : ""}
        </button>
        <span className="meta-right">
          {report?.prd_path ?? "editable"} · live render
        </span>
      </div>

      <div className="scroll">
        {activeTab === "spec" ? (
          <>
            {report ? (
              <div className="score-strip" aria-label="Alignment score details">
                <span>overall {report.alignment_score.overall_score}</span>
                <span>
                  deterministic {report.alignment_score.deterministic_score}
                </span>
                <span>workflow {report.alignment_score.workflow_score}</span>
                <span>{report.total_citations_checked} citations checked</span>
              </div>
            ) : null}

            <SpecDocument markdown={prdMarkdown} />

            <h3 className="section-title">
              <label htmlFor="prd-source">Spec source · editable</label>
            </h3>
            <textarea
              id="prd-source"
              className="prd-source"
              value={prdMarkdown}
              onChange={(event) => onPrdChange(event.target.value)}
              spellCheck={false}
              rows={14}
            />
          </>
        ) : null}

        {activeTab === "findings" ? (
          !report ? (
            <p className="empty-note">
              Run an audit to check the spec against indexed contracts.
            </p>
          ) : findings.length === 0 ? (
            <p className="empty-note">
              No drift findings — spec and code agree.
            </p>
          ) : (
            <>
              <div className="find-filter" role="tablist" aria-label="Filter findings">
                {(
                  [
                    ["all", "ALL"],
                    ["blocking", "BLOCKING"],
                    ["drift", "DRIFT"],
                    ["low", "LOW"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    role="tab"
                    aria-selected={findingFilter === key}
                    className={`find-chip${findingFilter === key ? " on" : ""}`}
                    onClick={() => setFindingFilter(key)}
                  >
                    {label} · {filterCounts[key]}
                  </button>
                ))}
                <span className="find-sort">sort: severity ↓</span>
              </div>
              {visibleFindings.length === 0 ? (
                <p className="empty-note">
                  No {findingFilter} findings.
                </p>
              ) : (
                visibleFindings.map((finding, index) => (
                  <div
                    className={reqClass(finding.severity)}
                    key={`${finding.spec_reference}-${index}`}
                  >
                    <span className="rid">
                      <span
                        className={`find-sev ${finding.severity === "critical" ? "blocking" : finding.severity === "low" ? "low" : "drift"}`}
                      >
                        {finding.severity === "critical"
                          ? "BLOCKING"
                          : finding.severity === "low"
                            ? "LOW"
                            : "DRIFT"}
                      </span>{" "}
                      {finding.category.replace(/_/g, " ")} ·{" "}
                      {finding.spec_reference}
                    </span>
                    <p>
                      {finding.message}
                      {finding.code_citation ? (
                        <>
                          {" "}
                          <code className={citeClass(finding)}>
                            {finding.code_citation}
                          </code>
                        </>
                      ) : null}
                    </p>
                    <span className="remediation">{finding.remediation}</span>
                  </div>
                ))
              )}
            </>
          )
        ) : null}

        {activeTab === "checklist" ? (
          !checklist ? (
            <p className="empty-note">
              Generate an edge-case checklist to see prioritized scenarios.
            </p>
          ) : (
            <>
              <div className="ec-banner">
                Suggested from spec intent — each item must be confirmed
                against the index before it counts as coverage.{" "}
                <span className="ec-banner-lavender">
                  Model output, not indexed evidence.
                </span>
              </div>
              <div className="ec-head mono">
                <span>◈ GENERATED — UNVERIFIED</span>
                <span>
                  {checklist.total_items} items · {checklist.p0_count} P0
                </span>
              </div>
              <div className="ec-list">
                {checklist.items.map((item) => (
                  <div
                    className="ec-row"
                    key={`${item.contract_name}-${item.citation}-${item.scenario}`}
                  >
                    <span className="ec-box mono" aria-hidden="true">
                      ☐
                    </span>
                    <span className="ec-body">
                      <span className="ec-scenario">{item.scenario}</span>
                      <span className="ec-expected">
                        Expected: {item.expected_behavior}
                      </span>
                    </span>
                    <code className="ec-cite mono">
                      {item.citation || "—"}
                    </code>
                    <span className="ec-status mono">
                      <span className={`badge pri-${item.priority.toLowerCase()}`}>
                        {item.priority}
                      </span>{" "}
                      PENDING
                    </span>
                  </div>
                ))}
              </div>
              <div className="ec-foot">
                <span>
                  {checklist.total_items} pending verification — confirmed
                  items feed release readiness
                </span>
              </div>
            </>
          )
        ) : null}
      </div>
    </section>
  );
}
