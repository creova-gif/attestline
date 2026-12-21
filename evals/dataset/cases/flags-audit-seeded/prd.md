# PRD: Checkout flag rollout

## Flags
- `flag:checkout.new-pricing`
- `flag:checkout.express`
- `flag:alerts.digest`
- `flag:checkout.smart-retry`

## Rollback Plan
- Rollback by disabling every declared flag in the flag console (kill-switch on the provider dashboard).
