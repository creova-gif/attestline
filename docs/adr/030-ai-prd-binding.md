# ADR-030: AI PRD Binding — Drafts From the Evidence Graph

## Status

Accepted — M49.

## Context

The directive calls for AI-generated, editable PRDs — and the artifact
graph now holds exactly the raw material: sources, insights,
opportunities, requirements, releases, decisions, each with typed
evidence links. The risk to design around: an LLM asked to "write a
PRD" will invent requirements, metrics, and file references. The
moat-compatible approach is to make fabrication *structurally
impossible* — the draft is rendered from stored artifacts and their
real links; the model may only narrate.

## Decision

`src/attestline/prd.py` `draft_prd` renders org artifacts into PRD
markdown:

- Sections per kind (insights → opportunities → requirements → roadmap
  → experiments → releases → decisions → sources), each item showing
  title, body, attrs, and its evidence links marked `verified` or
  `inferred` from `verified_at`.
- `method: deterministic` is the default and always correct.
- `use_llm`/`--llm` supplies an `LLMClient` whose output replaces
  **only** the executive summary, prompted strictly from a computed
  facts block (counts, titles, verified-link totals). LLM failure falls
  back to deterministic; `method` stamps which path produced the draft.

Surfaces: `GET /v1/prd/draft?product=&org_id=&use_llm=` and
`attestline prd draft [--product] [--llm] [--out FILE] [--json]`.

## Consequences

- Every claim in the draft traces to a stored artifact and its stored
  links — the same evidence-native guarantee as the rest of the graph.
- "Editable" is satisfied by construction: the markdown is plain text
  the user edits; sections are regenerable on demand.
- LLM adds narration, never facts — the facts block contains only
  computed counts and titles, and the system prompt forbids invention.
