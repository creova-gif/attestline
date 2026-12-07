"use client";

import { useCallback, useEffect, useState } from "react";
import { getPluginInspection } from "@/lib/api";
import type {
  PluginInspection,
  PluginTargetInspection,
} from "@/lib/types";

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="btn ghost plug-copy"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        });
      }}
    >
      {copied ? "Copied" : "⧉ Copy"}
    </button>
  );
}

function kindChip(kind: string): string {
  switch (kind) {
    case "skill":
      return "SKILL";
    case "agent":
      return "AGENT";
    case "rule":
      return "RULE";
    default:
      return kind.toUpperCase();
  }
}

function TargetCard({
  target,
  inspection,
  repoRoot,
}: {
  target: PluginTargetInspection;
  inspection: PluginInspection;
  repoRoot: string;
}) {
  const isCursor = target.target === "cursor";
  const title = isCursor ? "Cursor plugin" : "Claude plugin";
  const installCmd = isCursor
    ? `mkdir -p ~/.cursor/plugins/local\nln -sfn "${repoRoot}" ~/.cursor/plugins/local/${inspection.plugin_name}`
    : null;
  // Components are repo-level (shared skills/agents/rules dirs); both targets
  // declare the same dirs per the validator's parity rules.
  const components = inspection.components;

  return (
    <div className="plug-card">
      <div className="plug-card-head">
        <div className="plug-card-title-row">
          <span className="plug-target-name">{title}</span>
          <span className="plug-target-path mono">{target.manifest_path}</span>
        </div>
        {target.exists ? (
          <span className="plug-chip plug-chip-ok">✓ MANIFEST DETECTED</span>
        ) : (
          <span className="plug-chip">NOT DETECTED</span>
        )}
      </div>

      {target.exists ? (
        <>
          <div className="plug-manifest mono">
            name: &quot;{target.name}&quot;
            {target.version ? ` · v${target.version}` : ""}
          </div>
          {target.description ? (
            <p className="plug-desc">{target.description}</p>
          ) : null}
          {target.error ? (
            <p className="plug-error">{target.error}</p>
          ) : null}

          <div className="plug-section-label">COMPONENTS</div>
          {components.length === 0 ? (
            <p className="field-note">
              No components discovered — the manifest declares no skills/,
              agents/, or rules/ directories, or they are empty.
            </p>
          ) : (
            <div className="plug-components">
              {components.map((c) => (
                <div key={c.path} className="plug-component">
                  <span className="plug-kind mono">{kindChip(c.kind)}</span>
                  <span className="plug-comp-main">
                    <span className="plug-comp-name mono">{c.name}</span>
                    {c.description ? (
                      <span className="plug-comp-desc">{c.description}</span>
                    ) : null}
                  </span>
                  <span className="plug-comp-path mono">{c.path}</span>
                </div>
              ))}
            </div>
          )}

          <div className="plug-section-label">INSTALL</div>
          {installCmd ? (
            <div className="plug-cmdbox">
              <pre className="plug-cmd mono">{installCmd}</pre>
              <CopyButton text={installCmd} />
            </div>
          ) : (
            <p className="field-note">
              Claude Code discovers <code>.claude-plugin/plugin.json</code>{" "}
              when this repository is registered as a plugin source — there is
              no Attestline-specific install command.
            </p>
          )}
        </>
      ) : (
        <p className="field-note">
          {isCursor
            ? "No .cursor-plugin/plugin.json in this repo — scaffold one with name (kebab-case), version (semver), and skills/agents/rules dirs."
            : "No .claude-plugin/plugin.json in this repo."}
        </p>
      )}
    </div>
  );
}

export default function PluginInstallView({ repoRoot }: { repoRoot: string }) {
  const [inspection, setInspection] = useState<PluginInspection | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setInspection(await getPluginInspection(repoRoot));
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : String(exc));
    } finally {
      setBusy(false);
    }
  }, [repoRoot]);

  useEffect(() => {
    void load();
  }, [load]);

  const detected = inspection?.targets.filter((t) => t.exists).length ?? 0;

  return (
    <section className="pane-spec" aria-labelledby="plug-heading">
      <div className="pane-head">
        <h2 id="plug-heading" className="sr-only">
          Plugin installation
        </h2>
        <span className="tab on">Plugins</span>
        <span className="meta-right mono">
          {inspection
            ? `${detected} target${detected === 1 ? "" : "s"} detected · ${inspection.checked_components.length} components validated`
            : busy
              ? "inspecting…"
              : "plugin manifests"}
        </span>
      </div>

      <div className="scroll plug-wrap">
        <div className="plug-intro">
          <h3 className="plug-title">Plugin installation</h3>
          <p className="plug-sub">
            {inspection
              ? `${detected} target${detected === 1 ? "" : "s"} detected in repo · validated by attestline validate-plugin`
              : "Scanning for .cursor-plugin and .claude-plugin manifests…"}
          </p>
          {inspection ? (
            <p className="plug-spec mono">
              plugin spec v1 · attestline {inspection.version}
            </p>
          ) : null}
        </div>

        {error ? <p className="field-note">Inspection failed: {error}</p> : null}

        {inspection ? (
          <>
            <div className="plug-grid">
              {inspection.targets.map((t) => (
                <TargetCard
                  key={t.target}
                  target={t}
                  inspection={inspection}
                  repoRoot={repoRoot}
                />
              ))}
            </div>

            <div className="plug-card plug-validate">
              <div className="plug-card-head">
                <span className="plug-card-title">VALIDATE OUTPUT</span>
                {inspection.valid ? (
                  <span className="plug-chip plug-chip-ok">✓ VALID</span>
                ) : (
                  <span className="plug-chip plug-chip-bad">✗ INVALID</span>
                )}
              </div>
              {inspection.valid ? (
                <pre className="plug-cmd mono">
                  {`✓ plugin manifest valid — ${inspection.checked_components.length} components checked\nskills: ${inspection.components
                    .filter((c) => c.kind === "skill")
                    .map((c) => c.name)
                    .join(", ") || "none"}\nagents: ${inspection.components
                    .filter((c) => c.kind === "agent")
                    .map((c) => c.name)
                    .join(", ") || "none"}\nrules: ${inspection.components
                    .filter((c) => c.kind === "rule")
                    .map((c) => c.name)
                    .join(", ") || "none"}`}
                </pre>
              ) : (
                <div className="plug-errors">
                  {inspection.errors.length === 0 ? (
                    <p className="field-note">
                      No plugin manifests found in this repo.
                    </p>
                  ) : (
                    inspection.errors.map((e, i) => (
                      <p key={i} className="plug-error">
                        {e}
                      </p>
                    ))
                  )}
                </div>
              )}
              <p className="field-note">
                Verified server-side by the same engine as{" "}
                <code>attestline validate-plugin --repo .</code> — re-run the CLI
                for the canonical local check.
              </p>
            </div>
          </>
        ) : null}
      </div>
    </section>
  );
}
