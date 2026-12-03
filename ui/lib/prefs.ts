"use client";

export interface Prefs {
  accent: string;
  density: "comfortable" | "compact";
  notifyFindings: boolean;
  notifyBlocking: boolean;
  weeklyDigest: boolean;
  defaultView: string;
  severityFloor: "minor" | "major" | "blocking";
  autoReindex: boolean;
  autoCitations: boolean;
  fontSize: string;
  tabSize: 2 | 4 | 8;
  wordWrap: boolean;
  inlineHighlights: boolean;
}

export const PREFS_KEY = "pmc.prefs.v1";

export const DEFAULT_PREFS: Prefs = {
  accent: "#B9F76B",
  density: "comfortable",
  notifyFindings: true,
  notifyBlocking: true,
  weeklyDigest: false,
  defaultView: "dashboard",
  severityFloor: "minor",
  autoReindex: false,
  autoCitations: true,
  fontSize: "12px",
  tabSize: 2,
  wordWrap: true,
  inlineHighlights: true,
};

export function loadPrefs(): Prefs {
  if (typeof window === "undefined") return { ...DEFAULT_PREFS };
  try {
    const raw = window.localStorage.getItem(PREFS_KEY);
    if (!raw) return { ...DEFAULT_PREFS };
    return { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<Prefs>) };
  } catch {
    return { ...DEFAULT_PREFS };
  }
}

export function savePrefs(prefs: Prefs): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
}

export function applyLivePrefs(prefs: Prefs): void {
  if (typeof document === "undefined") return;
  document.documentElement.style.setProperty("--pmc-accent", prefs.accent);
  document.documentElement.dataset.density = prefs.density;
}
