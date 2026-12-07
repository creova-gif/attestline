# Attestline — Developer Experience Spec

**Status:** Design spec — Paper p-I-0 `EZ-0` (Docs & DX) + p-J-0 `128-0` (README header); partially implemented in repo
**Ground truth:** `src/attestline/cli.py` ~20 subcommands · `.cursor-plugin/plugin.json` + `.claude-plugin/plugin.json` v0.3.0 · `.mcp.json` (7 tools) · `skills/pm-*` ×4

---

## 1. CLI identity

| Element | Spec | Status |
|---|---|---|
| Prompt prefix | `▎ attestline` — block-caret + name on all grouped output | Spec; current output is plain |
| Semantic ramp | verified=phosphor, aligned=azure, drift=amber, blocking=red, unverified=steel, AI=lavender — mapped to ANSI 256 palette | Spec; partial |
| Never color alone | Every colored line carries a text status token (`[verified]`, `[drift]`) — survives pipes, logs, screen readers | Rule |
| Typography (docs/screenshots) | JetBrains Mono, tabular figures for scores (`76/100` never proportional) | Rule |
| Quiet mode | `--json`/`--sarif` emit **zero** decoration — pure machine output on stdout | Rule |

## 2. Machine-readable output invariants (never break)

| Invariant | Consequence if broken |
|---|---|
| `--json` output validates against the Pydantic response models (`DriftReport`, `RepoMap`, `EdgeCaseChecklist`, `FlagAuditReport`…) | CI consumers break silently |
| `--sarif` emits valid SARIF 2.1.0 (GitHub Code Scanning) | Code-scanning ingestion fails |
| Field removals/renames are semver-major; additive fields allowed in minor | Contract-first means *our* contract is load-bearing |
| Human text → stderr or TTY only; stdout is always parseable when a machine flag is set | Piped workflows corrupt |
| Exit codes: 0 clean · 1 findings/drift · 2 usage/config error — documented in `--help` | Gate logic inverts |

Invariant rule for engineering: **the JSON schema is the public API.** The branded CLI skin is a renderer on top of it, never a replacement.

## 3. README & repo branding (per `128-0`, 1280×320)

- Header artboard: horizontal lockup on graphite + `SPEC. VERIFY. SHIP.` — replaces current plain `# Attestline` title.
- Badges: hairline-outline style only; current shields.io set (CI/MIT/version/Python/coverage) is content-correct, restyle to flat hairline. **Coverage badge must stay ≥80% only while true — it reads from CI.**
- Mermaid architecture diagram stays (it renders in GitHub and cites real modules).
- Command list = the quickstart (§5); README commands are copy-paste-verified in CI — drift between README and parser is a bug.

## 4. Docs IA (per `X0-0`)

```
Install → Quickstart → CLI reference → GitHub Action/App → MCP & plugins
→ API reference (/v1/*) → Security & tenancy → Changelog → Roadmap
```

- CLI reference generated from `_cli_parser.py` help — one source of truth, no hand-maintained flags.
- Every command page: synopsis · flags table · example (real output) · JSON schema link · related skill.
- Security page surfaces `docs/THREAT_MODEL.md` — bind guard, HMAC webhooks, `pmk_` org keys; security posture is a selling point, not an afterthought.

## 5. Quickstart journey (target path)

| Step | Command | Designed state |
|---|---|---|
| 1 | `pip install attestline` | Works once PyPI name claimed (currently 404-unregistered — verify before launch copy) |
| 2 | `attestline doctor --repo .` | Environment/plugin/config diagnostics already exist; first-run output should print the next command |
| 3 | `attestline index --repo . --json` | Contract index; summary line "N models · N routes · N telemetry events" |
| 4 | `attestline drift --prd PRD.md --repo .` | Findings w/ citations; score line in tabular mono |
| 5 | `attestline canvas --prd PRD.md --repo . --output canvas.html` | Visual payoff — the Living PRD |

Time-to-first-audit target: <5 min from pip. **Unmeasured today** — instrument via `doctor`, not guesswork.

## 6. MCP & plugin branding

| Surface | Spec |
|---|---|
| `.cursor-plugin` / `.claude-plugin` | `name: attestline`, `displayName: Attestline`; descriptions lead with verification, not "AI" |
| MCP server | `attestline` in `.mcp.json`; 7 tools `attestline_index … attestline_telemetry_verify` — tool names stay `attestline_`-prefixed (rename is breaking) |
| Skills `pm-*` | `pm-drift`, `pm-spec`, `pm-office-hours`, `pm-ship-readiness` — SKILL.md descriptions in brand voice: declarative, cite capability, no hype |
| Registry copy | One-paragraph pitch = positioning statement verbatim from `ATTESTLINE_BRAND_STRATEGY.md` §3 |

Naming caveat: shipping a Cursor plugin named `attestline` inside Cursor's own ecosystem is the sharpest edge of the name collision — flagged in `ATTESTLINE_NAMING_RESEARCH.md`; plugin names stay stable regardless of any rename decision (breaking change).

## 7. Error message voice

Pattern: **what was checked → what failed → what to do.** No blame, no dead ends, always a citation or a next command.

| Bad | Good |
|---|---|
| `Error: invalid repo` | `✗ index: no contracts found in ./repo — expected Pydantic/Zod/Prisma/OpenAPI sources. Run: attestline doctor --repo ./repo` |
| `Drift detected.` | `✗ drift: 3 findings — src/models.py:42 field 'tier' missing from PRD §2.1. Repair: attestline fix-prd --prd PRD.md --repo .` |

## 8. Open items

- CLI color skin (semantic ramp + `▎` prefix) is unimplemented — proposal PR against `cli.py` needed (engineering boundary).
- `attestline doctor` output should gain a "next steps" block per quickstart §5.
- PyPI name `attestline` is unclaimed (verified 404) — claim before README/site promise `pip install attestline`.
