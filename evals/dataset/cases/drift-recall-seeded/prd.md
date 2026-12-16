# PRD: Billing and GitHub drift webhook

References `ADR-001` (`docs/adr/001-contract-first.md:1`).

## Current State
- Models defined in `app/models.py:4` and `app/models.py:12`.
- Routes implemented in `app/routes.py:8` and `app/routes.py:18`.
- Legacy billing helper in `app/nonexistent_service.py:44` and `app/models.py:999`.

## Contract Specifications
- `SubscriptionPlan.plan_id: str`
- `SubscriptionPlan.org_id: str`
- `SubscriptionPlan.monthly_price_cents: float`
- `SubscriptionPlan.billing_cycle: str`
- `AuditLogEntry.event_id: str`
- `GET /api/v1/plans/{plan_id}`
- `PUT /api/v1/webhooks/github`
- `DELETE /api/v1/plans/{plan_id}`

## Acceptance Criteria
1. Card: `protects=plan lookup and webhook ingestion; fails_when=schema drift or 422 payload error; no_claim=live Stripe webhook signature verification`

## Out of Scope
- Multi-currency tax calculation.

## Rollback Plan
- Revert webhook router registration and fall back to CLI drift check.
