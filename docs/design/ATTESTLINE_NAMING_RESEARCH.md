# Attestline — Naming Research

**Status:** Research only — **no clearance claimed, no legal opinion. Any rename requires explicit founder approval.**
**Checked:** web search + PyPI/npm registry 404s + live domain fetch (this session). **Not checked:** USPTO/EUIPO/in-market trademark search — still required before any external launch claim.

---

## 1. Verified facts

| Fact | Evidence |
|---|---|
| **Cursor (Anysphere) collision** | Same buyer's head, same ecosystem: repo adapts `cursor/plugins` conventions and ships `.cursor-plugin/plugin.json`. Users will meet "attestline" *inside* Cursor — reading as "a Cursor plugin for PMs," possibly an unofficial/official confusion either way. |
| **`attestline.com` is occupied — by a competitor** | Live site: "Product Investment Intelligence" (FathomKey), targeting CPOs/CXOs/product leaders with evidence-linked decisions, confidence scores, PRD workflows. **Same name, same buyer, adjacent category.** This is a worse collision than Anysphere's. |
| **A second "Attestline" product exists** | choudharypb.com describes "Attestline: retrieval over product context, agentic workflows for discovery, PRDs and roadmaps" — same name, same problem space, publicly attributed (FathomKey co-founder). |
| `attestline` on PyPI | **404 — unclaimed** (verified this session). Available to register. |
| `attestline` on npm | **404 — unclaimed** (verified). Available; repo is Python, npm needed only if UI ships a package. |
| Search discoverability | `"attestline"` returns the FathomKey person's content + a 1984 Atari BASIC listing (`ATTESTLINE.BAS`, harmless). **This product does not rank** — discoverability is currently zero, and the occupied .com will win the query. |
| Pronunciation | "P-M-cursor" — 4 syllables; reads ambiguously as "a cursor for PMs" rather than a platform name. |

## 2. Risk analysis

| Risk | Severity | Notes |
|---|---|---|
| Confusion with Cursor (Anysphere) | High | Amplified by shipping inside Cursor's plugin ecosystem; also invites "derivative of Cursor" reading |
| Confusion with attestline.com (FathomKey PII) | **High — newly found** | Direct same-name product in PM software; domain + mindshare already taken; our positioning ("product engineering intelligence") uncomfortably mirrors theirs ("product investment intelligence") |
| Trademark exposure | Unknown | No clearance run; two live same-name users + one giant neighbor = mandatory legal check before paid launch |
| Package squatting | Low now | PyPI/npm unclaimed — **claim both immediately regardless of rename decision** |
| "PM" ambiguity | Medium | Reads project-management; mitigated by always pairing "product engineering intelligence" |

## 3. Implications if the name stays

- Never able to own `attestline.com` or the bare search term; would need a modifier domain and SEO built on category terms ("spec drift", "PRD verification").
- Plugin/tooling names (`attestline`, `attestline_*` MCP tools, `pm-*` skills) are already load-bearing — rename is a breaking change for consumers; keep them even if the marketing name changes.
- Visual identity must stay maximally non-Cursor and non-PII (current graphite+phosphor does this).

## 4. Alternatives — ONLY if a rename is wanted

Unscreened candidates (research directions, **not** cleared):

| Direction | Example stems | Fit |
|---|---|---|
| Evidence/proof semantics | turnstile-derived, "proves", attest, notary | Maps the ⊢ mark; our differentiation |
| Drift/alignment | drift-guard, aligned, counterpart, parity | Product verb vocabulary |
| Spec+code junction | specdiff, contract-pm, minted-spec | Descriptive, searchable, low-conflict |
| Abstract | new short coinage | Ownable but zero SEO inheritance |

**Criteria for any candidate:** available .com/.dev + PyPI + npm; no collision in dev-tool or PM-tool space; survives "the X plugin for Cursor" sentence; keeps CLI pronounceable.

## 5. Required before any decision

1. USPTO + EUIPO search on "attestline" and shortlisted candidates — **not done; do not claim clearance.**
2. Founder decision: stay, rename product-only (keep package names), or full rename.
3. If staying: register PyPI/npm names now; pick a modifier domain; add "not affiliated with Cursor/Anysphere or attestline.com" to FAQ (`16D-0` artboard has the slot).
