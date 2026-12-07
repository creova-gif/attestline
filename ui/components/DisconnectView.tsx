"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  getAuditLog,
  getOrgMe,
  removeOrgRoot,
} from "@/lib/api";
import type { OrgView, RepoMap } from "@/lib/types";

const CONFIRM_WORD = "ATTESTLINE";

function download(filename: string, content: string, mime: string) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function DisconnectView({
  active = true,
  prdMarkdown,
  repoMap,
}: {
  active?: boolean;
  prdMarkdown: string;
  repoMap: RepoMap | null;
}) {
  const [org, setOrg] = useState<OrgView | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [disconnected, setDisconnected] = useState<string | null>(null);
  const [exportNote, setExportNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const o = await getOrgMe();
      setOrg(o);
      setSelected((prev) =>
        prev && o.workspace_roots.includes(prev)
          ? prev
          : (o.workspace_roots[0] ?? null),
      );
      setLoadError(null);
    } catch (exc) {
      setLoadError(exc instanceof Error ? exc.message : String(exc));
    }
  }, []);

  useEffect(() => {
    if (active) void load();
  }, [active, load]);

  const confirmed =
    confirmText.trim().toUpperCase() === CONFIRM_WORD && selected !== null;

  const contractCount = repoMap
    ? repoMap.models.length +
      repoMap.routes.length +
      repoMap.telemetry.length +
      repoMap.adrs.length
    : null;

  const doDisconnect = async () => {
    if (!org || !selected || !confirmed) return;
    setBusy(true);
    setError(null);
    try {
      const updated = await removeOrgRoot({
        org_id: org.org_id,
        root: selected,
      });
      setOrg(updated);
      setDisconnected(selected);
      setSelected(updated.workspace_roots[0] ?? null);
      setConfirmText("");
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 403) {
        setError(
          "Disconnecting requires the org's admin key (or the deployment admin) — member keys can't remove workspace roots.",
        );
      } else {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      setBusy(false);
    }
  };

  const exportAuditHistory = async () => {
    setExportNote(null);
    try {
      const res = await getAuditLog({ limit: 1000 });
      download(
        `attestline-audit-history-${new Date().toISOString().slice(0, 10)}.json`,
        JSON.stringify(res.events, null, 2),
        "application/json",
      );
      setExportNote(`Exported ${res.events.length} audit events.`);
    } catch (exc) {
      setExportNote(
        `Audit export failed: ${exc instanceof Error ? exc.message : String(exc)}`,
      );
    }
  };

  const exportSpec = () => {
    if (!prdMarkdown.trim()) {
      setExportNote("No spec markdown loaded — nothing to export.");
      return;
    }
    download("PROJECT_SPEC.md", prdMarkdown, "text/markdown");
    setExportNote("Specification exported.");
  };

  return (
    <section className="pane-spec" aria-labelledby="disc-heading">
      <div className="pane-head">
        <h2 id="disc-heading" className="sr-only">
          Disconnect repository
        </h2>
        <span className="tab on">Disconnect</span>
        <span className="meta-right">{active ? "organization" : ""}</span>
      </div>

      <div className="scroll disc-wrap">
        <div className="disc-stage">
          <div className="disc-card">
            <div className="disc-card-head">
              <span className="disc-warn mono">⚠ DESTRUCTIVE ACTION</span>
              <span className="disc-card-title">
                Disconnect repository?
              </span>
              <span className="disc-card-sub">
                Removes this repository&apos;s workspace root for the org —
                audits, check runs, and citation checks against it stop
                immediately. The GitHub App installation itself is managed on
                github.com; this revokes Attestline&apos;s access.
              </span>
            </div>

            {loadError ? (
              <p className="error-banner" role="alert">
                Could not load org: {loadError}
              </p>
            ) : org === null ? (
              <p className="field-note">Loading org…</p>
            ) : org.workspace_roots.length === 0 ? (
              <p className="field-note">
                No workspace roots configured for this org — nothing to
                disconnect.
              </p>
            ) : (
              <>
                <div className="disc-roots">
                  {org.workspace_roots.map((root) => (
                    <label
                      key={root}
                      className={`disc-root${selected === root ? " on" : ""}`}
                    >
                      <input
                        type="radio"
                        name="disc-root"
                        checked={selected === root}
                        onChange={() => {
                          setSelected(root);
                          setConfirmText("");
                          setError(null);
                        }}
                      />
                      <span className="mono">{root}</span>
                      {selected === root ? (
                        <span className="disc-root-meta mono">
                          {contractCount !== null
                            ? `${contractCount} contracts · `
                            : ""}
                          {repoMap
                            ? `${repoMap.indexed_files.length} files indexed`
                            : "index not loaded"}
                        </span>
                      ) : null}
                    </label>
                  ))}
                </div>

                <div className="disc-section">
                  <span className="mono disc-label">WHAT HAPPENS</span>
                  <div className="disc-line">
                    <span className="disc-x mono">×</span>
                    <span>
                      Workspace root removed — repo-touching API calls for this
                      org return 403 until re-added
                    </span>
                  </div>
                  <div className="disc-line">
                    <span className="disc-x mono">×</span>
                    <span>
                      Cached index purged for this root — the next index run
                      rebuilds from scratch
                    </span>
                  </div>
                  <div className="disc-line">
                    <span className="disc-x mono">×</span>
                    <span>
                      Drift audits, PR check-runs, and citation verification
                      against this repo stop
                    </span>
                  </div>
                  <div className="disc-line">
                    <span className="disc-keep mono">✓</span>
                    <span>
                      Artifact and audit history are retained — evidence links
                      go stale on next freshness check, they aren&apos;t
                      deleted
                    </span>
                  </div>
                </div>

                <div className="disc-section disc-exports">
                  <span className="mono disc-label">BEFORE YOU DISCONNECT</span>
                  <div className="disc-export-row">
                    <button
                      type="button"
                      className="int-link"
                      onClick={() => void exportAuditHistory()}
                    >
                      ⇩ Export audit history (.json)
                    </button>
                    <button
                      type="button"
                      className="int-link"
                      onClick={exportSpec}
                    >
                      ⇩ Export specification (.md)
                    </button>
                  </div>
                  {exportNote ? (
                    <p className="field-note">{exportNote}</p>
                  ) : null}
                </div>

                <div className="disc-section">
                  <span className="mono disc-label">
                    TYPE {CONFIRM_WORD} TO CONFIRM
                  </span>
                  <input
                    className="disc-confirm mono"
                    type="text"
                    value={confirmText}
                    onChange={(e) => setConfirmText(e.target.value)}
                    placeholder={CONFIRM_WORD}
                    autoComplete="off"
                    spellCheck={false}
                  />
                  <span className="disc-progress">
                    {confirmText.trim().length} of {CONFIRM_WORD.length}{" "}
                    characters
                    {confirmed ? " — ready" : " — keep typing to enable disconnect"}
                  </span>
                </div>

                {error ? (
                  <p className="error-banner" role="alert">
                    {error}
                  </p>
                ) : null}

                <div className="disc-actions">
                  <button
                    type="button"
                    className="btn ghost"
                    disabled={busy}
                    onClick={() => {
                      setSelected(null);
                      setConfirmText("");
                      setError(null);
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="btn disc-danger"
                    disabled={!confirmed || busy}
                    onClick={() => void doDisconnect()}
                  >
                    {busy
                      ? "Disconnecting…"
                      : `Disconnect ${selected ?? "repository"}`}
                  </button>
                </div>
              </>
            )}
          </div>

          {disconnected ? (
            <div className="disc-card disc-after">
              <span className="mono disc-label">AFTER DISCONNECT</span>
              <div className="disc-after-title">
                <span className="mono">{disconnected}</span> disconnected
              </div>
              <p className="field-note">
                Re-verify on reconnect — re-adding the root under API access
                restores access; the index rebuilds on the next index run, and
                prior evidence links re-verify through the freshness check
                before they count toward alignment again. The disconnect is
                recorded in the audit log as{" "}
                <span className="mono">repo_disconnected</span>.
              </p>
              <button
                type="button"
                className="int-link"
                onClick={() => setDisconnected(null)}
              >
                Dismiss
              </button>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
