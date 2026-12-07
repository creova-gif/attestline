"use client";

import { useEffect, useMemo, useState } from "react";
import type { DriftReport, RepoMap } from "@/lib/types";
import type { View } from "@/components/Workspace";

interface SearchItem {
  id: string;
  group: "requirements" | "contracts" | "findings" | "commands";
  title: string;
  detail: string;
  cite: string | null;
  badge?: string;
  target: View;
}

const RECENT_KEY = "attestline:search-recent";
const SAVED_KEY = "attestline:search-saved";

function loadJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function saveJson(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage unavailable */
  }
}

/** Bullets under markdown headings — same extraction as Requirements/PRD import. */
function parseRequirements(markdown: string): { id: string; text: string; section: string; line: number }[] {
  const out: { id: string; text: string; section: string; line: number }[] = [];
  let section = "General";
  let seq = 0;
  markdown.split("\n").forEach((raw, i) => {
    const line = raw.trim();
    const h = /^#{2,6}\s+(.+)$/.exec(line);
    if (h) {
      section = h[1].trim();
      return;
    }
    const b = /^[-*]\s+(.+)$/.exec(line);
    if (!b) return;
    seq += 1;
    out.push({
      id: `REQ-${String(seq).padStart(3, "0")}`,
      text: b[1].trim(),
      section,
      line: i + 1,
    });
  });
  return out;
}

const COMMANDS: { label: string; hint: string; target: View }[] = [
  { label: "Open requirements", hint: "spec traceability", target: "requirements" },
  { label: "Open contract explorer", hint: "models · routes · telemetry · ADRs", target: "contracts" },
  { label: "Open contract compare", hint: "cross-source field diff", target: "contract-compare" },
  { label: "Open evidence inspector", hint: "finding → cited source", target: "evidence" },
  { label: "Open flag verification", hint: "feature-flag audit", target: "flags" },
  { label: "Open telemetry verification", hint: "declared vs emitted events", target: "telemetry" },
  { label: "Open verification history", hint: "audit run trend", target: "history" },
  { label: "Open citation repair", hint: "spec citation fixes", target: "repair" },
  { label: "Open federation", hint: "multi-repo alignment", target: "federation" },
  { label: "Open ticket audit", hint: "Linear/Jira sync check", target: "tickets" },
  { label: "Open artifacts", hint: "requirements & evidence links", target: "artifacts" },
  { label: "Open index status", hint: "repo index health", target: "repo-index" },
];

const GROUPS = [
  { key: "all", label: "All" },
  { key: "requirements", label: "Requirements" },
  { key: "contracts", label: "Contracts" },
  { key: "findings", label: "Findings" },
  { key: "commands", label: "Commands" },
] as const;

type GroupKey = (typeof GROUPS)[number]["key"];

