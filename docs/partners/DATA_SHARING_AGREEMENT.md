# Design-Partner Data-Sharing Agreement (Template)

> **Status**: template for counsel review — not legal advice. Bracketed fields
> must be completed per partner before use.

This template governs what a design partner shares with [CREOVA / attestline
operator] ("Attestline") when they participate in the verdict-feedback
program. It exists because Attestline's architecture is **local-first and
opt-in**: nothing leaves the partner's machine unless the partner exports or
submits it. This agreement makes that boundary explicit and contractual.

## 1. What the partner shares

The only artifact transmitted is the schema-versioned export document
(`attestline.finding-verdicts/1`) produced by `attestline verdict --export` and
submitted by `attestline verdict --submit`. Each label in that document
contains at most:

| Field | Content |
|---|---|
| `fingerprint` | 16-hex opaque finding identifier (not reversible to code) |
| `verdict` | One of `true_positive`, `false_positive`, `wont_fix`, `fixed`, `duplicate` |
| `exception_category` | Optional taxonomy tag (e.g. `generated_code`, `outdated_spec`) |
| `note` | Free-text reviewer note authored by the partner (max 1000 chars) |
| `timestamp` | When the verdict was recorded |
| `drift_category` | Finding class (e.g. `fabricated_citation`, `method_mismatch`) |
| `spec_reference` | Repository-relative path/line the spec cites |
| `code_citation` | Repository-relative path/line the finding cites, if any |

**Not shared**: source file contents, spec/PRD text, repository names,
directory trees outside the cited relative paths, credentials, environment
data, or any other machine state. `spec_reference`/`code_citation` are
relative file paths and line numbers — metadata about the repo's shape, never
its contents.

## 2. How sharing happens (mechanical guarantees)

- Transmission occurs **only** via `attestline verdict --submit`, an explicit
  command the partner runs after reviewing the identical document produced by
  `--export`. There is no background telemetry, no automatic upload, and no
  implicit sharing on any other CLI path.
- Submissions authenticate with a partner-issued API token/org key and are
  stored partitioned by organization.
- The partner can verify exactly what Attestline holds at any time via
  `GET /v1/feedback/verdicts`, which returns the submitting organization's own
  records — nothing more.
- Each accepted submission is recorded in an append-only audit event carrying
  counts, histograms, and a SHA-256 digest — proof without payload.

## 3. What Attestline does with it

- Aggregates verdict/exception-category distributions to improve drift-signal
  precision and the exception taxonomy.
- **Does not** train models on partner labels, sell or share partner data
  with third parties, or commingle records across organizations.
- Retains submissions for the pilot duration `[N months]` unless the partner
  requests earlier deletion.

## 4. Partner rights

- **Inspect before sending**: `--export` produces the byte-identical document
  that `--submit` transmits.
- **Verify after sending**: the GET endpoint returns the partner's own stored
  records.
- **Withdraw**: written request to `[contact]` deletes the partner's org-
  scoped records within `[30 days]`; deletion is confirmed in writing.
- **Portability**: records are returned as the same JSON document format the
  partner submitted — no proprietary lock-in.

## 5. Telemetry

Attestline collects **no telemetry by default**. If a future build adds opt-in
telemetry, it will be covered by a separate consent clause listing the exact
event fields; absence of that consent means nothing is collected.

## 6. Signature block

Partner: `________________`  Attestline: `________________`
Date: `________________`     Pilot window: `________________`
