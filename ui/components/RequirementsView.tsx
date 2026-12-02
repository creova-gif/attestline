"use client";

import { useMemo } from "react";
import type { DriftReport, SeverityLevel } from "@/lib/types";

interface Requirement {
  id: string;
  section: string;
  text: string;
  citations: string[];
}

const PATH_CITE = /[\w./-]+\.[a-z]+(?::\d+)?/i;

function parseRequirements(markdown: string): Requirement[] {
  const reqs: Requirement[] = [];
  let section = "General";
  let seq = 0;
  for (const line of markdown.split("\n")) {
    const heading = /^#{2,6}\s+(.+)/.exec(line.trim());
    if (heading) {
      section = heading[1].trim();
      continue;
    }
    const bullet = /^[-*]\s+(.+)/.exec(line.trim());
    if (!bullet) continue;
    seq += 1;
    const text = bullet[1].trim();
    const citations = [
      ...text.matchAll(/`([^`]+)`|\b([\w./-]+\.[a-z]+:\d+)\b/gi),
    ]
      .map((m) => m[1] ?? m[2])
      .filter((c) => PATH_CITE.test(c));
    reqs.push({
      id: `REQ-${String(seq).padStart(3, "0")}`,
      section,
      text,
      citations,
    });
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

type ReqStatus = { chip: "v" | "d" | "b" | "u"; label: string };

const SEVERITY_CHIP: Record<SeverityLevel, ReqStatus> = {
  critical: { chip: "b", label: "blocking" },
  high: { chip: "b", label: "drift" },
  medium: { chip: "d", label: "drift" },
  low: { chip: "u", label: "noted" },
};

function reqStatus(
  req: Requirement,
  report: DriftReport | null,
): ReqStatus {
  if (!report) return { chip: "u", label: "unverified" };
  const hits = report.findings.filter((f) =>
    findingHitsReq(f.spec_reference, req),
  );
  if (hits.length > 0) {
    const worst = hits.reduce<SeverityLevel>((acc, f) => {
      const order: SeverityLevel[] = ["critical", "high", "medium", "low"];
      return order.indexOf(f.severity) < order.indexOf(acc)
        ? f.severity
        : acc;
    }, "low");
    return SEVERITY_CHIP[worst];
  }
  // Positive evidence = a file:line citation, which is what the backend
  // actually resolves; a bare filename claim stays unverified.
  const checkable = req.citations.some((c) => /:\d+$/.test(c));
  if (checkable) return { chip: "v", label: "verified" };
  return req.citations.length > 0
    ? { chip: "u", label: "unverified" }
    : { chip: "u", label: "uncited" };
}

export default function RequirementsView({
  prdMarkdown,
  report,
}: {
  prdMarkdown: string;
  report: DriftReport | null;
}) {
  const reqs = useMemo(() => parseRequirements(prdMarkdown), [prdMarkdown]);
  const statuses = useMemo(
    () => reqs.map((r) => reqStatus(r, report)),
    [reqs, report],
  );
  const verified = statuses.filter((s) => s.chip === "v").length;
  const drift = statuses.filter((s) => s.chip === "d").length;
  const blocking = statuses.filter((s) => s.chip === "b").length;

  return (
    <section className="pane-spec" aria-labelledby="reqs-heading">
      <div className="pane-head">
        <h2 id="reqs-heading" className="sr-only">
          Requirements
        </h2>
        <span className="tab on">Requirements</span>
        <span className="meta-right req-counts">
          {report ? (
            <>
              <span className="req-count verified">{verified} verified</span>
              <span className="req-count drift">{drift} drift</span>
              <span className="req-count blocking">{blocking} blocking</span>
            </>
          ) : (
            `${reqs.length} parsed from editor buffer`
          )}
        </span>
      </div>

      <div className="scroll">
        <p className="field-note">
          Requirements are parsed client-side from the editor. Statuses come
          from the last drift audit — run an audit to verify them.
        </p>

        {reqs.length === 0 ? (
          <p className="empty-note">
            No bullet requirements found in the spec. Add `- ` items under
            headings in the Living PRD.
          </p>
        ) : (
          <div className="req-table" role="table" aria-label="Requirements">
            <div className="req-row req-head" role="row">
              <span role="columnheader">ID</span>
              <span role="columnheader">Statement</span>
              <span role="columnheader">Section</span>
              <span role="columnheader">Citation</span>
              <span role="columnheader" className="req-state-col">
                State
              </span>
            </div>
            {reqs.map((req, i) => {
              const status = statuses[i];
              const stateClass =
                status.chip === "b"
                  ? "blocking"
                  : status.chip === "d"
                    ? "drift"
                    : status.chip === "v"
                      ? "verified"
                      : "";
              return (
                <div
                  className={`req-row${stateClass ? ` ${stateClass}` : ""}`}
                  role="row"
                  key={req.id}
                >
                  <span className="req-id mono" role="cell">
                    {req.id}
                  </span>
                  <span className="req-text" role="cell">
                    {req.text}
                  </span>
                  <span className="req-section mono" role="cell">
                    {req.section}
                  </span>
                  <span className="req-cite mono" role="cell">
                    {req.citations.length > 0
                      ? req.citations[0]
                      : "—"}
                    {req.citations.length > 1 ? (
                      <span className="req-more"> +{req.citations.length - 1}</span>
                    ) : null}
                  </span>
                  <span
                    className={`req-state mono ${stateClass}`}
                    role="cell"
                  >
                    {status.label.toUpperCase()}
                  </span>
                </div>
              );
            })}
            <p className="field-note req-foot">
              showing {reqs.length} of {reqs.length}
              {report ? " · statuses from last audit" : " · run an audit to verify"}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
