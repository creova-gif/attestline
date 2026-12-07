# ADR-038: Billing Groundwork — Plan Catalog + Stripe Scaffold

## Status

Accepted — M57.

## Context

P4 calls for Stripe billing, but PRODUCT_REQUIREMENTS explicitly gates it
on business decisions (pricing tiers, plan structure) that do not exist
yet — and the marketing site (ADR-037) publicly commits to "Planned — no
fake checkout." Shipping a half-real billing path would violate the
repo's honesty rules; shipping nothing leaves the metering work (M40,
ADR-021) without a plan layer to hang off.

## Decision

`src/attestline/billing.py` adds the groundwork without pretending:

- **Plan catalog in code** — `PLANS` defines `community` (active, $0),
  `team`, and `enterprise` (both `billing_status="planned"`,
  `price_cents_monthly=None`). Planned tiers carry feature/quota
  descriptions but no invented prices; `billing_summary` degrades an
  unknown stored plan id to `community` rather than raising on reads.
- **`Org.plan`** — new field on all three `OrgStore` backends
  (file JSON, SQLite, Postgres with idempotent `ALTER TABLE`), set via
  `OrgStore.set_plan`, `attestline orgs set-plan`, and checkout webhooks.
- **Checkout via Stripe REST, no SDK** — `create_checkout_session`
  POSTs form-encoded to `api.stripe.com` only when
  `ATTESTLINE_STRIPE_SECRET_KEY` and `ATTESTLINE_STRIPE_PRICE_<PLAN>` are
  configured; success/cancel URLs must be https. Every unconfigured or
  planned-tier path fails closed with `BillingError`.
- **Webhook signature verification** — `verify_stripe_signature`
  implements the documented `Stripe-Signature` HMAC-SHA256 scheme with
  timestamp tolerance and constant-time compare;
  `checkout.session.completed` applies `metadata.org_id`/`plan_id` via
  `set_plan`.

API surface: `GET /v1/billing/plans` (public catalog),
`GET /v1/billing/summary` (org-scoped usage+plan),
`POST /v1/billing/checkout` (deployment-admin or org-admin key; 503 when
unconfigured), `POST /v1/billing/webhook` (signature-gated; 503 when
`ATTESTLINE_STRIPE_WEBHOOK_SECRET` unset).

Plan quotas are **advisory**: `billing_summary` reports
`plan_request_quota` alongside the org's enforced
`monthly_request_quota`, but enforcement stays on the explicit org quota
until pricing decisions land — no silent behavior change for existing
orgs.

## Consequences

- When pricing is decided, the remaining work is Stripe-side only:
  create Products/Prices, set the `ATTESTLINE_STRIPE_*` env vars, flip
  `team`/`enterprise` to `billing_status="active"` with real prices.
- No new dependency; the Stripe call is one urllib POST, consistent with
  the keelway gateway client (ADR-032).
- Webhook applies plan changes only — subscription lifecycle events
  (`invoice.payment_failed`, cancellation) are intentionally unhandled
  until dunning policy is decided.
