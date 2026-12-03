"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  createArtifact,
  getDecisions,
  supersedeDecision,
} from "@/lib/api";
import type {
  DecisionEntry,
  DecisionLogResponse,
  DecisionStatus,
} from "@/lib/types";

const STATUS_META: Record<DecisionStatus, { cls: string; label: string }> = {
  accepted: { cls: "dec-chip ok", label: "ACCEPTED" },
  proposed: { cls: "dec-chip warn", label: "PROPOSED" },
  superseded: { cls: "dec-chip dim", label: "SUPERSEDED" },
  deprecated: { cls: "dec-chip dim", label: "DEPRECATED" },
};

function DecisionCard({
  entry,
  all,
  onSuperseded,
}: {
  entry: DecisionEntry;
  all: DecisionEntry[];
  onSuperseded: () => void;
}) {
  const meta = STATUS_META[entry.status];
  const [picking, setPicking] = useState(false);
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const candidates = all.filter(
    (d) =>
      d.artifact_id !== entry.artifact_id &&
      d.status !== "superseded" &&
      d.status !== "deprecated",
  );

  const doSupersede = async () => {
    if (!target) return;
    setBusy(true);
    setErr(null);
    try {
      await supersedeDecision({
        artifact_id: entry.artifact_id,
        superseded_by: target,
      });
      setPicking(false);
      setTarget("");
      onSuperseded();
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={`dec-card ${entry.status}`}>
      <div className="dec-card-head">
        <span className={meta.cls}>{meta.label}</span>
        <span className="dec-id mono">{entry.artifact_id}</span>
        {entry.product ? (
          <span className="dec-product mono">{entry.product}</span>
        ) : null}
        {entry.decided_at ? (
          <span className="dec-date mono">{entry.decided_at.slice(0, 10)}</span>
        ) : null}
      </div>
      <div className="dec-title">{entry.title}</div>
      <div className="dec-meta mono">
        {entry.link_count} evidence link{entry.link_count === 1 ? "" : "s"}
        {entry.verified_links > 0
          ? ` · ${entry.verified_links} verified`
          : ""}
        {entry.supersedes.length > 0
          ? ` · supersedes ${entry.supersedes.join(", ")}`
          : ""}
        {entry.superseded_by ? ` · → ${entry.superseded_by}` : ""}
      </div>
      {entry.status !== "superseded" && entry.status !== "deprecated" ? (
        <div className="dec-actions">
          {picking ? (
            <span className="dec-supersede-row">
              <select
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                className="dec-select"
                aria-label="Superseding decision"
              >
                <option value="">choose successor…</option>
                {candidates.map((c) => (
                  <option key={c.artifact_id} value={c.artifact_id}>
                    {c.artifact_id} — {c.title}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn-ghost"
                disabled={!target || busy}
                onClick={() => void doSupersede()}
              >
                {busy ? "…" : "Confirm supersede"}
              </button>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => {
                  setPicking(false);
                  setTarget("");
                  setErr(null);
                }}
              >
                Cancel
              </button>
            </span>
          ) : (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => setPicking(true)}
            >
              Supersede →
            </button>
          )}
        </div>
      ) : null}
      {err ? <div className="dec-error">{err}</div> : null}
    </div>
  );
}

export default function DecisionsView({ onOpenArtifacts }: { onOpenArtifacts: () => void }) {
  const [log, setLog] = useState<DecisionLogResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [product, setProduct] = useState("");
  const [status, setStatus] = useState<"proposed" | "accepted">("accepted");
  const [formErr, setFormErr] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setLog(await getDecisions());
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const create = async () => {
    if (!title.trim()) return;
    setBusy(true);
    setFormErr(null);
    try {
      await createArtifact({
        kind: "decision",
        title: title.trim(),
        body: body.trim(),
        product: product.trim(),
        attrs: {
          status,
          decided_at: new Date().toISOString().slice(0, 10),
        },
      });
      setTitle("");
      setBody("");
      setProduct("");
      await refresh();
    } catch (e) {
      setFormErr(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const counts = log?.counts ?? {};

  return (
    <section className="pane-spec" aria-labelledby="dec-heading">
      <div className="pane-head">
        <div>
          <h2 id="dec-heading" className="sr-only">
            Decision memory
          </h2>
          <div className="ver-eyebrow mono">Decision memory · moat phase 3</div>
          <div className="ver-title">What the org decided, and why it changed</div>
          <div className="ver-sub">
            Persistent decision records with lifecycle — proposed → accepted →
            superseded/deprecated — and supersession recorded as graph data,
            not a side channel.
          </div>
        </div>
        <button type="button" className="btn-ghost" onClick={onOpenArtifacts}>
          All artifacts →
        </button>
      </div>

      {error ? <div className="ver-error">{error}</div> : null}

      {log ? (
        <>
          <div className="ver-stats">
            <div className="ver-stat">
              <span className="ver-stat-n">{log.entries.length}</span>
              <span className="ver-stat-l mono">DECISIONS</span>
            </div>
            <div className="ver-stat ok">
              <span className="ver-stat-n">{counts.accepted ?? 0}</span>
              <span className="ver-stat-l mono">CURRENT</span>
            </div>
            <div className="ver-stat dim">
              <span className="ver-stat-n">{counts.proposed ?? 0}</span>
              <span className="ver-stat-l mono">PROPOSED</span>
            </div>
            <div className="ver-stat dim">
              <span className="ver-stat-n">
                {(counts.superseded ?? 0) + (counts.deprecated ?? 0)}
              </span>
              <span className="ver-stat-l mono">HISTORICAL</span>
            </div>
          </div>

          <div className="dec-new">
            <div className="dec-new-title mono">RECORD A DECISION</div>
            <input
              className="dec-input"
              placeholder="Decision title — e.g. Use Postgres for order storage"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <textarea
              className="dec-input dec-textarea"
              placeholder="Context, rationale, consequences… (markdown ok)"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={3}
            />
            <div className="dec-new-row">
              <input
                className="dec-input dec-product-input"
                placeholder="product (optional)"
                value={product}
                onChange={(e) => setProduct(e.target.value)}
              />
              <select
                className="dec-select"
                value={status}
                onChange={(e) =>
                  setStatus(e.target.value as "proposed" | "accepted")
                }
                aria-label="Initial status"
              >
                <option value="accepted">accepted — binding now</option>
                <option value="proposed">proposed — under discussion</option>
              </select>
              <button
                type="button"
                className="btn-primary"
                disabled={!title.trim() || busy}
                onClick={() => void create()}
              >
                {busy ? "Saving…" : "Record decision"}
              </button>
            </div>
            {formErr ? <div className="dec-error">{formErr}</div> : null}
          </div>

          <div className="dec-section mono">CURRENT</div>
          {log.current.length === 0 ? (
            <div className="ver-empty">
              No current decisions — record one above, or supersede an existing
              decision to build the chain.
            </div>
          ) : (
            <div className="dec-list">
              {log.current.map((d) => (
                <DecisionCard
                  key={d.artifact_id}
                  entry={d}
                  all={log.entries}
                  onSuperseded={() => void refresh()}
                />
              ))}
            </div>
          )}

          {log.historical.length > 0 ? (
            <>
              <div className="dec-section mono">HISTORY</div>
              <div className="dec-list dimmed">
                {log.historical.map((d) => (
                  <DecisionCard
                    key={d.artifact_id}
                    entry={d}
                    all={log.entries}
                    onSuperseded={() => void refresh()}
                  />
                ))}
              </div>
            </>
          ) : null}

          <div className="ver-foot mono">
            Memory lives in the org artifact store (decision artifacts,
            kind=decision). Supersession is atomic-ish: old → superseded with
            a pointer to its successor, successor auto-accepted when proposed,
            the edge recorded as an artifact evidence link, cycles rejected,
            and the transition audit-logged. Retrieval for agents is the
            standard /v1/artifacts API — no separate decision endpoint needed.
          </div>
        </>
      ) : (
        <div className="ver-idle">
          <p>
            Organizational decision memory: durable, org-owned records of what
            was decided, its status, and what replaced it — with source
            attribution via evidence links.
          </p>
          <p className="ver-idle-note mono">
            Requires an org credential — decisions are org-scoped artifacts.
          </p>
        </div>
      )}
    </section>
  );
}
