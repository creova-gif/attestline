# PRD: Billing API (aligned baseline)

References `ADR-001` (`docs/adr/001-contract-first.md:1`).

## Current State
- Models defined in `app/models.py:4` and `app/models.py:12`.
- Routes implemented in `app/routes.py:8` and `app/routes.py:18`.

## Contract Specifications
- `SubscriptionPlan.plan_id: str`
- `SubscriptionPlan.org_id: str`
- `SubscriptionPlan.monthly_price_cents: int`
- `SubscriptionPlan.seat_limit: int`
- `SubscriptionPlan.is_active: bool`
- `DriftWebhookPayload.repo_full_name: str`
- `DriftWebhookPayload.pr_number: int`
- `DriftWebhookPayload.commit_sha: str`
- `GET /api/v1/plans/{plan_id}`
- `POST /api/v1/webhooks/github`

## Acceptance Criteria
1. Card: `protects=plan lookup and webhook ingestion; fails_when=schema drift; no_claim=live Stripe webhook signature verification`

## Rollback Plan
- Revert webhook router registration.
