"use client";

import { useMemo, useState } from "react";
import { federateRepos } from "@/lib/api";
import type {
  DriftFinding,
  FederateResponse,
  ModelContract,
} from "@/lib/types";

function parseRepos(text: string): Record<string, string> {
  const repos: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq <= 0) continue;
    const value = trimmed.slice(eq + 1).trim();
    if (!value) continue;
    repos[trimmed.slice(0, eq).trim()] = value;
  }
  return repos;
}

function aliasOf(filePath: string | null | undefined): string {
  return (filePath ?? "").split("/")[0] || "(root)";
}

function signature(fields: ModelContract["fields"]): string {
  return fields
    .map((f) => `${f.name}:${f.type_annotation}${f.required ? "" : "?"}`)
    .sort()
    .join("|");
}

/** Short stable fingerprint of a contract signature (djb2 → hex). */
function fingerprint(fields: ModelContract["fields"]): string {
  const s = signature(fields);
  let h = 5381;
  for (let i = 0; i < s.length; i++) {
    h = ((h << 5) + h + s.charCodeAt(i)) >>> 0;
  }
  return h.toString(16).padStart(8, "0").slice(0, 6);
}

type RowStatus = "same" | "changed" | "removed" | "added";

interface DiffRow {
  name: string;
  left: { type: string; required: boolean; line: number } | null;
  right: { type: string; required: boolean; line: number } | null;
  status: RowStatus;
  /** e.g. "str → int" or "optional → required" */
  change: string | null;
}

function diffModels(left: ModelContract, right: ModelContract): DiffRow[] {
  const lmap = new Map(left.fields.map((f) => [f.name, f]));
  const rmap = new Map(right.fields.map((f) => [f.name, f]));
  const names = new Set([...lmap.keys(), ...rmap.keys()]);
  const order: string[] = [];
  const seen = new Set<string>();
  for (const f of [...left.fields, ...right.fields]) {
    if (!seen.has(f.name)) {
      seen.add(f.name);
      order.push(f.name);
    }
  }
  for (const n of names) if (!seen.has(n)) order.push(n);

  return order.map((name) => {
    const l = lmap.get(name);
    const r = rmap.get(name);
    const lv = l ? { type: l.type_annotation, required: l.required, line: l.line } : null;
    const rv = r ? { type: r.type_annotation, required: r.required, line: r.line } : null;
    if (lv && rv) {
      const diffs: string[] = [];
      if (lv.type !== rv.type) diffs.push(`${lv.type} → ${rv.type}`);
      if (lv.required !== rv.required) {
        diffs.push(lv.required ? "required → optional" : "optional → required");
      }
      return {
        name,
        left: lv,
        right: rv,
        status: diffs.length ? "changed" : "same",
        change: diffs.length ? diffs.join(" · ") : null,
      };
    }
    return {
      name,
      left: lv,
      right: rv,
      status: lv ? "removed" : "added",
      change: null,
    };
  });
}