export default function GlobalSearchView({
  active = true,
  repoRoot,
  repoMap,
  prdMarkdown,
  report,
  onNavigate,
}: {
  active?: boolean;
  repoRoot: string;
  repoMap: RepoMap | null;
  prdMarkdown: string;
  report: DriftReport | null;
  onNavigate?: (view: View) => void;
}) {
  const [query, setQuery] = useState("");
  const [group, setGroup] = useState<GroupKey>("all");
  const [recent, setRecent] = useState<string[]>([]);
  const [saved, setSaved] = useState<string[]>([]);

  useEffect(() => {
    if (active) {
      setRecent(loadJson(RECENT_KEY, []));
      setSaved(loadJson(SAVED_KEY, []));
    }
  }, [active]);

  const items = useMemo<SearchItem[]>(() => {
    const q = query.trim().toLowerCase();
    const match = (s: string) => !q || s.toLowerCase().includes(q);
    const out: SearchItem[] = [];

    for (const r of parseRequirements(prdMarkdown)) {
      const hay = `${r.id} ${r.text} ${r.section}`;
      if (!match(hay)) continue;
      out.push({
        id: `req-${r.id}`,
        group: "requirements",
        title: r.id,
        detail: r.text,
        cite: `PROJECT_SPEC.md:${r.line}`,
        badge: r.section || undefined,
        target: "requirements",
      });
    }

    if (repoMap) {
      for (const m of repoMap.models) {
        const cite = `${m.file_path}:${m.line}`;
        const hay = `${m.name} ${m.base_classes.join(" ")} ${cite}`;
        if (!match(hay)) continue;
        out.push({
          id: `model-${m.name}`,
          group: "contracts",
          title: m.name,
          detail: `model — ${m.fields.length} fields · ${m.base_classes.join(", ") || "base"}`,
          cite,
          badge: "MODEL",
          target: "contracts",
        });
      }
      for (const r of repoMap.routes) {
        const cite = `${r.file_path}:${r.line}`;
        const title = `${r.method} ${r.path}`;
        const hay = `${title} ${r.function_name} ${cite}`;
        if (!match(hay)) continue;
        out.push({
          id: `route-${r.method}-${r.path}`,
          group: "contracts",
          title,
          detail: `route — ${r.function_name} · ${r.request_model ?? "—"} → ${r.response_model ?? "—"}`,
          cite,
          badge: r.method,
          target: "contracts",
        });
      }
      for (const t of repoMap.telemetry) {
        const cite = `${t.file_path}:${t.line}`;
        const hay = `${t.event_name} ${cite} ${t.properties.join(" ")}`;
        if (!match(hay)) continue;
        out.push({
          id: `tel-${t.event_name}`,
          group: "contracts",
          title: t.event_name,
          detail: `telemetry — ${t.properties.length} props · ${t.source_kind}`,
          cite,
          badge: "EVENT",
          target: "telemetry",
        });
      }
      for (const a of repoMap.adrs) {
        const cite = `${a.file_path}:${a.line}`;
        const hay = `${a.adr_id} ${a.title} ${a.status} ${cite}`;
        if (!match(hay)) continue;
        out.push({
          id: `adr-${a.adr_id}`,
          group: "contracts",
          title: a.adr_id,
          detail: `ADR — ${a.title}`,
          cite,
          badge: a.status,
          target: "contracts",
        });
      }
    }

    if (report) {
      for (const [i, f] of report.findings.entries()) {
        const hay = `${f.spec_reference} ${f.code_citation ?? ""} ${f.message} ${f.category}`;
        if (!match(hay)) continue;
        out.push({
          id: `finding-${i}-${f.spec_reference}`,
          group: "findings",
          title: f.spec_reference,
          detail: `${f.category} · ${f.severity} — ${f.message}`,
          cite: f.code_citation,
          badge: f.severity.toUpperCase(),
          target: "evidence",
        });
      }
    }

    for (const c of COMMANDS) {
      if (!match(`${c.label} ${c.hint}`)) continue;
      out.push({
        id: `cmd-${c.label}`,
        group: "commands",
        title: c.label,
        detail: c.hint,
        cite: null,
        badge: "VIEW",
        target: c.target,
      });
    }

    return out;
  }, [query, prdMarkdown, repoMap, report]);

  const counts = useMemo(() => {
    const c: Record<GroupKey, number> = {
      all: items.length,
      requirements: 0,
      contracts: 0,
      findings: 0,
      commands: 0,
    };
    for (const it of items) c[it.group] += 1;
    return c;
  }, [items]);

  const visible = useMemo(
    () =>
      items
        .filter((it) => group === "all" || it.group === group)
        .slice(0, 60),
    [items, group],
  );

  const grouped = useMemo(() => {
    const order: SearchItem["group"][] = [
      "requirements",
      "contracts",
      "findings",
      "commands",
    ];
    return order
      .map((g) => ({
        group: g,
        items: visible.filter((it) => it.group === g),
      }))
      .filter((s) => s.items.length > 0);
  }, [visible]);

  const commitQuery = (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setRecent((prev) => {
      const next = [trimmed, ...prev.filter((r) => r !== trimmed)].slice(0, 6);
      saveJson(RECENT_KEY, next);
      return next;
    });
  };

  const toggleSaved = (id: string) => {
    setSaved((prev) => {
      const next = prev.includes(id)
        ? prev.filter((s) => s !== id)
        : [...prev, id];
      saveJson(SAVED_KEY, next);
      return next;
    });
  };

  const open = (it: SearchItem) => {
    commitQuery(query);
    onNavigate?.(it.target);
  };

  const hasQuery = query.trim().length > 0;

  return (
    <section className="pane-spec" aria-labelledby="gsearch-heading">
      <div className="pane-head">
        <h2 id="gsearch-heading" className="sr-only">
          Global search
        </h2>
        <span className="tab on">Search</span>
        <span className="meta-right mono">{repoRoot}</span>
      </div>

      <div className="scroll gs-wrap">
        <div className="gs-box">
          <div className="gs-inputrow">
            <span className="gs-amp mono" aria-hidden="true">
              ⌕
            </span>
            <input
              className="gs-input"
              type="text"
              placeholder="Search requirements, contracts, findings, commands…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && visible[0]) open(visible[0]);
              }}
              autoFocus={active}
            />
            <span className="gs-scope mono">scope: {repoRoot}</span>
          </div>

          <div className="gs-tabs">
            {GROUPS.map((g) => (
              <button
                key={g.key}
                type="button"
                className={`gs-tab${group === g.key ? " on" : ""}`}
                onClick={() => setGroup(g.key)}
              >
                {g.label}
                <span className="gs-tab-count mono">{counts[g.key]}</span>
              </button>
            ))}
          </div>

          {!hasQuery ? (
            <div className="gs-idle">
              {recent.length > 0 ? (
                <div className="gs-idle-block">
                  <span className="gs-idle-label">RECENT SEARCHES</span>
                  {recent.map((r) => (
                    <button
                      key={r}
                      type="button"
                      className="gs-recent"
                      onClick={() => setQuery(r)}
                    >
                      {r}
                    </button>
                  ))}
                </div>
              ) : null}
              {saved.length > 0 ? (
                <div className="gs-idle-block">
                  <span className="gs-idle-label">SAVED</span>
                  {items
                    .filter((it) => saved.includes(it.id))
                    .slice(0, 8)
                    .map((it) => (
                      <button
                        key={it.id}
                        type="button"
                        className="gs-recent"
                        onClick={() => open(it)}
                      >
                        ★ {it.title}
                      </button>
                    ))}
                </div>
              ) : null}
              {!recent.length && !saved.length ? (
                <p className="field-note">
                  Type to search the spec, the contract index, drift findings,
                  and view commands. Results are filtered client-side from the
                  loaded index — no query leaves your browser.
                </p>
              ) : null}
            </div>
          ) : (
            <>
              {grouped.map((section) => (
                <div key={section.group} className="gs-group">
                  <span className="gs-group-label">
                    {section.group.toUpperCase()}
                  </span>
                  {section.items.map((it) => (
                    <button
                      key={it.id}
                      type="button"
                      className="gs-row"
                      onClick={() => open(it)}
                    >
                      <span
                        className="gs-star"
                        role="button"
                        tabIndex={-1}
                        aria-label={
                          saved.includes(it.id) ? "Unsave" : "Save"
                        }
                        onClick={(e) => {
                          e.stopPropagation();
                          toggleSaved(it.id);
                        }}
                      >
                        {saved.includes(it.id) ? "★" : "☆"}
                      </span>
                      <span className="gs-row-main">
                        <span className="gs-row-title">
                          {it.badge ? (
                            <span className="gs-badge mono">{it.badge}</span>
                          ) : null}
                          {it.title}
                        </span>
                        <span className="gs-row-detail">{it.detail}</span>
                      </span>
                      {it.cite ? (
                        <span className="mono gs-row-cite">{it.cite}</span>
                      ) : null}
                    </button>
                  ))}
                </div>
              ))}
              {visible.length === 0 ? (
                <p className="field-note gs-empty">
                  No matches for “{query}” in the loaded spec, index, findings,
                  or commands.
                </p>
              ) : null}
            </>
          )}

          <div className="gs-foot">
            <span className="mono">
              {hasQuery
                ? `showing ${visible.length} of ${items.length} · client-side filter`
                : `${items.length} searchable items · ranked by group`}
            </span>
            <span className="mono">↵ open · esc clear</span>
          </div>
        </div>
      </div>
    </section>
  );
}
