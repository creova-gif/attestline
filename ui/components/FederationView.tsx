"use client";

import { useCallback, useMemo, useState } from "react";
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
    repos[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim();
  }
  return repos;
}

function aliasOf(filePath: string | null | undefined): string {
  return (filePath ?? "").split("/")[0] || "(root)";
}

interface ModelCell {
  model: ModelContract;
  /** field name → type_annotation for cross-repo comparison */
  signature: Map<string, string>;
  /** conflicting field descriptions vs other repos, e.g. "severity: str vs int" */
  conflicts: string[];
  status: "aligned" | "conflict";
}

interface MatrixRow {
  name: string;
  /** alias → cell (absent aliases omitted) */
  cells: Map<string, ModelCell>;
}

interface FieldConflict {
  modelName: string;
  field: string;
  /** alias → "type @ citation" */
  variants: { alias: string; type: string; citation: string }[];
}

function buildMatrix(
  models: ModelContract[],
  aliases: string[],
): { rows: MatrixRow[]; conflicts: FieldConflict[] } {
  // alias → model name → contract
  const byAlias = new Map<string, Map<string, ModelContract>>();
  for (const alias of aliases) byAlias.set(alias, new Map());
  for (const model of models) {
    const alias = aliasOf(model.file_path);
    const bucket = byAlias.get(alias);
    if (bucket) bucket.set(model.name, model);
  }

  // shared names: present in ≥2 aliases
  const nameAliases = new Map<string, string[]>();
  for (const [alias, bucket] of byAlias) {
    for (const name of bucket.keys()) {
      const list = nameAliases.get(name) ?? [];
      list.push(alias);
      nameAliases.set(name, list);
    }
  }
  const shared = [...nameAliases.entries()].filter(
    ([, list]) => list.length >= 2,
  );

  // field-level conflicts across aliases for each shared model
  const rows: MatrixRow[] = [];
  const conflicts: FieldConflict[] = [];
  const seenConflict = new Set<string>();

  for (const [name, present] of shared.sort(([a], [b]) => a.localeCompare(b))) {
    const cells = new Map<string, ModelCell>();
    // gather every field type per alias for this model
    const fieldTypes = new Map<string, Map<string, { type: string; citation: string }>>();
    for (const alias of present) {
      const model = byAlias.get(alias)!.get(name)!;
      const sig = new Map<string, string>();
      for (const field of model.fields) sig.set(field.name, field.type_annotation);
      const perField = new Map<string, { type: string; citation: string }>();
      for (const field of model.fields) {
        perField.set(field.name, {
          type: field.type_annotation,
          citation: `${model.file_path}:${field.line}`,
        });
      }
      fieldTypes.set(alias, perField);
      cells.set(alias, {
        model,
        signature: sig,
        conflicts: [],
        status: "aligned",
      });
    }

    // compare every field name across the aliases that declare it
    const allFields = new Set<string>();
    for (const perField of fieldTypes.values()) {
      for (const field of perField.keys()) allFields.add(field);
    }
    for (const field of allFields) {
      const variants = present
        .map((alias) => {
          const v = fieldTypes.get(alias)!.get(field);
          return v ? { alias, type: v.type, citation: v.citation } : null;
        })
        .filter((v): v is NonNullable<typeof v> => v !== null);
      const distinct = new Set(variants.map((v) => v.type));
      if (distinct.size > 1) {
        const key = `${name}.${field}`;
        if (!seenConflict.has(key)) {
          seenConflict.add(key);
          conflicts.push({ modelName: name, field, variants });
        }
        for (const alias of present) {
          const cell = cells.get(alias)!;
          const mine = fieldTypes.get(alias)!.get(field);
          if (!mine) continue;
          const others = new Set(
            variants.filter((v) => v.alias !== alias).map((v) => v.type),
          );
          if (others.size > 0 && !others.has(mine.type)) {
            cell.conflicts.push(
              `${field}: ${mine.type} vs ${[...others].join("/")}`,
            );
            cell.status = "conflict";
          }
        }
      }
    }
    rows.push({ name, cells });
  }
  return { rows, conflicts };
}

