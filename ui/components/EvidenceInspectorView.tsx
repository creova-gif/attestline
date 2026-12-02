"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { getRepoFile } from "@/lib/api";
import type { DriftFinding, DriftReport, RepoFileResponse } from "@/lib/types";

const CATEGORY_LABEL: Record<string, string> = {
  fabricated_citation: "fabricated citation",
  missing_model: "missing model",
  missing_field: "missing field",
  type_mismatch: "type mismatch",
  missing_route: "missing route",
  method_mismatch: "method mismatch",
  unindexed_adr: "unindexed ADR",
  missing_telemetry: "missing telemetry",
  telemetry_property_mismatch: "telemetry property mismatch",
};

function severityChip(severity: DriftFinding["severity"]): {
  label: string;
  cls: string;
} {
  switch (severity) {
    case "critical":
      return { label: "BLOCKING", cls: "b" };
    case "high":
      return { label: "DRIFT", cls: "d" };
    case "medium":
      return { label: "LOW", cls: "u" };
    default:
      return { label: "LOW", cls: "u" };
  }
}

function parseCitation(
  citation: string | null,
): { path: string; line: number } | null {
  if (!citation) return null;
  const match = citation.match(/^(.*):(\d+)$/);
  if (!match) return null;
  return { path: match[1], line: Number(match[2]) };
}

export default function EvidenceInspectorView({
  repoRoot,
  report,
}: {
  repoRoot: string;
  report: DriftReport | null;
}) {
  const findings = useMemo(() => report?.findings ?? [], [report]);
  const [index, setIndex] = useState(0);
  const [file, setFile] = useState<RepoFileResponse | null>(null);
  const [fileBusy, setFileBusy] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const finding: DriftFinding | null = findings[index] ?? null;
  const citation = finding ? parseCitation(finding.code_citation) : null;

  const loadFile = useCallback(async () => {
    if (!citation) {
      setFile(null);
      setFileError(null);
      return;
    }
    setFileBusy(true);
    setFileError(null);
    try {
      setFile(await getRepoFile({ repo_root: repoRoot, path: citation.path }));
    } catch (exc) {
      setFile(null);
      setFileError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setFileBusy(false);
    }
  }, [citation?.path, citation?.line, repoRoot]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setIndex(0);
  }, [report]);

  useEffect(() => {
    void loadFile();
  }, [loadFile]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (target.tagName === "INPUT" || target.tagName === "TEXTAREA") return;
      if (event.key === "j" && index < findings.length - 1) {
        event.preventDefault();
        setIndex((i) => i + 1);
      } else if (event.key === "k" && index > 0) {
        event.preventDefault();
        setIndex((i) => i - 1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [index, findings.length]);

  const fileLines = useMemo(() => {
    if (!file) return [];
    return file.content.split("\n");
  }, [file]);

  const sev = finding ? severityChip(finding.severity) : null;

  return (
    <section className="pane-spec" aria-labelledby="evidence-heading">
      <div className="pane-head">
        <h2 id="evidence-heading" className="sr-only">
          Evidence inspector
        </h2>
        <span className="tab on">Evidence inspector</span>
        <span className="meta-right">
          {findings.length > 0
            ? `finding ${index + 1} of ${findings.length} · j/k to move`
            : "no findings"}
        </span>
      </div>

      <div className="scroll">
        {!report ? (
          <p className="empty-note">
            Run a drift audit first — the inspector walks its findings with
            their code evidence.
          </p>
        ) : findings.length === 0 ? (
          <p className="empty-note">
            The latest audit produced no findings — nothing to inspect.
          </p>
        ) : finding && sev ? (
          <div className="evi-grid">
            <div className="evi-main">
              <div className="evi-title-row">
                <span className={`chip ${sev.cls}`}>{sev.label}</span>
                <h3 className="evi-title">
                  {finding.spec_reference} —{" "}
                  {CATEGORY_LABEL[finding.category] ?? finding.category}
                </h3>
              </div>
              <p className="evi-message">{finding.message}</p>
              {finding.remediation ? (
                <p className="evi-remediation">
                  <span className="mono">REMEDIATION</span> {finding.remediation}
                </p>
              ) : null}
              <div className="evi-provenance mono">
                <div>PROVENANCE</div>
                <div>
                  spec: {finding.spec_reference} · check:{" "}
                  {finding.category.replace(/_/g, "-")}
                </div>
                <div>
                  {finding.code_citation
                    ? `code: ${finding.code_citation}`
                    : "code: no citation attached"}
                </div>
                <div>engine: deterministic · no model involved</div>
              </div>
              <div className="evi-actions">
                {citation ? (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => void loadFile()}
                    disabled={fileBusy}
                  >
                    {fileBusy
                      ? "Loading…"
                      : `Open ${citation.path}:${citation.line}`}
                  </button>
                ) : null}
                {finding.code_citation ? (
                  <button
                    type="button"
                    className="btn ghost"
                    onClick={() =>
                      void navigator.clipboard?.writeText(
                        finding.code_citation ?? "",
                      )
                    }
                  >
                    Copy citation
                  </button>
                ) : null}
              </div>
            </div>

            <div className="evi-file">
              {fileError ? (
                <p className="error-banner" role="alert">
                  {fileError}
                </p>
              ) : null}
              {file ? (
                <>
                  <div className="evi-file-head">
                    <span className="mono evi-file-path">{file.path}</span>
                    <span className="mono evi-file-meta">
                      indexed · utf-8 · {fileLines.length} lines
                    </span>
                  </div>
                  <div className="evi-code">
                    {fileLines.map((line, i) => {
                      const lineNo = i + 1;
                      const isCited =
                        citation !== null && lineNo === citation.line;
                      const inWindow =
                        citation === null ||
                        Math.abs(lineNo - citation.line) <= 30;
                      if (!inWindow) return null;
                      return (
                        <div
                          key={lineNo}
                          className={`evi-code-line${isCited ? " cited" : ""}`}
                        >
                          <span className="evi-line-no mono">
                            {lineNo}
                          </span>
                          <span className="evi-line-text">{line || " "}</span>
                          {isCited ? (
                            <span className="evi-cited-tag mono">
                              ← cited
                            </span>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                </>
              ) : (
                <p className="empty-note">
                  {fileBusy
                    ? "Loading file…"
                    : citation
                      ? "Select “Open” to load the cited file."
                      : "This finding has no code citation to display."}
                </p>
              )}
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
