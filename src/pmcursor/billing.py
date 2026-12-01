"""Plan catalog and Stripe billing scaffold (M57).

Honest-by-construction billing groundwork:

- :data:`PLANS` is the in-code plan catalog. Only ``community`` is
  ``billing_status="active"``; paid tiers are ``"planned"`` until pricing is
  decided — the marketing site says so and this catalog does not pretend
  otherwise.
- Checkout sessions are created through the Stripe REST API (no SDK
  dependency) only when ``PMCURSOR_STRIPE_SECRET_KEY`` and a per-plan price
  id (``PMCURSOR_STRIPE_PRICE_<PLAN>``) are configured; otherwise every
  billing write path fails closed.
- Webhook signature verification implements the documented
  ``Stripe-Signature`` scheme (HMAC-SHA256 over ``"{t}.{payload}"``) so the
  endpoint never trusts an unsigned body.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from .tenancy import Org, OrgRegistryError, OrgStore

_STRIPE_API = "https://api.stripe.com/v1"
_CHECKOUT_SESSION_PATH = "/checkout/sessions"
_WEBHOOK_TOLERANCE_SECONDS = 300


class BillingError(Exception):
    """Raised when a billing operation cannot be completed honestly."""


class Plan(BaseModel):
    """A sellable (or planned) plan tier."""

    id: str
    name: str
    description: str
    price_cents_monthly: int | None
    billing_status: Literal["active", "planned"]
    # Advisory quota surfaced in billing summaries. 0 = unlimited. Plan
    # quotas are reported, not enforced — enforcement remains the org's
    # explicit ``monthly_request_quota`` until pricing lands.
    monthly_request_quota: int = 0
    features: list[str] = []


PLANS: dict[str, Plan] = {
    plan.id: plan
    for plan in (
        Plan(
            id="community",
            name="Community",
            description="Free tier for evaluation and small teams.",
            price_cents_monthly=0,
            billing_status="active",
            monthly_request_quota=10_000,
            features=[
                "Artifact store and verified evidence links",
                "Drift audit, scoring, freshness, readiness",
                "Onboarding checklist and demo workspace",
            ],
        ),
        Plan(
            id="team",
            name="Team",
            description="Planned paid tier — pricing not yet decided.",
            price_cents_monthly=None,
            billing_status="planned",
            monthly_request_quota=100_000,
            features=[
                "Everything in Community",
                "Higher metered-request quota",
                "Priority support",
            ],
        ),
        Plan(
            id="enterprise",
            name="Enterprise",
            description="Planned custom tier — contact sales.",
            price_cents_monthly=None,
            billing_status="planned",
            monthly_request_quota=0,
            features=[
                "Everything in Team",
                "Unlimited metered requests",
                "SSO/SAML, audit log, dedicated support",
            ],
        ),
    )
}

DEFAULT_PLAN_ID = "community"


class BillingSummary(BaseModel):
    """Billing view for one org: plan + metered usage for the period."""

    org_id: str
    plan: Plan
    usage_period: str
    usage_count: int
    monthly_request_quota: int
    plan_request_quota: int


def get_plan(plan_id: str) -> Plan:
    """Look up a plan by id; raises :class:`BillingError` if unknown."""
    plan = PLANS.get(plan_id)
    if plan is None:
        raise BillingError(
            f"unknown plan {plan_id!r}; known plans: {sorted(PLANS)}"
        )
    return plan


def list_plans() -> list[Plan]:
    """All catalog plans, ordered community → enterprise."""
    order = {"community": 0, "team": 1, "enterprise": 2}
    return sorted(PLANS.values(), key=lambda p: order.get(p.id, 99))


def billing_summary(org: Org) -> BillingSummary:
    """Project an org's plan and current-period usage into a summary."""
    plan = PLANS.get(org.plan)
    if plan is None:
        # Stored plan ids are not guaranteed to remain in the catalog
        # (catalog evolves); degrade honestly to community rather than
        # raising on a read path.
        plan = PLANS[DEFAULT_PLAN_ID]
    return BillingSummary(
        org_id=org.org_id,
        plan=plan,
        usage_period=org.usage_period,
        usage_count=org.usage_count,
        monthly_request_quota=org.monthly_request_quota,
        plan_request_quota=plan.monthly_request_quota,
    )


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def stripe_secret_key() -> str | None:
    """Configured Stripe secret key, or ``None`` when billing is off."""
    return _env("PMCURSOR_STRIPE_SECRET_KEY") or None


def stripe_webhook_secret() -> str | None:
    return _env("PMCURSOR_STRIPE_WEBHOOK_SECRET") or None


def stripe_price_id(plan_id: str, *, environ: dict[str, str] | None = None) -> str | None:
    """Stripe price id for a plan via ``PMCURSOR_STRIPE_PRICE_<PLAN>``."""
    env = environ if environ is not None else dict(os.environ)
    normalized = "".join(
        c if c.isascii() and c.isalnum() else "_" for c in plan_id.upper()
    )
    return env.get(f"PMCURSOR_STRIPE_PRICE_{normalized}") or None


class _HttpJson(Protocol):
    def __call__(
        self, url: str, *, data: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]: ...


