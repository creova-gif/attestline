# ISO/IEC 42001 (AIMS) — layering notes

Second standard after 27001. 42001 adds an AI-management layer; Attestline's
own evidence spine is unusually well positioned for it — the product *is* an
AI-attestation/audit-trail system, so the AIMS can dogfood its own artifacts.

## What 42001 adds over 27001 (draft mapping)

- **AI policy & objectives** — document intended use, prohibited use, and
  AI-risk appetite for both the product and agent-authored code.
- **AI risk assessment** — extend RISK_REGISTER with AI-specific rows:
  hallucinated citations (already scored — `risk.py` fabricated-citation
  factor), agent-authored change review, model-drift.
- **AI system impact assessment** — impact statements per AI feature
  (attestation verdicts, risk prediction, LLM connectors).
- **Data quality & provenance** — already strong: deterministic pipeline,
  `GENERATED — UNVERIFIED` labeling, `file:line` citations, demo-seed
  markers, eval dataset v1.2.0 with pinned cases.
- **Lifecycle controls for AI** — eval harness (13/13 suite, 100% recall),
  benchmark evidence in `benchmarks/results/`, correction flywheel via
  `/v1/feedback/verdicts`.
- **Third-party AI suppliers** — LLM provider register (extension of the
  supplier list in ISMS_SCOPE.md).
- **Transparency/accountability** — audit spine is the native mechanism:
  every verdict and correction is logged; Security view publishes an honest
  egress inventory.

## Why wait for 27001 first

42001 builds on an operating management system (clauses 4–10 share the
Annex SL skeleton with 27001). Running the ISMS for ~3 months then adding
the AIMS layer is materially cheaper than parallel certification.

## What is already effectively in place

- Deterministic, citation-carrying verification pipeline (A.5 evidence model)
- Correction/feedback loop with audit-logged verdicts
- Honest-claims culture (Security view "what we don't claim")
- Benchmarked eval suite with pinned datasets and reproducible results
