from app.models import DriftWebhookPayload, SubscriptionPlan
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")


@router.get("/plans/{plan_id}", response_model=SubscriptionPlan)
async def get_plan(plan_id: str) -> SubscriptionPlan:
    return SubscriptionPlan(
        plan_id=plan_id,
        org_id="org_1",
        monthly_price_cents=2900,
    )


@router.post("/webhooks/github")
async def handle_github_webhook(payload: DriftWebhookPayload) -> dict[str, str]:
    return {"status": "queued"}
