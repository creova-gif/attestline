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
  const verified = report
    ? reqs.filter((r) => reqStatus(r, report).chip === "v").length
    : 0;
  const drift = report
    ? reqs.filter(
        (r) =>
          reqStatus(r, report).chip === "b" ||
          reqStatus(r, report).chip === "d",
      ).length
    : 0;

  const sections = useMemo(() => {
    const order: string[] = [];
    const map = new Map<string, Requirement[]>();
    for (const r of reqs) {
      if (!map.has(r.section)) {
        map.set(r.section, []);
        order.push(r.section);
      }
      map.get(r.section)!.push(r);
    }
    return order.map((s) => ({ name: s, items: map.get(s)! }));
  }, [reqs]);

  return (
    <section className="pane-spec" aria-labelledby="reqs-heading">
      <div className="pane-head">
        <h2 id="reqs-heading" className="sr-only">
          Requirements
        </h2>
        <span className="tab on">Requirements</span>
        <span className="meta-right">
          {reqs.length} parsed from editor buffer
        </span>
      </div>

      <div className="scroll">
        <p className="field-note">
          Requirements are parsed client-side from the editor. Statuses come
          from the last drift audit — run an audit to verify them.
        </p>

        {report ? (
          <div className="score-strip">
            <span>{reqs.length} requirements</span>
            <span className="chip v">{verified} verified</span>
            <span className="chip b">{drift} with findings</span>
          </div>
        ) : null}

        {reqs.length === 0 ? (
          <p className="empty-note">
            No bullet requirements found in the spec. Add `- ` items under
            headings in the Living PRD.
          </p>
        ) : (
          sections.map((sec) => (
            <div key={sec.name}>
              <h3 className="section-title">{sec.name}</h3>
              {sec.items.map((req) => {
                const status = reqStatus(req, report);
                const cardClass =
                  status.chip === "b"
                    ? "req blocking"
                    : status.chip === "d"
                      ? "req drift"
                      : "req";
                return (
                  <div className={cardClass} key={req.id}>
                    <span className="rid">
                      {req.id} · {status.label}
                    </span>
                    <p>
                      {req.text}{" "}
                      {req.citations.map((c) => (
                        <code className="cite" key={c}>
                          {c}
                        </code>
                      ))}
                    </p>
                  </div>
                );
              })}
            </div>
          ))
        )}
      </div>
    </section>
  );
}
