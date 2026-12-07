# Attestline — Evidence Inspector UX Specification

**Status:** Partially implemented (M59). `POST /v1/fix-prd` + the workspace **Citation repair** view now ship the §4 flow at whole-document granularity (dry-run → per-line proposal preview → apply → buffer sync); per-item Accept/Reject and the standalone citation index remain unbuilt. Paper's `OZ-0` artboard is the verified visual target for the card language.
**Depends on:** `ATTESTLINE_DISCOVERY.md`, `ATTESTLINE_BRAND_GUIDELINES.md` (§4 hard rule), `ATTESTLINE_PAPER_AUDIT.md`, `ATTESTLINE_LIVING_PRD_UX.md`, `docs/API_REFERENCE.md`
**Paper:** `OZ-0` (Evidence Inspector detail, p-F-0); component language `8N-0` (Technical Components, p-B-0).

---

## 1. Purpose

The evidence card is Attestline's atomic unit of trust — the signature B-layer pattern (brand §4). It is a **reusable component**: embedded in the Living PRD evidence pane, the explorer detail, finding detail, and repair review. Every card must answer: *what claim, proven by what code, verified when, and can I still trust it?*

## 2. Card anatomy

|| Row | Contents |
|---|---|---|
|| Header | citation pill `[n] path/file.ext:line` (JetBrains Mono 12px), contract-kind badge (Pydantic model / Zod schema / route / telemetry / ADR), verification status icon + label |
|| Context | requirement ref (`spec_reference`), repo · branch · commit SHA, contract detail (model name / `METHOD path` / event name / `ADR-00n`) |
|| Body | code excerpt — syntax-tinted JetBrains Mono, tabular figures, ~8 lines with expand; excerpt is the *proof*, never paraphrased |
|| Findings | linked `DriftFinding` row (severity + category) when the citation is implicated |
|| Footer | freshness "indexed at `<sha>` · `<age>`"; actions: Open source · Copy citation · Repair citation (when applicable) · Re-verify |

## 3. Verification states (icon + label, never color alone)

|| State | Rule | Ramp |
|---|---|---|---|
|| Verified | citation resolves to the claimed contract at last audit | phosphor tick, `#B9F76B` |
|| Shifted | file exists, contract moved lines — citation points at wrong line | amber `#FFB454`, "Shifted" |
|| Invalid | line in range but resolves to different content | amber "Invalid" |
|| Missing file | path does not exist at indexed commit | red `#FF8585`, "Missing file" |
|| Fabricated | path/line could never resolve — counted in `fabricated_citations_count` | red "Fabricated citation", always blocking |
|| Unverified | not yet checked this session | steel `#738399`, "Not yet checked" |
|| Stale | verified, but index is behind HEAD | steel + "indexed at `<commit>`" |
|| AI-cited unresolved | citation inside generated content | lavender `#C4B5FD` + "Generated — unverified" until re-verified |

## 4. Citation repair flow (spec — the audit's top coverage gap)

Maps to `attestline fix-prd` (`FixPrdResult`: `updated_markdown`, `fixed_citations_count`, `fixed_types_count`, `applied`). CLI default is `--dry-run`; the UI must mirror that conservatism.

1. **Entry:** from a `fabricated_citation` finding or a "Repair citations" action → run the equivalent of `--dry-run`. Nothing is written.
2. **Review screen:** two-column comparison — *original* card (current citation + the wrong/absent excerpt) vs *proposed correction* card (`orders.py:142 → orders.py:98` + the excerpt at the proposed line). Header summarizes counts.
3. **Evidence inspection:** both excerpts expandable; Open source for each side. The proposal must be *inspectable*, not just asserted.
4. **User approval:** per-item Accept / Reject; Apply writes only accepted changes. Reject leaves the spec untouched.
5. **Post-apply:** accepted repairs show "applied — awaiting re-verification" (steel); they earn the verified tick only after a fresh `drift` audit.
6. **Hard rule:** never silently modify specs — no auto-apply, no background writes, `applied: false` until the user acts.

## 5. States beyond verification

Loading (excerpt fetch → skeleton lines, `aria-busy`), empty (no citation selected → "Select a claim to inspect its evidence"), error (excerpt fetch fails → alert + retry), permission-denied (403 on repo root → lock + "outside allowed roots").

## 6. API → UI mapping

|| Endpoint / command | Surface element |
|---|---|---|
|| `POST /v1/drift/audit` → `total_citations_checked`, `fabricated_citations_count`, `findings[].code_citation` | verification counts, fabricated state |
|| `POST /v1/index` → contract `file_path`/`line` | citation pill targets, context row |
|| `attestline fix-prd --dry-run` / `--write` → `FixPrdResult` | repair proposals, apply step |
|| `attestline canvas` / `POST /v1/canvas` | existing static render — same evidence-card language |
|| `POST /v1/fix-prd` (`apply: false`/`true`) → `FixPrdResult` | repair proposals, apply step (M59) |
|| *(missing)* `GET /v1/source` excerpt fetch | card body — **no endpoint today** |

## 7. Known gaps

|| Item | Designed | Missing |
|---|---|---|---|
|| Citation-repair flow | fully spec'd §4 | `/v1/fix-prd` + RepairView shipped (M59) at whole-document granularity; per-item accept/reject + Paper drawing still missing |
|| State granularity | 8 states spec'd | `DriftFinding` has one citation category (`fabricated_citation`); shifted/invalid/missing-file are undifferentiated |
|| Per-citation verdict | card states spec'd | API exposes aggregate `total_citations_checked`, no per-citation verdict list |
|| Code excerpts | card body spec'd | no file-content endpoint |
|| Standalone list view | implied reuse | `OZ-0` is a detail artboard; no "all citations" index drawn |

## 8. Accessibility (WCAG 2.2 AA)

- Card is a `<article>`/`region` with accessible name = citation text; status is icon + text in the DOM (screen readers get the label, not just color).
- Copy citation → `aria-live` confirmation; Repair opens a modal/dialog with focus trap and labelled Accept/Reject per item.
- Excerpts in `<pre><code>` with `aria-label="code excerpt at file:line"`; expand/collapse uses `aria-expanded`.
- `prefers-reduced-motion`: card expansion, excerpt reveal, and repair-diff highlights are instant.

## 9. Engineering dependencies & open questions

**Needs from engineering:** source-excerpt endpoint; per-citation verdicts (state enum + per-citation list in `DriftReport`); `git_sha`/`indexed_at` on `RepoMap`. (`/v1/fix-prd` shipped in M59.)
**Open:** does "Re-verify" re-run the full audit or a scoped citation check? Repair approvals — per-citation granularity or per-file batch? Should the card embed in the `canvas` HTML output too (it's currently list-style)?
