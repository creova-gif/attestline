"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { createArtifact, getRepoFile } from "@/lib/api";

interface ParsedRequirement {
  id: string;
  section: string;
  text: string;
  line: number;
  citations: string[];
}

const PATH_CITE = /[\w./-]+\.[a-z]+(?::\d+)?/i;
const MAX_PREVIEW = 5;

/** Same extraction the Requirements view uses: bullets under headings. */
function parseRequirements(markdown: string): ParsedRequirement[] {
  const reqs: ParsedRequirement[] = [];
  let section = "General";
  let seq = 0;
  const lines = markdown.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    const heading = /^#{2,6}\s+(.+)/.exec(line);
    if (heading) {
      section = heading[1].trim();
      continue;
    }
    const bullet = /^[-*]\s+(.+)/.exec(line);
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
      line: i + 1,
      citations,
    });
  }
  return reqs;
}

export default function PrdImportView({
  repoRoot,
  prdPath,
  active = true,
  onOpenArtifacts,
}: {
  repoRoot: string;
  prdPath: string;
  active?: boolean;
  onOpenArtifacts?: () => void;
}) {
  const [markdown, setMarkdown] = useState("");
  const [source, setSource] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [imported, setImported] = useState<number | null>(null);
  const [importedIds, setImportedIds] = useState<Set<string>>(new Set());
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const pending = sessionStorage.getItem("attestline:prd-import-markdown");
    if (pending) {
      sessionStorage.removeItem("attestline:prd-import-markdown");
      setMarkdown(pending);
      setSource("sample spec");
    }
  }, []);

  const requirements = useMemo(() => parseRequirements(markdown), [markdown]);
  const preview = requirements.slice(0, MAX_PREVIEW);
  const remainder = requirements.length - preview.length;
  const remaining = requirements.filter((r) => !importedIds.has(r.id)).length;

  const setSpec = (text: string, label: string) => {
    setMarkdown(text);
    setSource(label);
    setImported(null);
    setImportedIds(new Set());
    setError(null);
    setNote(null);
  };

  const loadRepoSpec = async () => {
    setBusy("repo");
    setError(null);
    try {
      const file = await getRepoFile({ repo_root: repoRoot, path: prdPath });
      setSpec(file.content, `repo:${file.path}`);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(null);
    }
  };

  const onFile = (file: File | undefined) => {
    if (!file) return;
    setBusy("file");
    setError(null);
    const reader = new FileReader();
    reader.onload = () => {
      setSpec(String(reader.result ?? ""), `file:${file.name}`);
      setBusy(null);
    };
    reader.onerror = () => {
      setError("Could not read that file.");
      setBusy(null);
    };
    reader.readAsText(file);
  };

  const doImport = async () => {
    const pending = requirements.filter((r) => !importedIds.has(r.id));
    if (!pending.length) {
      setError("All parsed requirements are already imported.");
      return;
    }
    setBusy("import");
    setError(null);
    setNote(null);
    let created = 0;
    const done = new Set(importedIds);
    try {
      for (const req of pending) {
        await createArtifact({
          kind: "requirement",
          title: req.text.length > 480 ? `${req.text.slice(0, 477)}…` : req.text,
          body: `Section: ${req.section}\nSource line: ${req.line}${source ? `\nImported from: ${source}` : ""}${req.citations.length ? `\nCitations: ${req.citations.join(", ")}` : ""}`,
          attrs: {
            import_source: source ?? "paste",
            spec_line: req.line,
            section: req.section,
            citations: req.citations,
          },
        });
        created += 1;
        done.add(req.id);
      }
      setImportedIds(done);
      setImported((prev) => (prev ?? 0) + created);
      setNote(
        `${created} requirement artifact${created === 1 ? "" : "s"} created — they now appear under Artifacts and can take evidence links.`,
      );
    } catch (exc) {
      setImportedIds(done);
      setImported((prev) => (prev ?? 0) + created);
      setError(
        `${exc instanceof Error ? exc.message : String(exc)} — imported ${created} of ${pending.length} before stopping.`,
      );
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="pane-spec" aria-labelledby="prdimp-heading">
      <div className="pane-head">
        <h2 id="prdimp-heading" className="sr-only">
          Import PRD
        </h2>
        <span className="tab on">Import PRD</span>
        <span className="meta-right">{active ? "setup" : ""}</span>
      </div>

      <div className="scroll prdimp-wrap">
        <div className="prdimp-steps mono">
          <span className="prdimp-step done">✓ Connect repo</span>
          <span className="prdimp-step active">2 · Import PRD</span>
          <span className="prdimp-step">3 · First audit</span>
        </div>

        <div className="prdimp-title">Import PRD</div>
        <div className="prdimp-sub">
          Point attestline at your product spec — requirements become
          verifiable, linkable artifacts in the org workspace.
        </div>

        <div className="prdimp-sources">
          <div className="prdimp-card">
            <div className="prdimp-card-head">
              <span className="prdimp-card-title">Paste markdown</span>
              <span className="mono prdimp-kbd">⌘V</span>
            </div>
            <textarea
              className="prdimp-textarea"
              value={markdown}
              onChange={(e) => {
                setMarkdown(e.target.value);
                setSource("paste");
                setImported(null);
                setError(null);
                setNote(null);
              }}
              placeholder={"## Requirements\n\n- REQ example — spec parser → requirement graph `src/parser.py:12`\n- incremental re-index on file save"}
              spellCheck={false}
            />
          </div>

          <div
            className="prdimp-card prdimp-card-actions"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              onFile(e.dataTransfer.files?.[0]);
            }}
          >
            <button
              type="button"
              className="btn prdimp-source-btn"
              disabled={busy !== null}
              onClick={() => fileRef.current?.click()}
            >
              {busy === "file" ? "Reading…" : "Upload .md"}
            </button>
            <input
              ref={fileRef}
              type="file"
              accept=".md,.markdown,.txt"
              hidden
              onChange={(e) => {
                onFile(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <div className="prdimp-source-hint">
              drop .md here · or <span className="prdimp-link">browse files</span>
            </div>

            <button
              type="button"
              className="btn prdimp-source-btn"
              disabled={busy !== null || !prdPath}
              onClick={() => void loadRepoSpec()}
            >
              {busy === "repo" ? "Loading…" : "Select repo spec"}
            </button>
            <div className="prdimp-source-hint">
              {prdPath ? (
                <>
                  <span className="prdimp-detected mono">✓ DETECTED</span>{" "}
                  {prdPath}
                </>
              ) : (
                "no spec path set in the rail"
              )}
            </div>
          </div>
        </div>

        <div className="prdimp-card">
          <div className="prdimp-card-head">
            <span className="prdimp-card-title mono">
              LIVE PREVIEW · PARSED
            </span>
            <span
              className={`mono ${requirements.length ? "prdimp-ok" : "prdimp-dim"}`}
            >
              {markdown.trim()
                ? requirements.length
                  ? `✓ ${requirements.length} requirement${requirements.length === 1 ? "" : "s"} detected`
                  : "0 requirements — needs bullets under headings"
                : "paste or load a spec to preview"}
            </span>
          </div>
          {preview.map((req) => (
            <div key={req.id} className="prdimp-req">
              <span className="mono prdimp-req-id">{req.id}</span>
              <span className="prdimp-req-text" title={req.section}>
                {req.text}
              </span>
              <span className="mono prdimp-req-cite">
                {(source?.startsWith("repo:") ? source.slice(5) : prdPath) ||
                  "spec"}
                :{req.line}
              </span>
            </div>
          ))}
          {remainder > 0 ? (
            <div className="prdimp-more mono">
              + {remainder} more · REQ ids auto-assigned in document order
            </div>
          ) : null}
        </div>

        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}
        {note ? <p className="field-note">{note}</p> : null}

        <div className="prdimp-footer">
          <button
            type="button"
            className="btn prdimp-primary"
            disabled={busy !== null || !remaining}
            onClick={() => void doImport()}
          >
            {busy === "import"
              ? "Importing…"
              : remaining === requirements.length
                ? "Import & continue →"
                : `Import ${remaining} remaining →`}
          </button>
          {imported !== null && imported > 0 && onOpenArtifacts ? (
            <button
              type="button"
              className="int-link"
              onClick={onOpenArtifacts}
            >
              View artifacts →
            </button>
          ) : null}
          <button
            type="button"
            className="int-link"
            onClick={() => {
              setMarkdown("");
              setSource(null);
              setImported(null);
              setError(null);
              setNote("Empty spec — audits will report every repo contract as out of scope.");
            }}
          >
            Skip — use empty spec
          </button>
          <span className="prdimp-note mono">
            artifacts require an org key · nothing leaves this workspace
          </span>
        </div>

        <div className="prdimp-card prdimp-next">
          <div className="prdimp-card-title mono">WHAT HAPPENS NEXT</div>
          <div className="prdimp-steps-row">
            <div className="prdimp-next-step">
              <span className="mono prdimp-next-num">01</span>
              <div>
                <div className="prdimp-next-name">Index</div>
                <div className="prdimp-next-desc">
                  attestline index — builds the REQ ↔ code graph locally
                </div>
              </div>
            </div>
            <div className="prdimp-next-step">
              <span className="mono prdimp-next-num">02</span>
              <div>
                <div className="prdimp-next-name">Audit</div>
                <div className="prdimp-next-desc">
                  drift audit — verifies citations + coverage, deterministic
                </div>
              </div>
            </div>
            <div className="prdimp-next-step">
              <span className="mono prdimp-next-num">03</span>
              <div>
                <div className="prdimp-next-name">Findings</div>
                <div className="prdimp-next-desc">
                  drift + blocking findings land in the evidence inspector
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
