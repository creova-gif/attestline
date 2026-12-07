# ADR-025: Feedback Ingest — Verbatim Source Artifacts

## Status

Accepted — M44.

## Context

The traceability chain starts at customer evidence, but entering feedback
one `create` at a time makes the Source end of the graph impractical to
populate. The directive's research-repository module (JPD insights, Dovetail
tags, Canny votes) needs bulk ingest — and the moat only holds if ingested
items land as *verbatim* source artifacts, not AI-rewritten summaries.

## Decision

`src/attestline/ingest.py` parses feedback files into `{title, body, attrs}`
items — a pure function, no store dependency, so API and CLI share one
semantics:

- **`markdown`/`text`** — bullets (`-`/`*`/`+`), numbered items, and bare
  lines each become an item; `#`/`##` headings attach a `section` attr to
  the items beneath them.
- **`json`** — a list of strings, a list of objects (`title`/`text`,
  `body`, `attrs` — extra keys fold into attrs), or `{"feedback": [...]}`.
- **`csv`** — `title` (or `feedback`) column required; `body`/`detail`
  optional; every other column becomes an attr (channel, account, votes…).

Ingested items become **`source` artifacts** with `created_by: "ingest"`
and an `ingest_format` attr (plus `ingested_from` filename on the CLI) —
provenance is structural, not prose. Title/body come verbatim from the
file; nothing is summarized or fabricated. Caps: 1000 items / 500-char
titles / 200KB bodies per ingest, matching `ArtifactCreateRequest` limits.

- `POST /v1/artifacts/ingest` (`format`, `content`, `product`) — same
  org-scoping as create (org keys bind; admin via `org_id`), 422 on parse
  failure, audits `artifact_ingested` with count + format.
- `attestline artifacts ingest --file <path>` — format inferred from the
  extension (`--format` overrides), prints created ids, `--json` for
  scripting.

## Consequences

- Parse failures are all-or-reporting: the API validates the whole file
  before creating anything; a mid-batch store failure surfaces the error
  (partial creates are possible and visible via the audit event count).
- Item splitting is deliberately dumb — one line/row/element = one item.
  Smarter segmentation (thread grouping, dedupe, theme extraction) is the
  Insight layer's job, not ingest's.