function findingsByAlias(findings: DriftFinding[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const finding of findings) {
    const alias = aliasOf(finding.code_citation);
    counts.set(alias, (counts.get(alias) ?? 0) + 1);
  }
  return counts;
}

export default function FederationView({
  prdMarkdown,
  prdPath,
}: {
  prdMarkdown: string;
  prdPath: string;
}) {
  const [reposText, setReposText] = useState("");
  const [result, setResult] = useState<FederateResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const repos = useMemo(() => parseRepos(reposText), [reposText]);
  const aliases = useMemo(() => Object.keys(repos), [repos]);

  const run = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(
        await federateRepos({
          repos,
          prd_markdown: prdMarkdown.trim() ? prdMarkdown : null,
          prd_path: prdPath,
        }),
      );
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [repos, prdMarkdown, prdPath]);

  const perRepo = useMemo(() => {
    if (!result) return [];
    const map = result.repo_map;
    const groups = new Map<
      string,
      {
        models: number;
        routes: number;
        telemetry: number;
        adrs: number;
        files: number;
      }
    >();
    const bump = (
      path: string | undefined,
      kind: "models" | "routes" | "telemetry" | "adrs" | "files",
    ) => {
      const alias = aliasOf(path);
      const g = groups.get(alias) ?? {
        models: 0,
        routes: 0,
        telemetry: 0,
        adrs: 0,
        files: 0,
      };
      g[kind] += 1;
      groups.set(alias, g);
    };
    map.models.forEach((m) => bump(m.file_path, "models"));
    map.routes.forEach((r) => bump(r.file_path, "routes"));
    map.telemetry.forEach((t) => bump(t.file_path, "telemetry"));
    map.adrs.forEach((a) => bump(a.file_path, "adrs"));
    for (const f of map.indexed_files) bump(f, "files");
    return [...groups.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [result]);

  const matrix = useMemo(() => {
    if (!result) return { rows: [], conflicts: [] };
    return buildMatrix(result.repo_map.models, aliases);
  }, [result, aliases]);

  const drift = result?.drift_report ?? null;
  const aliasFindings = useMemo(
    () => (drift ? findingsByAlias(drift.findings) : new Map<string, number>()),
    [drift],
  );

  const cellStats = useMemo(() => {
    let compared = 0;
    let aligned = 0;
    let conflicts = 0;
    for (const row of matrix.rows) {
      for (const cell of row.cells.values()) {
        compared += 1;
        if (cell.status === "conflict") conflicts += 1;
        else aligned += 1;
      }
    }
    return { compared, aligned, conflicts };
  }, [matrix]);

  return (
    <section className="pane-spec" aria-labelledby="federation-heading">
      <div className="pane-head">
        <h2 id="federation-heading" className="sr-only">
          Repository federation
        </h2>
        <span className="tab on">Multi-repo</span>
        <span className="meta-right">
          {result
            ? `${matrix.rows.length} shared types · ${cellStats.conflicts} conflicts`
            : "alias-prefixed contract map across repos"}
        </span>
        <button
          type="button"
          className="btn"
          disabled={busy || Object.keys(repos).length === 0}
          onClick={() => void run()}
        >
          {busy ? "Federating…" : result ? "Re-federate" : "Federate"}
        </button>
      </div>

      <div className="scroll">
        {error ? (
          <p className="error-banner" role="alert">
            {error}
          </p>
        ) : null}

        <label className="rail-field">
          Repositories — one <span className="mono">alias=path</span> per
          line
          <textarea
            className="prd-source"
            value={reposText}
            onChange={(event) => setReposText(event.target.value)}
            placeholder={"api=./backend\nweb=./frontend"}
            rows={4}
          />
        </label>
        <p className="empty-note">
          Each path must sit under an org workspace root. Aliases become
          citation prefixes — cite <span className="mono">api/app/models.py:3</span>{" "}
          to point into the <span className="mono">api</span> repo. The spec
          buffer is audited against the merged map.
        </p>

        {!result ? (
          <p className="empty-note">
            {busy
              ? "Indexing repositories and merging contract maps…"
              : "Add repositories above, then federate."}
          </p>
        ) : (
          <>
            <div className="fed-repos">
              {perRepo.map(([alias, counts]) => (
                <div className="fed-repo" key={alias}>
                  <div className="fed-repo-name mono">{alias}</div>
                  <div className="fed-repo-meta mono">
                    {counts.models} models · {counts.routes} routes ·{" "}
                    {counts.telemetry} telemetry · {counts.files} files
                  </div>
                  {aliasFindings.get(alias) ? (
                    <div className="fed-repo-findings mono">
                      Δ {aliasFindings.get(alias)} spec finding
                      {aliasFindings.get(alias) === 1 ? "" : "s"}
                    </div>
                  ) : null}
                </div>
              ))}
            </div>

            {drift ? (
              <div className="score-strip">
                <span
                  className={`chip ${drift.status === "DONE" ? "v" : "b"}`}
                >
                  spec audit: {drift.status}
                </span>
                <span>{drift.findings.length} finding(s)</span>
                <span>score {drift.alignment_score.overall_score}</span>
              </div>
            ) : null}

            {matrix.rows.length > 0 ? (
              <>
                <div className="mono fed-section-head">
                  Contract matrix — shared types across repos
                </div>
                <div className="fa-table fed-matrix">
                  <div className="fa-row fa-head mono">
                    <span className="fed-col-name">Shared type</span>
                    {aliases.map((alias) => (
                      <span className="fed-col" key={alias}>
                        {alias}
                      </span>
                    ))}
                  </div>
                  {matrix.rows.map((row) => (
                    <div className="fa-row fed-matrix-row" key={row.name}>
                      <span className="fed-col-name">
                        <span className="mono fed-model-name">{row.name}</span>
                        <span className="fed-model-meta mono">
                          {[...row.cells.values()][0]?.model.fields.length ??
                            0}{" "}
                          fields
                        </span>
                      </span>
                      {aliases.map((alias) => {
                        const cell = row.cells.get(alias);
                        if (!cell) {
                          return (
                            <span className="fed-col mono dim" key={alias}>
                              —
                            </span>
                          );
                        }
                        return (
                          <span
                            className={`fed-col mono${cell.status === "conflict" ? " conflict" : " ok"}`}
                            key={alias}
                            title={
                              cell.conflicts.length > 0
                                ? cell.conflicts.join("; ")
                                : `${cell.model.file_path}:${cell.model.line}`
                            }
                          >
                            {cell.status === "conflict" ? "Δ" : "✓"}{" "}
                            {cell.model.file_path.split("/").pop()}
                            :{cell.model.line}
                            {cell.conflicts.length > 0
                              ? ` · ${cell.conflicts[0]}`
                              : ""}
                          </span>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <p className="empty-note">
                No model names shared across two or more repos — the matrix
                fills in when repos define the same contract.
              </p>
            )}

            {matrix.conflicts.length > 0 ? (
              <>
                <div className="mono fed-section-head">
                  Conflicts — {matrix.conflicts.length}
                </div>
                <div className="fa-finding-grid">
                  {matrix.conflicts.map((conflict) => (
                    <div className="fa-finding blocking" key={conflict.field + conflict.modelName}>
                      <div className="fa-finding-head">
                        <span className="fa-sev mono bad">CONFLICT</span>
                        <span className="fa-finding-title">
                          {conflict.modelName}.{conflict.field} — type conflict
                          across repos
                        </span>
                      </div>
                      <p className="fa-finding-body mono">
                        {conflict.variants
                          .map(
                            (v) =>
                              `${v.type} in ${v.alias} @ ${v.citation}`,
                          )
                          .join("  ·  ")}
                      </p>
                    </div>
                  ))}
                </div>
              </>
            ) : null}

            <div className="fa-foot mono">
              <span>{cellStats.compared} cells compared</span>
              <span className="ok">✓ {cellStats.aligned} aligned</span>
              {cellStats.conflicts > 0 ? (
                <span className="bad">
                  Δ {cellStats.conflicts} conflict
                  {cellStats.conflicts === 1 ? "" : "s"}
                </span>
              ) : null}
              {drift ? (
                <span>{drift.findings.length} spec findings</span>
              ) : null}
              <span className="tv-cli">
                attestline federate --repos api=./backend web=./frontend
              </span>
            </div>
          </>
        )}
      </div>
    </section>
  );
}
