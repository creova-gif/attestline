"use client";

import { useEffect, useState } from "react";
import { clearServerCache } from "@/lib/api";
import {
  DEFAULT_PREFS,
  applyLivePrefs,
  loadPrefs,
  savePrefs,
  type Prefs,
} from "@/lib/prefs";
import type { RepoMap } from "@/lib/types";
import type { View } from "@/components/Workspace";

const ACCENTS = ["#B9F76B", "#8AD8F0", "#C4B5FD", "#FFB454", "#FF8585"];

const VIEW_OPTIONS: { value: string; label: string }[] = [
  { value: "status", label: "Status" },
  { value: "dashboard", label: "Dashboard" },
  { value: "workspace", label: "Living PRD" },
  { value: "requirements", label: "Requirements" },
  { value: "evidence", label: "Drift findings" },
  { value: "contracts", label: "Contract explorer" },
  { value: "repo-dashboard", label: "Repo dashboard" },
];

function ScopeChip({ live }: { live?: boolean }) {
  return (
    <span className={`pref-scope${live ? " live" : ""}`}>
      {live ? "LIVE" : "STORED"}
    </span>
  );
}

function Toggle({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  hint?: string;
}) {
  return (
    <label className="pref-toggle-row">
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        className={`pref-switch${checked ? " on" : ""}`}
        onClick={() => onChange(!checked)}
      >
        <span className="pref-switch-knob" />
      </button>
      <span className="pref-toggle-main">
        <span className="pref-toggle-label">{label}</span>
        {hint ? <span className="pref-toggle-hint">{hint}</span> : null}
      </span>
    </label>
  );
}

function SelectField({
  label,
  value,
  options,
  onChange,
  hint,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (v: string) => void;
  hint?: string;
}) {
  return (
    <label className="pref-field">
      <span className="pref-field-label">{label}</span>
      <select
        className="pref-select"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {hint ? <span className="pref-field-hint">{hint}</span> : null}
    </label>
  );
}

