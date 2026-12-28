# Verdict collection path — recorded dogfood run

Recorded artifacts for the `verdict --submit` → `POST /v1/feedback/verdicts` →
`VerdictSubmissionStore` → `GET /v1/feedback/verdicts` collection loop.

## Provenance (honest tier)

- **Environment tier**: `laboratory` (see `docs/evaluation/EVALUATION_METHODOLOGY.md`)
- **Subject**: `evals/dataset/cases/drift-recall-seeded` — the seeded eval corpus
  case, a real repository fixture with real drift findings (7 findings, 8 parsed
  spec contracts, alignment score 64).
- **Reviewer**: self-dogfood (maintainer), **not** an external design partner.
  This evidences that the collection pipeline works end-to-end on real findings
  at real scale; it does **not** satisfy the M4 gate, which requires an
  *authorized external partner* submission.
- **Recorded**: 2026-12-23, attestline @ `e0a960a`.

## What ran

1. `attestline serve` on `127.0.0.1:8123` with `ATTESTLINE_VERDICT_STORE` and
   `ATTESTLINE_API_TOKEN` set (collection store enabled, token auth exercised).
2. `attestline drift --prd <case>/prd.md --repo <case>/repo --json`
   → `drift-report.json` (7 findings across fabricated_citation, type_mismatch,
   missing_field, missing_model, method_mismatch).
3. `attestline verdict --from-drift drift-report.json --index N ...` × 7 —
   labeled with a realistic reviewer mix: 3× `true_positive`, 2×
   `false_positive` (`intentional_divergence`, `generated_code`), 1× `wont_fix`
   (`outdated_spec`), 1× `fixed` → `local-verdict-store.jsonl`.
4. `attestline verdict --export --format json` → `verdict-export.json`
   (`attestline.finding-verdicts/1`, 7 labels) — the exact document a partner
   reviews before sharing.
5. `attestline verdict --submit --api-url http://127.0.0.1:8123 --api-token …`
   → `accepted=7`, org `default`.
6. `GET /v1/feedback/verdicts` → `collection-get.json` — the submitter-visible
   record: all 7 labels round-trip losslessly (fingerprints identical to the
   export document, free-text notes including an em-dash intact), verdict and
   exception-category histograms computed server-side.

## Disclosure note

Labels carry `spec_reference` / `code_citation` — repository-relative file
paths and line numbers — in addition to fingerprints, verdicts, exception
categories, notes, and timestamps. No file contents or spec text are included.
This is disclosed in the data-sharing agreement template
(`docs/partners/DATA_SHARING_AGREEMENT.md`).

## Reproduce

```bash
# server side (store + token required)
ATTESTLINE_VERDICT_STORE=/tmp/subs.jsonl ATTESTLINE_API_TOKEN=<t> \
  attestline serve --host 127.0.0.1 --port 8123

# reviewer side
attestline drift --prd evals/dataset/cases/drift-recall-seeded/prd.md \
  --repo evals/dataset/cases/drift-recall-seeded/repo --json > drift-report.json
attestline verdict --from-drift drift-report.json --index 0 \
  --verdict true_positive --note "…" --store local-verdicts.jsonl
attestline verdict --export --format json --store local-verdicts.jsonl
attestline verdict --submit --api-url http://127.0.0.1:8123 \
  --api-token <t> --store local-verdicts.jsonl
curl -H "Authorization: Bearer <t>" \
  http://127.0.0.1:8123/v1/feedback/verdicts
```
