# PRD: Checkout funnel telemetry

## Current State
- Analytics emitters live in `app/analytics.py:4` and `app/analytics.py:12`.
- Funnel aggregation worker in `app/funnel_worker.py:12` and `app/analytics.py:88`.

## Contract Specifications
- `telemetry:checkout.completed(plan_id, amount_cents)`
- `telemetry:signup.started(source, referrer)`
- `telemetry:alerts.delivered(channel)`

## Acceptance Criteria
1. Card: `protects=funnel event fidelity; fails_when=missing events or dropped properties; no_claim=warehouse schema validation`

## Rollback Plan
- Disable event emission behind a config flag.
