"use client";

export type ThemePref = "dark" | "light" | "system";

export interface Prefs {
  accent: string;
  theme: ThemePref;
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
  theme: "dark",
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

let systemThemeQuery: MediaQueryList | null = null;

function resolvedTheme(theme: ThemePref): "dark" | "light" {
  if (theme !== "system" || typeof window === "undefined") return theme === "light" ? "light" : "dark";
  return window.matchMedia("(prefers-color-scheme: light)").matches
    ? "light"
    : "dark";
}

export function applyTheme(theme: ThemePref): void {
  if (typeof document === "undefined") return;
  document.documentElement.dataset.theme = resolvedTheme(theme);
}

/** Keeps `data-theme` in sync when the OS appearance changes while the
 *  preference is "system". Idempotent — safe to call on every save. */
export function watchSystemTheme(): void {
  if (typeof window === "undefined" || systemThemeQuery) return;
  systemThemeQuery = window.matchMedia("(prefers-color-scheme: light)");
  systemThemeQuery.addEventListener("change", () => {
    if (loadPrefs().theme === "system") applyTheme("system");
  });
}

export function applyLivePrefs(prefs: Prefs): void {
  if (typeof document === "undefined") return;
  document.documentElement.style.setProperty("--pmc-accent", prefs.accent);
  document.documentElement.dataset.density = prefs.density;
  applyTheme(prefs.theme);
  watchSystemTheme();
}
