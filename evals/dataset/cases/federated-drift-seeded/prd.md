# PRD: Federated order surface

## Current State
- API models in `api/app/models.py:4`, API routes in `api/app/routes.py:8`.
- Web cart model in `web/src/cart.py:4`.
- Refund endpoint in `api/app/payments.py:3`.

## Contract Specifications
- `Order.order_id: str`
- `Order.total: int`
- `Order.currency: str`
- `CartItem.sku: str`
- `CartItem.qty: int`
- `CartItem.unit_price_cents: int`
- `GET /api/v1/orders/{order_id}`
- `POST /api/v1/refunds`

## Acceptance Criteria
1. Card: `protects=cross-repo contract alignment; fails_when=field or route drift across the federation; no_claim=shared proto schemas`

## Rollback Plan
- Roll back the api deployment; web cart surface is flag-independent.
