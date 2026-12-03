"use client";

import { useEffect, useMemo, useState } from "react";
import { getRepoFile } from "@/lib/api";
import type { ADRContract, RepoMap } from "@/lib/types";

function statusChip(status: string): { label: string; cls: string } {
  const s = status.toLowerCase();
  if (s.includes("accept")) return { label: status.toUpperCase(), cls: "adr-ok" };
  if (s.includes("supersed"))
    return { label: status.toUpperCase(), cls: "adr-sup" };
  if (s.includes("propos") || s.includes("draft"))
    return { label: status.toUpperCase(), cls: "adr-prop" };
  if (s.includes("deprecat") || s.includes("reject"))
    return { label: status.toUpperCase(), cls: "adr-sup" };
  return { label: status.toUpperCase() || "UNKNOWN", cls: "" };
}

function parseSections(markdown: string): { heading: string; body: string }[] {
  const sections: { heading: string; body: string }[] = [];
  let current: { heading: string; body: string } | null = null;
  for (const raw of markdown.split("\n")) {
    const m = raw.match(/^(#{1,3})\s+(.*)$/);
    if (m) {
      if (current) sections.push(current);
      current = { heading: m[2].trim(), body: "" };
    } else if (current) {
      current.body += raw + "\n";
    }
  }
  if (current) sections.push(current);
  return sections.filter((s) => s.body.trim().length > 0 || s.heading);
}

function specMentions(prdMarkdown: string, adrId: string): string[] {
  const needle = adrId.toLowerCase();
  const hits: string[] = [];
  for (const raw of prdMarkdown.split("\n")) {
    const line = raw.trim();
    if (/^[-*]\s+/.test(line) && line.toLowerCase().includes(needle)) {
      hits.push(line.replace(/^[-*]\s+/, ""));
      if (hits.length >= 6) break;
    }
  }
  return hits;
}

export default function AdrExplorerView({
  repoRoot,
  repoMap,
  prdMarkdown,
}: {
  repoRoot: string;
  repoMap: RepoMap | null;
  prdMarkdown: string;
}) {
  const adrs = useMemo(
    () =>
      [...(repoMap?.adrs ?? [])].sort((a, b) =>
        b.adr_id.localeCompare(a.adr_id),
      ),
    [repoMap],
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected: ADRContract | null =
    adrs.find((a) => a.adr_id === selectedId) ?? adrs[0] ?? null;

  const [content, setContent] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!selected) {
      setContent(null);
      return;
    }
    let cancelled = false;
    setBusy(true);
    setFileError(null);
    getRepoFile({ repo_root: repoRoot, path: selected.file_path })
      .then((res) => {
        if (!cancelled) setContent(res.content);
      })
      .catch((exc) => {
        if (!cancelled) {
          setContent(null);
          setFileError(exc instanceof Error ? exc.message : String(exc));
        }
      })
      .finally(() => {
        if (!cancelled) setBusy(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected?.adr_id, selected?.file_path, repoRoot]); // eslint-disable-line react-hooks/exhaustive-deps

  const sections = useMemo(
    () => (content ? parseSections(content) : []),
    [content],
  );
  const mentions = useMemo(
    () => (selected ? specMentions(prdMarkdown, selected.adr_id) : []),
    [prdMarkdown, selected],
  );

  const counts = useMemo(() => {
    const c = { accepted: 0, superseded: 0, proposed: 0, other: 0 };
    for (const a of adrs) {
      const s = a.status.toLowerCase();
      if (s.includes("accept")) c.accepted += 1;
      else if (s.includes("supersed") || s.includes("deprecat"))
        c.superseded += 1;
      else if (s.includes("propos") || s.includes("draft")) c.proposed += 1;
      else c.other += 1;
    }
    return c;
  }, [adrs]);

  return (
    <section className="pane-spec" aria-labelledby="adr-heading">
      <div className="pane-head">
        <h2 id="adr-heading" className="sr-only">
          Architecture decision records
        </h2>
        <span className="tab on">ADRs</span>
        <span className="meta-right mono">
          {adrs.length} indexed · {counts.accepted} accepted ·{" "}
          {counts.superseded} superseded · {counts.proposed} proposed
        </span>
      </div>

      <div className="scroll adr-wrap">
        {adrs.length === 0 ? (
          <p className="field-note">
            No ADRs indexed — the extractor reads markdown files that declare a
            status line (e.g. <code>Status: Accepted</code>) outside the{" "}
            <code>000-template</code> file. Re-index after adding ADRs.
          </p>
        ) : (
          <div className="adr-split">
            <div className="adr-list">
              {adrs.map((a) => {
                const chip = statusChip(a.status);
                const active = selected?.adr_id === a.adr_id;
                return (
                  <button
                    key={a.adr_id + a.file_path}
                    type="button"
                    className={`adr-item${active ? " on" : ""}`}
                    onClick={() => setSelectedId(a.adr_id)}
                  >
                    <span className={`adr-chip mono ${chip.cls}`}>
                      {chip.label}
                    </span>
                    <span className="adr-item-title">{a.title}</span>
                    <span className="adr-item-meta mono">
                      {a.adr_id} · {a.file_path}:{a.line}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="adr-detail">
              {selected ? (
                <>
                  <div className="adr-detail-head">
                    <div className="adr-detail-title-row">
                      <span
                        className={`adr-chip mono ${statusChip(selected.status).cls}`}
                      >
                        {statusChip(selected.status).label}
                      </span>
                      <h3 className="adr-detail-title">{selected.title}</h3>
                    </div>
                    <div className="adr-detail-meta mono">
                      {selected.adr_id} · {selected.file_path}:
                      {selected.line}
                    </div>
                    {selected.status.toLowerCase().includes("supersed") ? (
                      <p className="field-note">
                        Status text mentions supersession — see the document
                        body for the successor reference.
                      </p>
                    ) : null}
                  </div>

                  {busy ? (
                    <p className="field-note">Loading document…</p>
                  ) : fileError ? (
                    <p className="field-note">
                      Could not load {selected.file_path}: {fileError}
                    </p>
                  ) : content ? (
                    <div className="adr-sections">
                      {sections.map((s, i) => (
                        <div key={i} className="adr-section">
                          <div className="adr-section-head mono">
                            {s.heading.toUpperCase()}
                          </div>
                          <pre className="adr-section-body">{s.body.trim()}</pre>
                        </div>
                      ))}
                    </div>
                  ) : null}

                  {mentions.length > 0 ? (
                    <div className="adr-section">
                      <div className="adr-section-head mono">
                        SPEC MENTIONS
                      </div>
                      {mentions.map((m, i) => (
                        <p key={i} className="adr-mention">
                          {m}
                        </p>
                      ))}
                    </div>
                  ) : null}

                  <p className="field-note">
                    Document body is fetched live from the index via{" "}
                    <code>GET /v1/repo/file</code> — the index stores id,
                    title, status, and citation only.
                  </p>
                </>
              ) : (
                <p className="field-note">Select an ADR.</p>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
