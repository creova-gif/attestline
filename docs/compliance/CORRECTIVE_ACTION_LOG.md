# Corrective Action & Operational Records Log (ISO clause 10 / A.5.36)

Every nonconformity — audit finding, failed check escaping to main, incident,
or policy violation — gets a row. Also records periodic operating evidence
(backup verifications, access reviews) that Stage-2 auditors sample.

## Corrective actions

| ID | Date | Nonconformity | Root cause | Action | Owner | Status | Verified by |
|---|---|---|---|---|---|---|---|
| CA-001 | 2026-01-06 | 30 muted-text selectors below WCAG AA 4.5:1 | opacity ramp too low | raised paper to 0.6 (~5:1); verified rendered | founder | closed | PR #247 |
| CA-002 | 2026-01-06 | No tenant offboarding path — orgs could not be dissolved | missing lifecycle op | `delete_org` across 3 backends + `DELETE /v1/orgs` + CLI + purge cascade | founder | closed | PR #250 |
| CA-003 | 2026-01-07 | `PROJECT_SPEC.md` scored 76 on its own drift engine (workflow 20 — no acceptance cards, rollback, or out-of-scope sections) | spec authored before the workflow gates existed | added acceptance cards, rollback strategy, and out-of-scope sections; re-scored 100/100 | founder | closed | PR this-PR |
| CA-004 | 2026-01-07 | Admin-token lockout sharp edge undocumented — org store without `ATTESTLINE_API_TOKEN` makes all admin endpoints permanently 401 | fail-closed auth intended but not documented as co-required | added explicit warning in DEPLOYMENT.md env table | founder | closed | PR this-PR |
| CA-005 | 2026-01-07 | README claimed MCP exposes "7 tools" — actual is 8 | tool list drifted when `attestline_semantic_audit` shipped | corrected count + tool list | founder | closed | PR this-PR |
| CA-006 | 2026-01-07 | No documented path to give a design partner a working org (no hosted instance) | hosted tier blocked on external deploy account | wrote `docs/PILOT_RUNBOOK.md` — hosted-pilot and self-host paths with provisioning, teardown, and success gates | founder | open — hosted VM still external blocker | PR this-PR |
| — | — | template row — copy above | — | — | — | — | — |

## Operating records (sample evidence for auditors)

| Date | Record | Result | Where |
|---|---|---|---|
| — | backup verification (monthly per BACKUP_RUNBOOK) | — | fill on first run |
| — | access-rights review (quarterly: org keys, GitHub perms) | — | fill on first run |
| — | internal audit | — | scheduled pre-Stage-1 |
| — | management review | — | scheduled post-internal-audit |

## Process

1. Anything that broke or failed policy → row above, root cause written
   honestly (blameless, but specific).
2. Fix lands via normal branch → PR → checks flow; `Verified by` cites the
   PR or run URL.
3. Quarterly review walks open rows; closed rows stay — they are the
   improvement record clause 10 asks for.
