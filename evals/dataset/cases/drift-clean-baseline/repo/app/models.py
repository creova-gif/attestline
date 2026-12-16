from pydantic import BaseModel, Field


class SubscriptionPlan(BaseModel):
    plan_id: str
    org_id: str
    monthly_price_cents: int
    seat_limit: int = Field(default=10)
    is_active: bool = True


class DriftWebhookPayload(BaseModel):
    repo_full_name: str
    pr_number: int
    commit_sha: str
