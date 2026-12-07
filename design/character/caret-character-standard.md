# Attestline Character Intelligence & Interaction Engineering Standard

**Companion:** Caret — the honest cursor
**Status:** Design specification — engineering gated on product-owner approval
**Paper source:** `Attestline — Brand Identity & Product Design`, page `22 — Character System`
**Scope:** Extends the Attestline brand kit. Does not modify other repositories or establish shared public branding.

---

## 0. Identity contract

Caret is a compact engineering intelligence companion rendered as a single cursor
bar with a status dot and an optional evidence chip. It reports the state of
verification between product specifications and repository truth.

Hard rules:

- Caret **verifies**; it does not independently develop complete software
  products. No copy, state, or affordance may imply otherwise.
- Every visual state maps 1:1 to a real runtime event. Caret cannot imply work
  that is not occurring.
- Verified repository evidence, recommendations, and unresolved requirements
  are always visually distinguished — by color **and** shape/text, never color alone.

Evidence grammar (shared with the kit's semantic tokens):

| Class          | Token              | Visual                               | Meaning                                     |
| -------------- | ------------------ | ------------------------------------ | ------------------------------------------- |
| Verified       | `--color-signal`   | Green dot + labeled `file:line` chip | Evidence exists in the repository index     |
| Recommendation | `--color-lavender` | Lavender dot + `suggests:` prefix    | Model inference; never presented as evidence|
| Unresolved     | `--color-amber`    | Amber dot + open-gate chip           | Requirement open, drift detected            |
| Blocked        | `--color-red`      | Red dot + stop bar                   | Gate failed or permission refused           |
| Unverified     | `--color-steel`    | No dot / dashed outline              | Index missing, offline, or pending          |

## 1. Character asset inventory

| Asset                       | Format          | Sizes              | Notes                                       |
| --------------------------- | --------------- | ------------------ | ------------------------------------------- |
| Caret master glyph          | Inline SVG      | 16 / 24 / 32 / 48  | Single rounded bar, 4:1 stroke, baseline lock |
| Status dot                  | SVG circle      | 4 / 6 / 8 / 10     | Bound to evidence class                     |
| Evidence chip               | HTML            | auto               | `file:line` or `suggests:` label            |
| 14-state expressions        | SVG variants    | all four sizes     | See §3 state machine                        |
| Static fallback sprite      | PNG @1x/@2x     | 16–48              | Low-power devices, no-animation mode        |
| Compact panel               | Component spec  | 320px column       | Evidence list + one primary action          |
| Dismissed state             | —               | —                  | Node removed entirely, not minimized        |

## 2. Component architecture

Strictly separated layers; each layer has one responsibility:

1. **Visual assets** — inline SVG master + PNG sprite fallback.
2. **Animation renderer** — CSS transitions + WAAPI only; no runtime deps;
   honors `prefers-reduced-motion` and the animation toggle.
3. **Character state machine** — deterministic reducer over 14 states; accepts
   only events emitted by the event adapter.
4. **Product event adapter** — translates MCP/CLI/audit-log events into
   `{state, evidenceClass, label}` triples. The only writer into the state machine.
5. **Conversation interface** — optional Caret panel surface for queries.
6. **Model abstraction** — pluggable; the deterministic path (indexer, drift,
   gates) requires no LLM. Recommendations flow through the same evidence
   classes, labeled lavender.
7. **Tool execution** — existing MCP tool surface only; the renderer holds no
   tool handles.
8. **Memory** — session-scoped evidence cache; no cross-session leakage;
   isolated per org/workspace.
9. **Permissions** — existing approval architecture; Caret adds zero new
   permissions and cannot trigger tool calls itself.
10. **Evaluation** — state-transition, grounding, and honesty test harness.
11. **Observability** — state-transition log (no content), perf counters,
    privacy-respecting telemetry; disabled in PRIVACY_MODE.

## 3. State machine specification

Adapted to the Attestline runtime (indexer, drift audit, release gates, MCP
connection, approval queue):

| State               | Trigger event                      | Visual                                   | SR announcement                        |
| ------------------- | ---------------------------------- | ---------------------------------------- | -------------------------------------- |
| IDLE                | boot / no active work              | Dimmed static bar, no dot                | "Caret idle"                           |
| LISTENING           | composer focus                     | 1.06s caret blink                        | "Listening for input"                  |
| PROCESSING          | indexer.batch.started              | Scan line sweeps bar per batch           | "Processing"                           |
| PLANNING            | plan.suggestion.drafted            | Lavender step ticks draw in              | "Drafting a plan"                      |
| AWAITING_APPROVAL   | approval.requested                 | Static amber + hollow dot                | "Waiting for your approval"            |
| EXECUTING           | tool.call.started                  | Echo pulse trail, event-bound            | "Executing: {tool}"                    |
| VERIFYING           | citation.verify.started            | Dashed lens orbit                        | "Verifying citations"                  |
| RESPONDING          | response.streaming                 | Text ticks draw in; dot pending          | "Responding"                           |
| COMPLETED           | work.item.completed                | Static; dot = result evidence class      | "Done — {evidence class}"              |
| FAILED              | work.item.failed / citation.fabricated | Hollow red caret + solid red dot     | "Failed — {reason}"                    |
| BLOCKED             | gate.*.blocked                     | Amber caret + red stop bar               | "Blocked by {gate}"                    |
| OFFLINE             | mcp.connection.lost                | Dashed outline, no dot                   | "Offline — evidence unavailable"       |
| PAUSED              | user.pause                         | Two frozen bars                          | "Paused"                               |
| PRIVACY_MODE        | prefs.privacy_mode                 | Neutral caret; chip + dot suppressed     | "Privacy mode — tracking off"          |

Invariants:

- Unmapped events render IDLE. The machine has no concept of "thinking" that
  isn't backed by an event.
- `COMPLETED`'s dot color is written by the adapter from the verification
  result; the renderer may not set it.
- FAILED/BLOCKED are terminal-notify states: they persist until user action or
  a resolving event — they never auto-clear to green.

## 4. Product event mapping

| Product event                    | State              | Evidence class       | Surface                        |
| -------------------------------- | ------------------ | -------------------- | ------------------------------ |
| `indexer.batch.started/progress` | PROCESSING         | —                    | Rail caret scan                |
| `indexer.completed`              | COMPLETED          | verified             | Dot green                      |
| `drift.schema/route/telemetry`   | COMPLETED          | unresolved (amber)   | Dot + drift card               |
| `citation.verified`              | COMPLETED          | verified             | Dot green + `file:line` chip   |
| `citation.fabricated`            | FAILED             | blocked (red)        | Red dot + repair CTA           |
| `approval.requested`             | AWAITING_APPROVAL  | —                    | Hollow dot, panel badge        |
| `approval.granted/denied`        | EXECUTING / FAILED | —                    | Resume or red                  |
| `gate.release.blocked`           | BLOCKED            | blocked              | Stop bar + gate list           |
| `gate.release.passed`            | COMPLETED          | verified             | Green dot                      |
| `plan.suggestion.drafted`        | PLANNING           | recommendation (lav.)| Lavender ticks, `suggests:`    |
| `mcp.connection.lost/restored`   | OFFLINE / IDLE     | unverified           | Dashed caret                   |
| `prefs.privacy_mode`             | PRIVACY_MODE       | —                    | Chip suppressed                |
| `prefs.visibility/animation`     | —                  | —                    | Node removed / static render   |

## 5. Animation specification

- **Engine:** CSS transitions + WAAPI; transform/opacity only (compositor
  thread). No JS-driven layout animation.
- **Blink (LISTENING):** opacity 1→0→1, period 1.06s (standard caret rhythm),
  `step-end` timing — reads as a cursor, not a pulse.
- **Scan (PROCESSING):** a 4px gap band sweeps the bar, tied to indexer batch
  callbacks — not a fixed loop.
- **Pulse (EXECUTING):** two echo bars trail at 25%/55% opacity; emitted per
  tool-call event, max 1/s.
- **Orbit (VERIFYING):** dashed 9px ring rotates 800ms/turn around the dot.
- **Reduced motion / animation toggle:** all animations collapse to a 150ms
  crossfade between static state frames. Meaning survives without motion.
- **Battery/mobile:** on `power saver` or `reduced data` heuristics, sprite
  swaps to static PNG; no timers run.

## 6. Dependency assessment

Evaluated sources: libraries.dev, reactbits.dev, pro.magicui.design,
ui.aceternity.com, 21st.dev, ui.shadcn.com, motion-primitives.com, cult-ui.com,
animate-ui.com, affectui.com; plus Rive, Blender, Three.js, React Three Fiber,
Motion, Lottie.

| Candidate              | Source                        | License  | Bundle impact | A11y | Decision                                            |
| ---------------------- | ----------------------------- | -------- | ------------- | ---- | --------------------------------------------------- |
| CSS + WAAPI            | platform                      | —        | 0 KB          | full reduced-motion support | **Selected** — renderer       |
| shadcn/ui (palette, toggles, popover) | ui.shadcn.com | MIT | ~8–14 KB shared with existing kit | Radix-based, keyboard+SR solid | **Candidate** — controls      |
| motion-primitives      | motion-primitives.com         | MIT      | ~4 KB         | honors reduced-motion | **Candidate** — panel/workflow transitions  |
| cult-ui suggestions    | cult-ui.com                   | MIT      | ~3 KB         | manual a11y pass needed | **Candidate** — suggestion rows |
| animate-ui             | animate-ui.com                | MIT      | varies        | check per component | Watchlist                            |
| affectui patterns      | affectui.com                  | reference| n/a           | n/a | **Reference only** — tool-call/agent workflow grammar |
| ReactBits              | reactbits.dev                 | MIT      | per-component | decorative, a11y risk | Rejected — decorative over honest      |
| Aceternity UI          | ui.aceternity.com             | mixed    | heavy         | decorative | Rejected                              |
| 21st.dev               | 21st.dev                      | mixed    | varies        | varies | Rejected — uncurated                          |
| Magic UI Pro           | pro.magicui.design            | paid     | —             | —    | Skipped — paid access not bypassed                  |
| Lottie                 | lottiefiles                   | MIT      | ~50 KB player | static fallback needed | Rejected — runtime cost for one glyph |
| Rive                   | rive.app                      | Rive lic.| ~80 KB+       | state machines strong but overkill | Rejected            |
| Three.js / React Three Fiber | threejs.org           | MIT      | 150 KB+       | none native | Rejected — 3D unwarranted                 |
| Motion (framer-motion) | motion.dev                    | MIT      | ~30 KB        | good | Rejected — CSS/WAAPI suffices               |
| Blender                | blender.org                   | GPL tool | n/a           | n/a  | Not applicable — 2D vector pipeline chosen  |

Rules: no dependency is installed without owner sign-off; each selected
component must record source URL, pinned version, license, commercial rights,
dependencies, bundle impact, a11y notes, and stack compatibility in this file.
Paid components are never circumvented.

## 7. Accessibility report

- **Perceivable:** evidence classes use color + shape + text label
  (`suggests:`, `VERIFIED`, `OPEN`). Contrast: dot on graphite ≥ 4.5:1;
  chips meet WCAG AA.
- **Operable:** Caret is a button (rail) or disclosure (compact panel);
  keyboard focus ring = 2px `--color-signal` outline; Space toggles panel,
  Esc dismisses to rail. No pointer-only interactions.
- **Understandable:** every state has a screen-reader announcement (§3);
  live region `aria-live="polite"` announces transitions at most once/second.
- **Toggles:** visibility, animation, voice, compact mode, privacy mode are
  independent user controls; `prefers-reduced-motion` forces static rendering.
- **Character-free workflows:** hiding Caret removes the node; all findings
  remain reachable via the findings list, command palette, and CLI.
- **Anthropomorphism guard:** Caret has no face, no name beyond its function,
  and copy never claims it develops software.

## 8. Security review

- Renderer and state machine hold **no tool handles and no credentials**; they
  consume a read-only event stream.
- Sensitive operations (indexing scopes, org admin, release gates) run through
  the existing approval/permission architecture; `AWAITING_APPROVAL` is a
  real queue state, not decoration.
- No secrets, PII, clinical, or financial records enter character context,
  the evidence cache, or telemetry. Telemetry = state + timing only.
- User input, retrieved PRD content, and tool output are treated as untrusted:
  evidence labels are rendered as text (no HTML injection), citations are
  re-checked by the indexer — never by string matching alone.
- PRIVACY_MODE suppresses the evidence chip and disables character telemetry.

## 9. Performance budgets

| Metric                    | Budget                              |
| ------------------------- | ----------------------------------- |
| Character bundle          | ≤ 8 KB gzip (SVG + renderer + FSM)  |
| First paint of glyph      | < 100 ms after app shell            |
| Animation                 | 60 fps, compositor-only             |
| Idle CPU                  | 0% — no timers when static          |
| Memory                    | < 2 MB resident                     |
| Interaction latency       | state change visible < 150 ms       |
| Low-power devices         | static PNG sprite, lazy-loaded      |
| Mobile battery            | no continuous animation in any state|

## 10. Evaluation plan

Deterministic unit tests (per AGENTS.md) plus product evals:

- **State transitions:** event sequence → state table; assert no visual for
  unmapped events; assert COMPLETED dot comes only from adapter.
- **Visual regression:** 14-state sprite snapshots at all four sizes, light +
  dark themes, reduced-motion variants.
- **Accessibility:** axe pass on rail/panel; SR announcement tests; keyboard
  walkthrough of toggle → panel → dismiss.
- **Responsive:** rail at 1440/768, compact panel at 390.
- **Character-free:** every workflow (index → drift → gate) completes with
  Caret hidden.
- **Tool authorization:** character UI cannot reach tool execution without the
  existing approval path; negative tests assert refusal.
- **Error/offline/privacy:** forced MCP disconnect renders OFFLINE; fabricated
  citation renders FAILED; privacy mode suppresses chip + telemetry.
- **User comprehension:** green ≠ "good job," lavender ≠ "fact" — validated in
  onboarding usability pass.
- **Misleading anthropomorphism:** copy lint in CI fails on claims that Caret
  builds/authors product code.
- **Assistant evals (when model-backed):** factual grounding (citation must
  resolve), tool misuse, memory isolation across orgs, task completion.

## 11. Implementation roadmap

Phase A (design, done): concepts, selection, state matrix, workflows, context,
onboarding, spec boards — Paper page 22 + this document + ADR-023.

Phase B (engineering, gated): asset pipeline (SVG master + sprite), event
adapter against existing audit/MCP events, state machine + renderer, controls
+ preferences wiring, eval suite.

Phase C: model-backed recommendation surface (lavender path) with grounding
evals; opt-in voice status.

## 12. Integration acceptance criteria

1. Every visible state is backed by a runtime event; inventing one is a test
   failure.
2. Verified / recommendation / unresolved are distinguishable without color.
3. All workflows complete with Caret hidden; no functional dependency.
4. Character adds zero permissions; sensitive ops unchanged behind approvals.
5. Perf budgets in §9 hold on the reference laptop and a low-power profile.
6. Evaluation suite in §10 green in CI, including copy-lint and grounding.
7. Copy never claims Caret independently develops software products.