def _default_http_json(
    url: str, *, data: bytes, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")  # noqa: S310 — fixed api.stripe.com host
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            return resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _validate_checkout_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise BillingError("checkout URLs must be absolute https:// URLs")


def create_checkout_session(
    plan_id: str,
    org_id: str,
    *,
    success_url: str,
    cancel_url: str,
    environ: dict[str, str] | None = None,
    http: _HttpJson | None = None,
    timeout: float = 15.0,
) -> str:
    """Create a Stripe Checkout Session; returns the hosted checkout URL.

    Fails closed: unconfigured secret key or missing price id raises
    :class:`BillingError` before any network call. ``success_url`` /
    ``cancel_url`` must be https — Stripe redirects the buyer's browser
    there, so plaintext redirects are refused.
    """
    env = environ if environ is not None else dict(os.environ)
    secret = env.get("PMCURSOR_STRIPE_SECRET_KEY", "").strip()
    if not secret:
        raise BillingError(
            "Stripe is not configured: set PMCURSOR_STRIPE_SECRET_KEY "
            "and PMCURSOR_STRIPE_PRICE_<PLAN>"
        )
    plan = get_plan(plan_id)
    if plan.billing_status != "active":
        raise BillingError(
            f"plan {plan_id!r} is {plan.billing_status}; checkout is not "
            "available for planned tiers"
        )
    price_id = stripe_price_id(plan_id, environ=env)
    if not price_id:
        raise BillingError(
            f"no Stripe price configured for plan {plan_id!r}: set "
            f"PMCURSOR_STRIPE_PRICE_{plan_id.upper()}"
        )
    _validate_checkout_url(success_url)
    _validate_checkout_url(cancel_url)

    form = {
        "mode": "subscription",
        "success_url": success_url,
        "cancel_url": cancel_url,
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "metadata[org_id]": org_id,
        "metadata[plan_id]": plan_id,
        "subscription_data[metadata][org_id]": org_id,
        "subscription_data[metadata][plan_id]": plan_id,
    }
    body = urllib.parse.urlencode(form).encode("utf-8")
    request = http or _default_http_json
    status, raw = request(
        f"{_STRIPE_API}{_CHECKOUT_SESSION_PATH}",
        data=body,
        headers={
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        timeout=timeout,
    )
    if status != 200:
        raise BillingError(f"Stripe checkout session failed (HTTP {status})")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BillingError("Stripe returned a non-JSON checkout response") from exc
    url = payload.get("url") if isinstance(payload, dict) else None
    if not isinstance(url, str) or not url.startswith("https://"):
        raise BillingError("Stripe checkout response missing a valid url")
    return url


def verify_stripe_signature(
    payload: bytes,
    sig_header: str,
    secret: str,
    *,
    tolerance_seconds: int = _WEBHOOK_TOLERANCE_SECONDS,
    now: float | None = None,
) -> bool:
    """Verify a ``Stripe-Signature`` header against the raw request body.

    Scheme: ``t=<unix>,v1=<hex hmac-sha256 of "{t}.{payload}">``. Any
    ``v1`` candidate matching within the timestamp tolerance passes.
    """
    if not secret or not sig_header:
        return False
    timestamp: str | None = None
    signatures: list[str] = []
    for part in sig_header.split(","):
        key, _, value = part.strip().partition("=")
        if key == "t":
            timestamp = value
        elif key == "v1":
            signatures.append(value)
    if timestamp is None or not signatures:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    current = time.time() if now is None else now
    if abs(current - ts) > tolerance_seconds:
        return False
    expected = hmac.new(
        secret.encode("utf-8"),
        timestamp.encode("ascii") + b"." + payload,
        hashlib.sha256,
    ).hexdigest()
    return any(
        hmac.compare_digest(expected, sig) for sig in signatures
    )


def apply_checkout_completed(
    event: dict[str, Any], registry: OrgStore
) -> str:
    """Apply a verified ``checkout.session.completed`` event.

    Reads ``metadata.org_id`` / ``metadata.plan_id`` and sets the org's
    plan. Returns the org_id. Raises :class:`BillingError` on malformed
    events; unknown orgs surface the registry's error.
    """
    if event.get("type") != "checkout.session.completed":
        raise BillingError(
            f"unsupported event type {event.get('type')!r}"
        )
    data = event.get("data")
    obj = data.get("object") if isinstance(data, dict) else None
    metadata = obj.get("metadata") if isinstance(obj, dict) else None
    if not isinstance(metadata, dict):
        raise BillingError("checkout.session.completed missing metadata")
    org_id = metadata.get("org_id")
    plan_id = metadata.get("plan_id")
    if not isinstance(org_id, str) or not org_id:
        raise BillingError("checkout session metadata missing org_id")
    if not isinstance(plan_id, str) or not plan_id:
        raise BillingError("checkout session metadata missing plan_id")
    get_plan(plan_id)  # raises BillingError for unknown plans
    try:
        registry.set_plan(org_id, plan_id)
    except OrgRegistryError as exc:
        raise BillingError(str(exc)) from exc
    return org_id
