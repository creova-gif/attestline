"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  addArtifactLink,
  ApiError,
  createArtifact,
  deleteArtifact,
  listArtifacts,
  removeArtifactLink,
} from "@/lib/api";
import type {
  ArtifactKind,
  ArtifactView,
  EvidenceLinkKind,
} from "@/lib/types";

const KINDS: ArtifactKind[] = [
  "source",
  "insight",
  "opportunity",
  "requirement",
  "roadmap_item",
  "experiment",
  "release",
  "decision",
];

const LINK_KINDS: EvidenceLinkKind[] = [
  "artifact",
  "contract",
  "telemetry",
  "external",
];

const LINK_PLACEHOLDER: Record<EvidenceLinkKind, string> = {
  artifact: "REQ-9f3a2b",
  contract: "src/attestline/artifacts.py:42",
  telemetry: "billing_viewed",
  external: "https://…",
};

function verifiedCount(art: ArtifactView): number {
  return art.links.filter((l) => l.verified_at !== null).length;
}

export default function ArtifactsView({ repoRoot }: { repoRoot: string }) {
  const [artifacts, setArtifacts] = useState<ArtifactView[]>([]);
  const [kindFilter, setKindFilter] = useState<ArtifactKind | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unconfigured, setUnconfigured] = useState(false);
  const [unauthenticated, setUnauthenticated] = useState(false);

  const [newKind, setNewKind] = useState<ArtifactKind>("source");
  const [newTitle, setNewTitle] = useState("");
  const [newProduct, setNewProduct] = useState("");
  const [newBody, setNewBody] = useState("");

  const [linkKind, setLinkKind] = useState<EvidenceLinkKind>("contract");
  const [linkRef, setLinkRef] = useState("");
  const [linkNote, setLinkNote] = useState("");
  const [linkVerify, setLinkVerify] = useState(false);
  const [linkRepo, setLinkRepo] = useState("");

  const refresh = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const resp = await listArtifacts({});
      setArtifacts(resp.artifacts);
      setUnconfigured(false);
      setUnauthenticated(false);
    } catch (exc) {
      if (exc instanceof ApiError && exc.status === 404) {
        setUnconfigured(true);
      } else if (exc instanceof ApiError && exc.status === 401) {
        setUnauthenticated(true);
      } else {
        setError(exc instanceof Error ? exc.message : String(exc));
      }
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const filtered = useMemo(
    () =>
      kindFilter === null
        ? artifacts
        : artifacts.filter((a) => a.kind === kindFilter),
    [artifacts, kindFilter],
  );

  const selected = useMemo(
    () => artifacts.find((a) => a.artifact_id === selectedId) ?? null,
    [artifacts, selectedId],
  );

  const totals = useMemo(() => {
    let verified = 0;
    let inferred = 0;
    for (const a of artifacts) {
      for (const l of a.links) {
        if (l.verified_at) verified += 1;
        else inferred += 1;
      }
    }
    return { verified, inferred };
  }, [artifacts]);

  const create = useCallback(async () => {
    if (!newTitle.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await createArtifact({
        kind: newKind,
        title: newTitle.trim(),
        body: newBody,
        product: newProduct.trim(),
      });
      setNewTitle("");
      setNewBody("");
      await refresh();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [newKind, newTitle, newBody, newProduct, refresh]);

  const addLink = useCallback(async () => {
    if (!selected || !linkRef.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const needsRepo = linkKind === "contract" || linkKind === "telemetry";
      const updated = await addArtifactLink(selected.artifact_id, {
        kind: linkKind,
        ref: linkRef.trim(),
        note: linkNote,
        verify: linkVerify,
        repo_root:
          linkVerify && needsRepo
            ? (linkRepo.trim() || repoRoot)
            : undefined,
      });
      setArtifacts((prev) =>
        prev.map((a) =>
          a.artifact_id === updated.artifact_id ? updated : a,
        ),
      );
      setLinkRef("");
      setLinkNote("");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [selected, linkKind, linkRef, linkNote, linkVerify, linkRepo, repoRoot]);

  const unlink = useCallback(
    async (kind: EvidenceLinkKind, ref: string) => {
      if (!selected) return;
      setBusy(true);
      setError(null);
      try {
        const updated = await removeArtifactLink(
          selected.artifact_id,
          kind,
          ref,
        );
        setArtifacts((prev) =>
          prev.map((a) =>
            a.artifact_id === updated.artifact_id ? updated : a,
          ),
        );
      } catch (exc) {
        setError(exc instanceof Error ? exc.message : String(exc));
      } finally {
        setBusy(false);
      }
    },
    [selected],
  );

  const remove = useCallback(async () => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await deleteArtifact(selected.artifact_id);
      setSelectedId(null);
      await refresh();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [selected, refresh]);

  return (
    <section className="pane-spec" aria-labelledby="artifacts-heading">
      <div className="pane-head">
        <h2 id="artifacts-heading" className="sr-only">
          Artifacts
        </h2>
        <span className="tab on">Artifacts</span>
        <span className="meta-right">
          {artifacts.length} org-owned artifacts · {totals.verified} verified
          links · {totals.inferred} inferred
        </span>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        {unconfigured ? (
          <p className="empty-note">
            The artifact store is not configured on this deployment — set
            ATTESTLINE_ARTIFACT_STORE or an org backend to persist product
            artifacts.
          </p>
        ) : unauthenticated ? (
          <p className="empty-note">
            Sign in or set an org key (API access) to read this org&apos;s
            artifacts.
          </p>
        ) : (
          <>
            <div className="score-strip">
              <button
                type="button"
                className={`chip ${kindFilter === null ? "v" : "u"}`}
                onClick={() => setKindFilter(null)}
              >
                all ({artifacts.length})
              </button>
              {KINDS.map((k) => {
                const n = artifacts.filter((a) => a.kind === k).length;
                return (
                  <button
                    key={k}
                    type="button"
                    className={`chip ${kindFilter === k ? "v" : "u"}`}
                    onClick={() =>
                      setKindFilter(kindFilter === k ? null : k)
                    }
                  >
                    {k} ({n})
                  </button>
                );
              })}
            </div>

            <div className="form-row">
              <label className="rail-field">
                Kind
                <select
                  value={newKind}
                  onChange={(e) =>
                    setNewKind(e.target.value as ArtifactKind)
                  }
                >
                  {KINDS.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </label>
              <label className="rail-field">
                Title
                <input
                  type="text"
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="Rate limits on exports"
                />
              </label>
              <label className="rail-field">
                Product
                <input
                  type="text"
                  value={newProduct}
                  onChange={(e) => setNewProduct(e.target.value)}
                  placeholder="web"
                />
              </label>
              <button
                type="button"
                className="btn"
                disabled={busy || !newTitle.trim()}
                onClick={() => void create()}
              >
                Create
              </button>
            </div>
            <label className="rail-field">
              Body
              <textarea
                value={newBody}
                onChange={(e) => setNewBody(e.target.value)}
                placeholder="Optional detail — customer quote, hypothesis, acceptance criteria…"
                rows={2}
              />
            </label>

            {filtered.length === 0 ? (
              <p className="empty-note">
                {artifacts.length === 0
                  ? "No artifacts yet — capture a source, insight, or requirement above."
                  : `No ${kindFilter} artifacts.`}
              </p>
            ) : (
              filtered.map((art) => (
                <div
                  className={`req${selectedId === art.artifact_id ? " selected" : ""}`}
                  key={art.artifact_id}
                >
                  <button
                    type="button"
                    className="rid"
                    onClick={() =>
                      setSelectedId(
                        selectedId === art.artifact_id
                          ? null
                          : art.artifact_id,
                      )
                    }
                  >
                    {art.artifact_id} · {art.kind}
                    {art.links.length > 0
                      ? ` · ${verifiedCount(art)}/${art.links.length} links verified`
                      : ""}
                  </button>
                  <p>
                    {art.title}
                    {art.product ? (
                      <code className="cite dim">{art.product}</code>
                    ) : null}
                  </p>

                  {selectedId === art.artifact_id ? (
                    <div>
                      {art.body ? <p>{art.body}</p> : null}
                      {Object.keys(art.attrs).length > 0 ? (
                        <p className="field-note mono">
                          {JSON.stringify(art.attrs)}
                        </p>
                      ) : null}

                      {art.links.length > 0 ? (
                        <div>
                          {art.links.map((l) => (
                            <p key={`${l.kind}:${l.ref}`}>
                              <span
                                className={`chip ${l.verified_at ? "v" : "u"}`}
                              >
                                {l.verified_at ? "verified" : "inferred"}
                              </span>{" "}
                              <span className="rid">{l.kind}</span>{" "}
                              <code className="cite">{l.ref}</code>
                              {l.note ? (
                                <span className="field-note">
                                  {" "}
                                  {l.note}
                                </span>
                              ) : null}{" "}
                              <button
                                type="button"
                                className="btn ghost"
                                disabled={busy}
                                onClick={() => void unlink(l.kind, l.ref)}
                              >
                                unlink
                              </button>
                            </p>
                          ))}
                        </div>
                      ) : (
                        <p className="field-note">
                          No evidence links — link this artifact to another
                          artifact, a contract (path:line), a telemetry event,
                          or an external source.
                        </p>
                      )}

                      <div className="form-row">
                        <label className="rail-field">
                          Link kind
                          <select
                            value={linkKind}
                            onChange={(e) =>
                              setLinkKind(
                                e.target.value as EvidenceLinkKind,
                              )
                            }
                          >
                            {LINK_KINDS.map((k) => (
                              <option key={k} value={k}>
                                {k}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="rail-field">
                          Ref
                          <input
                            type="text"
                            value={linkRef}
                            onChange={(e) => setLinkRef(e.target.value)}
                            placeholder={LINK_PLACEHOLDER[linkKind]}
                          />
                        </label>
                        <label className="rail-field">
                          Note
                          <input
                            type="text"
                            value={linkNote}
                            onChange={(e) => setLinkNote(e.target.value)}
                          />
                        </label>
                        <label className="rail-field">
                          Verify
                          <input
                            type="checkbox"
                            checked={linkVerify}
                            onChange={(e) =>
                              setLinkVerify(e.target.checked)
                            }
                          />
                        </label>
                        {linkVerify &&
                        (linkKind === "contract" ||
                          linkKind === "telemetry") ? (
                          <label className="rail-field">
                            Repo root
                            <input
                              type="text"
                              value={linkRepo}
                              onChange={(e) => setLinkRepo(e.target.value)}
                              placeholder={repoRoot}
                            />
                          </label>
                        ) : null}
                        <button
                          type="button"
                          className="btn"
                          disabled={busy || !linkRef.trim()}
                          onClick={() => void addLink()}
                        >
                          Add link
                        </button>
                        <button
                          type="button"
                          className="btn ghost"
                          disabled={busy}
                          onClick={() => void remove()}
                        >
                          Delete artifact
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ))
            )}
          </>
        )}
      </div>
    </section>
  );
}
