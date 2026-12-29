# PR Review Log — Attestline

Register of pull requests: status, checks, reviewers, outcome.
Per the completion directive, substantial work lands via reviewable PRs.

| PR | Title | Author | Checks | Review | Outcome |
|---|---|---|---|---|---|
| #241 | docs: state the verification product line | agent | all 5 green post-rebase | spine claim verified in `pg_artifacts.py`/`audit_log.py` | **merged** `e552ba0` |
| #245 | deps-dev: typescript 7.0.2 → 7.1.2 (ui) | dependabot | all 5 green post-rebase | — | **merged** `5108493` |
| #244 | deps: next 16.5.1 → 16.5.3 (ui) | dependabot | all 5 green post-rebase | — | **merged** `64f8cb4` |
| #243 | deps: action-gh-release 3.0.5 → 3.1.0 | dependabot | all 5 green post-rebase | — | **merged** `2ec6bb9` |
| #242 | deps: upload-pages-artifact 5.0.0 → 5.0.1 | dependabot | all 5 green post-rebase | — | **merged** `2742019` |
| #240 | deps-dev: @types/node 26.6.11 → 26.6.12 | dependabot | recreated, all 5 green | — | **merged** `0dc2b0b` |
| #239 | deps-dev: @types/react 19.3.3 → 19.3.4 | dependabot | all 5 green post-rebase | — | **merged** `43615db` |
| #247 | fix(ui): raise muted marketing text to WCAG AA contrast | agent | all 5 green | computed 5.1:1 + rendered check | **merged** `7047d2e` |
| #248 | docs: DESIGN.md design-system capture + early traction pack | agent | all 5 green | claims verified vs tokens.css/demo.py/feedback.py | **merged** `0e1c89b` |
| #249 | docs: ISO 27001 compliance prep suite | agent | all 5 green | 93-control SoA verified, all cited artifacts exist | **merged** `0050629` |
| #250 | feat: org dissolution + compliance closeout docs | agent | all 5 green | 77 tests pass incl. 5 new; ruff+mypy clean; SoA updated to shipped reality | **merged** `882238d` |
| #246 | docs: release governance suite (tracker, ARCHITECTURE, SYSTEM_DESIGN, DATABASE_DESIGN, OPERATIONS, this log) | agent | all 5 green | self-review checklist below | **merged** `7255c53` |

## Notes

- The two `Vercel – *` checks fail on every PR — the Vercel account is
  blocked on billing (402), a documented external blocker. They are
  excluded from any required-check set until the account is restored.
- Pre-`05d9002` check runs are stale: main was red on ruff linting
  deliberately-broken eval fixtures; rebased PRs re-run clean.
- Direct-to-main pushes (`70e968c`, `05d9002`, `59ebe91`, `b29a854`,
  `6eb6917`, `c036f23`, `1bbd5e4`) predate this governance policy; branch
  protection is being enabled so the PR flow is enforced, not customary.

## Self-review checklist (applied to each agent PR)

- [x] Complete diff inspected
- [x] No secrets/PII added
- [x] Docs claims match verified repo state (modules, tables, env vars)
- [x] No behavior changes in a docs-only PR
- [x] CI green before merge