export default function PreferencesView({
  repoMap,
  onNavigate,
}: {
  repoMap: RepoMap | null;
  onNavigate?: (view: View) => void;
}) {
  const [draft, setDraft] = useState<Prefs>(DEFAULT_PREFS);
  const [saved, setSaved] = useState(false);
  const [cacheNote, setCacheNote] = useState<string | null>(null);
  const [cacheBusy, setCacheBusy] = useState(false);

  useEffect(() => {
    setDraft(loadPrefs());
  }, []);

  const set = <K extends keyof Prefs>(key: K, value: Prefs[K]) =>
    setDraft((d) => ({ ...d, [key]: value }));

  const doSave = () => {
    savePrefs(draft);
    applyLivePrefs(draft);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  const doReset = () => {
    setDraft({ ...DEFAULT_PREFS });
    savePrefs(DEFAULT_PREFS);
    applyLivePrefs(DEFAULT_PREFS);
  };

  const doClearCache = async () => {
    setCacheBusy(true);
    setCacheNote(null);
    try {
      const res = await clearServerCache();
      setCacheNote(`Cache cleared — ${res.cleared_entries} entries.`);
    } catch (exc) {
      setCacheNote(
        `Clear failed: ${exc instanceof Error ? exc.message : String(exc)} (requires admin credentials)`,
      );
    } finally {
      setCacheBusy(false);
    }
  };

  const contractCount = repoMap
    ? repoMap.models.length +
      repoMap.routes.length +
      repoMap.telemetry.length +
      repoMap.adrs.length
    : null;

  return (
    <section className="pane-spec" aria-labelledby="pref-heading">
      <div className="pane-head">
        <h2 id="pref-heading" className="sr-only">
          Preferences
        </h2>
        <span className="tab on">Preferences</span>
        <span className="meta-right">
          <button type="button" className="btn ghost" onClick={doReset}>
            Reset defaults
          </button>
          <button type="button" className="btn" onClick={doSave}>
            {saved ? "Saved" : "Save"}
          </button>
        </span>
      </div>

      <div className="scroll pref-wrap">
        <div className="pref-intro">
          <h3 className="pref-title">Preferences</h3>
          <p className="pref-sub">stored locally · not synced</p>
        </div>

        <div className="pref-grid">
          <div className="pref-col">
            <div className="pref-card">
              <div className="pref-card-head">
                <span className="pref-card-title">APPEARANCE</span>
                <ScopeChip />
              </div>
              <div className="pref-field">
                <span className="pref-field-label">Accent color</span>
                <div className="pref-swatches">
                  {ACCENTS.map((c) => (
                    <button
                      key={c}
                      type="button"
                      className={`pref-swatch${draft.accent === c ? " on" : ""}`}
                      style={{ background: c }}
                      aria-label={`Accent ${c}`}
                      onClick={() => set("accent", c)}
                    />
                  ))}
                </div>
                <span className="pref-field-hint">
                  Selection and primary actions — applies live on save.
                </span>
              </div>
              <div className="pref-field">
                <span className="pref-field-label">Theme</span>
                <div className="pref-radios">
                  {(
                    [
                      ["Dark", "dark"],
                      ["Light", "light"],
                      ["System", "system"],
                    ] as const
                  ).map(([label, value]) => (
                    <label key={value} className="pref-radio">
                      <input
                        type="radio"
                        name="pref-theme"
                        checked={draft.theme === value}
                        onChange={() => set("theme", value)}
                      />
                      {label}
                    </label>
                  ))}
                </div>
                <span className="pref-field-hint">
                  Applies live on save — System follows your OS appearance.
                </span>
              </div>
              <SelectField
                label="Density"
                value={draft.density}
                options={[
                  { value: "comfortable", label: "Comfortable" },
                  { value: "compact", label: "Compact" },
                ]}
                onChange={(v) =>
                  set("density", v as Prefs["density"])
                }
                hint="Row and card spacing."
              />
            </div>

            <div className="pref-card">
              <div className="pref-card-head">
                <span className="pref-card-title">NOTIFICATIONS</span>
                <ScopeChip />
              </div>
              <Toggle
                checked={draft.notifyFindings}
                onChange={(v) => set("notifyFindings", v)}
                label="New drift findings"
                hint="Badge + toast when reindex finds drift."
              />
              <Toggle
                checked={draft.notifyBlocking}
                onChange={(v) => set("notifyBlocking", v)}
                label="Blocking findings"
                hint="Always notify, even in do-not-disturb."
              />
              <Toggle
                checked={draft.weeklyDigest}
                onChange={(v) => set("weeklyDigest", v)}
                label="Weekly digest"
                hint="Alignment trend summary every Monday."
              />
              <p className="field-note">
                Attestline has no email or push delivery — these preferences are
                stored for when notification channels ship. In-app badges
                already reflect live findings.
              </p>
            </div>

            <div className="pref-card">
              <div className="pref-card-head">
                <span className="pref-card-title">EDITOR</span>
                <ScopeChip />
              </div>
              <SelectField
                label="Code font size"
                value={draft.fontSize}
                options={["11px", "12px", "13px", "14px"].map((s) => ({
                  value: s,
                  label: s,
                }))}
                onChange={(v) => set("fontSize", v)}
                hint="Diffs and code references."
              />
              <div className="pref-field">
                <span className="pref-field-label">Tab size</span>
                <div className="pref-radios">
                  {([2, 4, 8] as const).map((n) => (
                    <label key={n} className="pref-radio">
                      <input
                        type="radio"
                        name="pref-tab"
                        checked={draft.tabSize === n}
                        onChange={() => set("tabSize", n)}
                      />
                      {n}
                    </label>
                  ))}
                </div>
                <span className="pref-field-hint">Preview rendering only.</span>
              </div>
              <Toggle
                checked={draft.wordWrap}
                onChange={(v) => set("wordWrap", v)}
                label="Word wrap in diffs"
                hint="Wrap long lines instead of scrolling."
              />
              <Toggle
                checked={draft.inlineHighlights}
                onChange={(v) => set("inlineHighlights", v)}
                label="Inline drift highlights"
                hint="Underline flagged lines in code refs."
              />
            </div>
          </div>

          <div className="pref-col">
            <div className="pref-card">
              <div className="pref-card-head">
                <span className="pref-card-title">LOCAL DATA</span>
                <ScopeChip live />
              </div>
              <div className="pref-field">
                <span className="pref-field-label">Index backend</span>
                <span className="pref-field-value mono">
                  hosted API cache — not a local file
                </span>
                <span className="pref-field-hint">
                  This app indexes via the Attestline API;{" "}
                  <code>.attestline/index.db</code> is the CLI&apos;s local
                  store.
                </span>
              </div>
              {repoMap ? (
                <div className="pref-field">
                  <span className="pref-field-label">Current index</span>
                  <span className="pref-field-value mono">
                    {repoMap.indexed_files.length} files ·{" "}
                    {contractCount} contracts
                  </span>
                  <button
                    type="button"
                    className="btn ghost pref-clear"
                    disabled={cacheBusy}
                    onClick={() => void doClearCache()}
                  >
                    {cacheBusy ? "Clearing…" : "Clear server cache"}
                  </button>
                  {cacheNote ? (
                    <span className="pref-field-hint">{cacheNote}</span>
                  ) : null}
                </div>
              ) : null}

              <div className="pref-card-sub">DEFAULTS</div>
              <SelectField
                label="View on launch"
                value={draft.defaultView}
                options={VIEW_OPTIONS}
                onChange={(v) => set("defaultView", v)}
                hint="Screen shown when the workspace opens. Applies live."
              />
              <SelectField
                label="Drift severity floor"
                value={draft.severityFloor}
                options={[
                  { value: "minor", label: "Minor and above" },
                  { value: "major", label: "Major and above" },
                  { value: "blocking", label: "Blocking only" },
                ]}
                onChange={(v) =>
                  set("severityFloor", v as Prefs["severityFloor"])
                }
                hint="Findings below this are hidden."
              />
              <Toggle
                checked={draft.autoReindex}
                onChange={(v) => set("autoReindex", v)}
                label="Auto-reindex on save"
                hint="Incremental contract index after file writes."
              />
              <Toggle
                checked={draft.autoCitations}
                onChange={(v) => set("autoCitations", v)}
                label="Auto-generate citations"
                hint="Suggest file:line refs for new requirements."
              />
              <p className="field-note">
                The web app has no filesystem watcher — auto-reindex is stored
                for the CLI/MCP surfaces that honor it.
              </p>
            </div>

            <div className="pref-card">
              <div className="pref-card-head">
                <span className="pref-card-title">ABOUT</span>
              </div>
              <p className="field-note">
                Preferences live in this browser&apos;s localStorage (
                <code>pmc.prefs.v1</code>) — they do not sync across devices
                or browsers. LIVE-marked controls take effect on save;
                STORED-marked controls persist for surfaces that adopt them.
              </p>
              <button
                type="button"
                className="int-link"
                onClick={() => onNavigate?.("org-security")}
              >
                Organization &amp; security →
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
