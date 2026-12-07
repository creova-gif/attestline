# Attestline — PR Impact UX Specification

**Status:** Design proposal — not implemented. Engine exists (`attestline pr-impact`, GitHub App check runs, composite Action); the shipped Next.js UI has no PR-impact surface. One Paper artboard exists (`12O-0` PR Check — Drift Gate); all in-app screens below are gaps to design.
**Depends on:** `ATTESTLINE_DISCOVERY.md` (capability registry), `ATTESTLINE_BRAND_GUIDELINES.md` §2/§4 (semantic ramp, provenance hard rule), `ATTESTLINE_PAPER_AUDIT.md` §2, `docs/API_REFERENCE.md`, `README.md` §18 + Composite GitHub Action.

---

## 1. Capability truth

| Surface | Status | Evidence |
|---|---|---|
| `attestline pr-impact` (diff → contracts → PRD refs → `PRImpactReport`) | I | `README.md` cmd 4 |
| GitHub App PR automation → check run on head SHA | IU | ADR-005; `pull_request`/`merge_group`/`check_run rerequested` events |
| `<!-- attestline-drift -->` upserted PR comment w/ findings + remediation | IU | `ATTESTLINE_GITHUB_APP_PR_COMMENTS=0` disables |
| Composite Action `attestline-drift` (`step-summary`, `checklist`) | I | `.github/actions/attestline-drift/action.yml` |
| In-app PR impact screen | M | nothing drawn beyond `12O-0`; no UI endpoint wiring |

## 2. Workflow spec

1. **Trigger.** PR opened/synchronized/reopened/ready-for-review, merge-queue `checks_requested`, or check-run Re-run. Server downloads the head-SHA tarball, indexes it, runs drift against the repo's spec (`ATTESTLINE_PRD_PATH` candidates).
2. **Check run posted** on the head commit: pass/fail + finding count. Failing runs upsert the `<!-- attestline-drift -->` comment.
3. **PM/reviewer opens impact view** (in-app or from check-run details link) and walks the chain: **diff → impacted contracts → affected requirements → scope changes → risk findings → review decision**.
4. **Triage.** Each finding is confirmed drift, dismissed with reason, or routed to remediation (AI proposal — lavender, unverified) or `fix-prd` repair.
5. **Resolution.** Re-run on next push; check run flips to pass; comment is updated in place (never duplicated).

## 3. Screen & component specs

| Surface | Paper ID | Status |
|---|---|---|
| PR Check — Drift Gate (check-run summary card, findings list, gate verdict) | `12O-0` | ✅ Exists — reference for all states |
| **MISSING: PR Impact detail view** | — | Diff hunk list → contract card chain; left column changed files, right column impacted `file:line` citations |
| **MISSING: Verified-vs-inferred impact split** | — | Two stacked sections (§4); inferred rows carry "Inferred" chip + reasoning line |
| **MISSING: Affected-requirements panel** | — | Requirement chips (`R3-0` component) with per-REQ impact badge |
| **MISSING: Scope-change callout** | — | Delta card: requirements added/removed/uncovered by this diff |
| **MISSING: Finding action bar** | — | Confirm / Dismiss-with-reason / Propose remediation / Open in Evidence Inspector (`OZ-0`) |
| **MISSING: Merge-queue gate variant** | — | `merge_group` run state; blocking reads "blocks queue," not "blocks merge" |

Components reused: evidence card, drift diff, score badge, citation pill (`8N-0`/`74-0`). All new screens build on the shipped kit — no new primitives except the "Inferred" chip.

## 4. Verified vs. inferred impact (hard requirement)

- **Verified contract change:** diff touches a file the indexer owns (Pydantic/Zod/Prisma/GraphQL/routes/OpenAPI/SQL DDL/telemetry). Rendered as phosphor/amber evidence card with `file:line` — deterministic output of `pr-impact`.
- **Inferred impact:** requirement or contract implicated by reference graph / PRD mention, not by a changed indexed file. Steel-unverified styling + "Inferred — not directly evidenced" label + one-line reason (e.g., "PRD cites `BillingSchema` at `spec.md:41`; schema unchanged but referenced route drifted").
- Never render inferred rows with the verified card chrome. An inferred finding cannot by itself fail the gate — gate verdict counts verified findings only; inferred count is shown separately.

## 5. States

| State | Spec |
|---|---|
| Empty | "No contract impact — diff touches no indexed surface." Phosphor tick; no findings list rendered |
| Loading | Indexing head SHA: skeleton cards + "Indexing <short-sha>…" elapsed timer |
| Partial | Some files unparseable/outside index: banner "3 of 14 changed files not indexed" + unverified chips on affected rows |
| Error | Check-run failure vs. audit failure distinguished: infra error renders neutral steel, never a red "blocking" verdict |
| Stale | Check run older than head: "indexed at <commit>" steel label + "Re-run" action (maps to `check_run rerequested`) |
| Disabled | `AUTO_RUN=0` / `PR_COMMENTS=0`: integration shows "Automation off" — see `ATTESTLINE_INTEGRATION_UX.md` |

## 6. API → UI mapping

| Endpoint / surface | UI element |
|---|---|
| `POST /v1/webhooks/github` → `PRImpactReport` | Check run + impact detail view data source |
| `attestline pr-impact` output | Diff → contract chain, findings, scope delta |
| Check run + `<!-- attestline-drift -->` comment | `12O-0` gate card; in-app deep link target |
| `POST /v1/publish` (GitHub PR comment) | "Post findings to PR" action |
| Composite Action `step-summary`/`checklist` | CI step-summary mirrors `12O-0` layout; optional checklist section uses `V8-0` rows |

## 7. Accessibility

- Semantic ramp always icon + label; gate verdict never conveyed by check color alone (p-K-0 `F0-0`).
- Diff viewer: `+`/`-` glyphs retained for color-blind users; keyboard-navigable hunk list; citation pills are links, not click-handled spans.
- Verified vs. inferred distinguished by icon + text label, not color alone.

## 8. Engineering dependencies

- `PRImpactReport` needs an `inferred: bool` (or `evidence_class`) field per finding to drive §4 — flag for engineering review.
- Check-run `details_url` must point at the in-app impact view once routes exist (new `ui/` route — requires proposal PR).
- Finding-dismissal reasons are not persisted by the engine today; dismissal UX is spec-only until an endpoint lands.
