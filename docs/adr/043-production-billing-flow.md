# ADR-043: Production billing flow — Stripe lifecycle, plan entitlements, Billing UI

## Status

Accepted — M62.

## Context

M57 shipped the billing *groundwork*: a plan catalog with `community`
active and `team`/`enterprise` honestly marked "planned", `Org.plan`
persisted on all three org stores, a Stripe Checkout scaffold, and a
signature-verified webhook that applied `checkout.session.completed`.
That left the commercial path unfinished: paid tiers could not be
purchased (no price ids), subscriptions had no lifecycle (cancel,
resume, downgrade, dunning were unhandled), plan quotas were advisory
only, and there was no way for a subscriber to reach Stripe's customer
portal or see their billing state. The pricing decision — Team $29/mo
self-serve, Enterprise custom via sales — was made and is now encoded.

## Decision

- **Plan catalog activated.** `team` is sellable at $29/mo
  (`price_cents_monthly=2900`) through Stripe Checkout;
  `enterprise` stays custom-priced via sales with no self-serve
  checkout. Community remains free.
- **Stripe stays SDK-free.** All Stripe calls are raw REST over
  `urllib` (checkout sessions, billing portal sessions,
  subscription `cancel_at_period_end` updates) — matching the M57
  scaffold and keeping the dependency surface unchanged.
- **Subscription webhooks are authoritative.** In addition to
  `checkout.session.completed` (which records plan intent +
  customer/subscription linkage from session metadata),
  `customer.subscription.created/updated/deleted` mirror Stripe's
  status onto the org. Entitled statuses (`active`, `trialing`,
  `past_due`) keep the paid plan; `unpaid`, `incomplete`, `canceled`,
  and `deleted` downgrade to `community`. `plan_status` and
  `cancel_at_period_end` are persisted on the org and surfaced in
  `BillingSummary` and `OrgView`.
- **New org fields on all three backends.** `stripe_customer_id`,
  `stripe_subscription_id`, `plan_status`, `cancel_at_period_end` via
  idempotent column migrations plus `OrgStore.record_billing_state`.
- **Cancellation is always at period end.** `POST /v1/billing/cancel`
  and `POST /v1/billing/resume` update the Stripe subscription;
  benefits continue until Stripe sends `customer.subscription.deleted`,
  which performs the downgrade. `POST /v1/billing/portal` links to the
  Stripe Billing Portal for self-serve payment-method/invoice/cancel
  management (org-admin gated, `return_url` must be https).
- **Plan quotas become real entitlements — only when billing is
  configured.** Effective quota = explicit org `monthly_request_quota`
  if > 0, else the plan's quota (community 10k, team 100k, enterprise
  unlimited), gated on `ATTESTLINE_STRIPE_SECRET_KEY` being set so
  self-hosted deployments without Stripe keep explicit-quota-only
  enforcement. `_enforce_quota_for_org` applies the plan quota through
  the same 429 + `quota_exceeded` audit path.
- **Fail closed, fail honest.** Every billing write path returns 503
  until `ATTESTLINE_STRIPE_*` env is configured; webhook signature
  verification (HMAC-SHA256, 300s tolerance) is unchanged; portal/
  cancel/resume return 409 when the org has no Stripe linkage.
- **UI.** Workspace gains a **Billing** view under Account: plan cards
  with the catalog, a usage-vs-quota meter, upgrade → Stripe Checkout
  (success/cancel return URLs), manage → portal, and cancel/resume
  behind an explicit confirm. Members see the state read-only.

## Consequences

- The full commercial loop is now code-complete: register org → use
  community → upgrade via Checkout → webhook confirms → plan quota
  enforced → cancel at period end → webhook downgrades.
- Deployment requires three env vars (`ATTESTLINE_STRIPE_SECRET_KEY`,
  `ATTESTLINE_STRIPE_WEBHOOK_SECRET`, `ATTESTLINE_STRIPE_PRICE_TEAM`) plus
  a Stripe webhook subscription and a $29/mo recurring Price — all
  documented in `docs/DEPLOYMENT.md` §6.
- `past_due` keeps the plan (dunning grace); a subscription that never
  recovers transitions to `unpaid`/`canceled` and downgrades — Stripe
  remains the source of truth for billing state, attestline mirrors it.
- No card data ever touches attestline — Checkout and the portal are
  Stripe-hosted (SAQ A scope).