export default function ContractCompareView({
  prdMarkdown,
  prdPath,
  repoRoot,
  active = true,
}: {
  prdMarkdown: string;
  prdPath: string;
  repoRoot: string;
  active?: boolean;
}) {
  const [reposText, setReposText] = useState(
    `repo=${repoRoot || "."}\nother=`,
  );
  const [result, setResult] = useState<FederateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [leftAlias, setLeftAlias] = useState("");
  const [rightAlias, setRightAlias] = useState("");
  const [contractName, setContractName] = useState("");

  const repos = useMemo(() => parseRepos(reposText), [reposText]);
  const aliases = useMemo(() => Object.keys(repos).sort(), [repos]);

  // models bucketed by alias
  const modelsByAlias = useMemo(() => {
    const map = new Map<string, Map<string, ModelContract>>();
    if (!result) return map;
    for (const alias of aliases) map.set(alias, new Map());
    for (const model of result.repo_map.models) {
      const bucket = map.get(aliasOf(model.file_path));
      if (bucket) bucket.set(model.name, model);
    }
    return map;
  }, [result, aliases]);

  const contractNames = useMemo(() => {
    const names = new Set<string>();
    for (const bucket of modelsByAlias.values()) {
      for (const name of bucket.keys()) names.add(name);
    }
    return [...names].sort();
  }, [modelsByAlias]);

  const effectiveLeft = leftAlias || aliases[0] || "";
  const effectiveRight = rightAlias || aliases[1] || aliases[0] || "";

  const leftModel =
    contractName && effectiveLeft !== effectiveRight
      ? modelsByAlias.get(effectiveLeft)?.get(contractName) ?? null
      : null;
  const rightModel =
    contractName && effectiveLeft !== effectiveRight
      ? modelsByAlias.get(effectiveRight)?.get(contractName) ?? null
      : null;

  const rows = useMemo(
    () =>
      leftModel && rightModel
        ? diffModels(leftModel, rightModel)
        : leftModel
          ? leftModel.fields.map((f) => ({
              name: f.name,
              left: { type: f.type_annotation, required: f.required, line: f.line },
              right: null,
              status: "removed" as RowStatus,
              change: null,
            }))
          : rightModel
            ? rightModel.fields.map((f) => ({
                name: f.name,
                left: null,
                right: { type: f.type_annotation, required: f.required, line: f.line },
                status: "added" as RowStatus,
                change: null,
              }))
            : [],
    [leftModel, rightModel],
  );

  const counts = useMemo(() => {
    const c = { changed: 0, added: 0, removed: 0, same: 0 };
    for (const r of rows) c[r.status] += 1;
    return c;
  }, [rows]);

  // drift findings citing either side's contract file
  const citingFindings = useMemo(() => {
    if (!result?.drift_report) return [];
    const paths = [leftModel?.file_path, rightModel?.file_path].filter(
      (p): p is string => Boolean(p),
    );
    if (!paths.length) return [];
    return result.drift_report.findings.filter((f: DriftFinding) =>
      paths.some((p) => f.code_citation?.includes(p)),
    );
  }, [result, leftModel, rightModel]);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await federateRepos({
        repos,
        prd_markdown: prdMarkdown.trim() ? prdMarkdown : null,
        prd_path: prdPath,
      });
      setResult(res);
      const names = Object.keys(repos).sort();
      setLeftAlias(names[0] ?? "");
      setRightAlias(names[1] ?? names[0] ?? "");
      // pick first shared-or-any contract name
      const byAlias = new Map<string, Set<string>>();
      for (const m of res.repo_map.models) {
        const a = aliasOf(m.file_path);
        if (!byAlias.has(a)) byAlias.set(a, new Set());
        byAlias.get(a)!.add(m.name);
      }
      const all = new Set<string>();
      for (const s of byAlias.values()) for (const n of s) all.add(n);
      const shared = [...all].filter(
        (n) => (byAlias.get(names[0] ?? "")?.has(n) ?? false),
      );
      setContractName(shared[0] ?? [...all].sort()[0] ?? "");
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  };

  const hasBoth = Boolean(leftModel || rightModel);

  return (
    <section className="pane-spec" aria-labelledby="cmp-heading">
      <div className="pane-head">
        <h2 id="cmp-heading" className="sr-only">
          Contract comparison
        </h2>
        <span className="tab on">Contract compare</span>
        <span className="meta-right">{active ? "verify" : ""}</span>
      </div>

      <div className="scroll">
        <div className="cmp-wrap">
          <div className="cmp-eyebrow mono">Contract comparison</div>
          <div className="cmp-title">Diff a contract across sources</div>
          <div className="cmp-sub">
            Indexes two or more repositories, then diffs the same model
            field-by-field. Attestline tracks no git history — &quot;previous vs
            current&quot; is rendered as left source vs right source.
          </div>

          <div className="cmp-card">
            <div className="cmp-step-title">Sources</div>
            <label className="cmp-field">
              <span className="mono cmp-label">
                Repositories — one alias=path per line
              </span>
              <textarea
                value={reposText}
                onChange={(e) => {
                  setReposText(e.target.value);
                  setResult(null);
                }}
                rows={Math.min(6, Math.max(2, reposText.split("\n").length))}
                placeholder={"api=./backend\nweb=./frontend"}
                spellCheck={false}
              />
            </label>
            <div className="cmp-actions">
              <button
                type="button"
                className="btn"
                disabled={busy || Object.keys(repos).length === 0}
                onClick={() => void run()}
              >
                {busy ? "Indexing…" : result ? "Re-compare" : "Compare"}
              </button>
              {result ? (
                <span className="field-note">
                  {result.repo_map.models.length} models ·{" "}
                  {result.repo_map.routes.length} routes indexed
                </span>
              ) : null}
            </div>
            {error ? (
              <p className="error-banner" role="alert">
                {error}
              </p>
            ) : null}
          </div>

          {result ? (
            <>
              <div className="cmp-card">
                <div className="cmp-step-title">Selection</div>
                <div className="cmp-pickers">
                  <label className="cmp-field">
                    <span className="mono cmp-label">Left source</span>
                    <select
                      value={effectiveLeft}
                      onChange={(e) => setLeftAlias(e.target.value)}
                    >
                      {aliases.map((a) => (
                        <option key={a} value={a}>
                          {a}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="cmp-field">
                    <span className="mono cmp-label">Right source</span>
                    <select
                      value={effectiveRight}
                      onChange={(e) => setRightAlias(e.target.value)}
                    >
                      {aliases.map((a) => (
                        <option key={a} value={a}>
                          {a}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="cmp-field">
                    <span className="mono cmp-label">Contract</span>
                    <select
                      value={contractName}
                      onChange={(e) => setContractName(e.target.value)}
                    >
                      {contractNames.map((n) => (
                        <option key={n} value={n}>
                          {n}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </div>

              {hasBoth ? (
                <>
                  <div className="cmp-headrow">
                    <div className="cmp-headline">
                      <span className="cmp-contract">{contractName}</span>
                      <span className="cmp-arrow mono">
                        {effectiveLeft} → {effectiveRight}
                      </span>
                    </div>
                    <div className="cmp-sub mono">
                      {leftModel
                        ? `${leftModel.file_path}:${leftModel.line}`
                        : "— absent —"}
                      {" · "}
                      {rightModel
                        ? `${rightModel.file_path}:${rightModel.line}`
                        : "— absent —"}
                    </div>
                    <div className="cmp-chips">
                      {counts.changed ? (
                        <span className="cmp-chip warn mono">
                          Δ {counts.changed} CHANGED
                        </span>
                      ) : null}
                      {counts.added ? (
                        <span className="cmp-chip ok mono">
                          + {counts.added} ADDED
                        </span>
                      ) : null}
                      {counts.removed ? (
                        <span className="cmp-chip bad mono">
                          − {counts.removed} REMOVED
                        </span>
                      ) : null}
                      {!leftModel ? (
                        <span className="cmp-chip bad mono">
                          × ABSENT IN {effectiveLeft.toUpperCase()}
                        </span>
                      ) : null}
                      {!rightModel ? (
                        <span className="cmp-chip ok mono">
                          + ONLY IN {effectiveRight.toUpperCase()}
                        </span>
                      ) : null}
                    </div>
                  </div>

                  {citingFindings.length ? (
                    <div className="cmp-impact">
                      <span className="cmp-impact-tag mono">Δ IMPACT</span>
                      <span>
                        {citingFindings.length} drift finding
                        {citingFindings.length === 1 ? "" : "s"} cite files in
                        this comparison
                      </span>
                    </div>
                  ) : null}

                  <div className="cmp-diff">
                    <div className="cmp-diff-head">
                      <div className="cmp-col-head">
                        <span className="mono">{effectiveLeft}</span>
                        <span className="cmp-head-note">· source A</span>
                      </div>
                      <div className="cmp-col-head">
                        <span className="mono cmp-head-right">
                          {effectiveRight}
                        </span>
                        <span className="cmp-head-note">· source B</span>
                      </div>
                    </div>
                    {rows.map((row) => (
                      <div key={row.name} className="cmp-diff-row">
                        <div
                          className={`cmp-cell${row.status === "removed" ? " bad" : row.status === "changed" ? " warn" : ""}`}
                        >
                          <span className="cmp-ln mono">
                            {row.left ? row.left.line : "·"}
                          </span>
                          {row.left ? (
                            <span
                              className={`cmp-field-name mono${row.status === "removed" ? " strike" : ""}`}
                            >
                              {row.name}: {row.left.type}
                              {row.left.required ? "" : "?"}
                            </span>
                          ) : (
                            <span className="cmp-absent mono">
                              not present
                            </span>
                          )}
                          <span className="cmp-spacer" />
                          {row.status === "removed" ? (
                            <span className="cmp-tag mono">− removed</span>
                          ) : row.status === "changed" ? (
                            <span className="cmp-tag mono">Δ {row.change}</span>
                          ) : null}
                        </div>
                        <div
                          className={`cmp-cell${row.status === "added" ? " ok" : row.status === "changed" ? " warn" : ""}`}
                        >
                          <span className="cmp-ln mono">
                            {row.right ? row.right.line : "·"}
                          </span>
                          {row.right ? (
                            <span className="cmp-field-name mono">
                              {row.name}: {row.right.type}
                              {row.right.required ? "" : "?"}
                            </span>
                          ) : (
                            <span className="cmp-absent mono">
                              not present
                            </span>
                          )}
                          <span className="cmp-spacer" />
                          {row.status === "added" ? (
                            <span className="cmp-tag mono">+ added</span>
                          ) : row.status === "changed" ? (
                            <span className="cmp-tag mono">Δ {row.change}</span>
                          ) : null}
                        </div>
                      </div>
                    ))}
                    <div className="cmp-diff-foot">
                      <span className="mono">
                        ▸ {counts.same} unchanged field
                        {counts.same === 1 ? "" : "s"}
                      </span>
                      <span className="cmp-spacer" />
                      <span className="cmp-fp mono">
                        sig {leftModel ? fingerprint(leftModel.fields) : "—"} →{" "}
                        {rightModel ? fingerprint(rightModel.fields) : "—"}
                      </span>
                    </div>
                  </div>

                  <div className="cmp-card">
                    <div className="cmp-panel-head">
                      <span className="mono cmp-panel-title">
                        Findings citing these contracts
                      </span>
                      <span className="mono cmp-panel-count">
                        {citingFindings.length}
                      </span>
                    </div>
                    {citingFindings.length === 0 ? (
                      <p className="field-note">
                        {result.drift_report
                          ? "No drift findings cite either contract's files."
                          : "No drift report — run an audit to populate findings."}
                      </p>
                    ) : (
                      citingFindings.slice(0, 12).map((f, i) => (
                        <div key={i} className="cmp-finding">
                          <span
                            className={`cmp-sev mono ${f.severity === "critical" || f.severity === "high" ? "bad" : f.severity === "medium" ? "warn" : ""}`}
                          >
                            {f.severity.toUpperCase()}
                          </span>
                          <span className="cmp-finding-ref mono">
                            {f.spec_reference}
                          </span>
                          <span className="cmp-finding-msg">{f.message}</span>
                        </div>
                      ))
                    )}
                  </div>
                </>
              ) : (
                <p className="field-note">
                  {contractName
                    ? `“${contractName}” is not a model contract in the selected sources — pick another contract or add repositories.`
                    : "Pick a contract to diff."}
                </p>
              )}
            </>
          ) : (
            <p className="field-note">
              Add repositories above (alias=path per line), then Compare.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
