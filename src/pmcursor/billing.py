"""Plan catalog, Stripe checkout, customer portal, and subscription
lifecycle webhooks.

Billing is honest-by-construction:

- :data:`PLANS` is the in-code plan catalog. ``community`` is the free
  tier, ``team`` is the self-serve paid tier ($29/mo), and ``enterprise``
  is custom-priced via sales — its ``billing_status`` stays ``"planned"``
  so no code path pretends a self-serve checkout exists for it.
- Checkout sessions, billing-portal sessions, and subscription updates
  are created through the Stripe REST API (no SDK dependency) only when
  ``PMCURSOR_STRIPE_SECRET_KEY`` and the relevant price/customer ids are
  configured; every billing write path fails closed otherwise.
- Webhook signature verification implements the documented
  ``Stripe-Signature`` scheme (HMAC-SHA256 over ``"{t}.{payload}"``) so
  the endpoint never trusts an unsigned body.
- Entitlement is event-driven: ``checkout.session.completed`` records
  the buyer's plan intent + Stripe linkage, and
  ``customer.subscription.*`` events mirror Stripe's authoritative
  subscription status onto the org. A subscription in a non-entitled
  status (``incomplete``, ``unpaid``, ``canceled``, …) downgrades the
  org to ``community`` — Stripe remains the source of truth.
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
_BILLING_PORTAL_SESSION_PATH = "/billing_portal/sessions"
_WEBHOOK_TOLERANCE_SECONDS = 300

# Subscription statuses that keep paid-plan benefits. ``past_due`` stays
# entitled while Stripe retries the invoice (dunning); ``unpaid`` and
# terminal states do not.
_ENTITLED_STATUSES = frozenset({"active", "trialing", "past_due"})
_SUBSCRIPTION_EVENT_TYPES = frozenset(
    {
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    }
)


class BillingError(Exception):
    """Raised when a billing operation cannot be completed honestly."""


class Plan(BaseModel):
    """A sellable (or planned) plan tier."""

    id: str
    name: str
    description: str
    price_cents_monthly: int | None
    billing_status: Literal["active", "planned"]
    # Requests per UTC month included before the org's explicit quota
    # applies. 0 = unlimited. An org's ``monthly_request_quota`` > 0 is an
    # explicit override; otherwise this plan quota is enforced.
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
                "10,000 metered requests / month",
            ],
        ),
        Plan(
            id="team",
            name="Team",
            description="For teams shipping together — $29/month.",
            price_cents_monthly=2900,
            billing_status="active",
            monthly_request_quota=100_000,
            features=[
                "Everything in Community",
                "100,000 metered requests / month",
                "Priority support",
            ],
        ),
        Plan(
            id="enterprise",
            name="Enterprise",
            description="Custom pricing — SSO, audit log, dedicated support.",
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
    """Billing view for one org: plan, subscription state, and usage."""

    org_id: str
    plan: Plan
    usage_period: str
    usage_count: int
    monthly_request_quota: int
    plan_request_quota: int
    # Raw Stripe subscription status mirrored by webhooks ("" = no
    # subscription observed yet); drives the UI's subscription banner.
    plan_status: str = ""
    # True while Stripe has scheduled cancellation at period end — the
    # org keeps benefits until ``customer.subscription.deleted`` arrives.
    cancel_at_period_end: bool = False
    # Whether Stripe linkage exists — gates the portal/cancel actions.
    has_stripe_customer: bool = False
    has_stripe_subscription: bool = False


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


def _plan_for_org(org: Org) -> Plan:
    plan = PLANS.get(org.plan)
    if plan is None:
        # Stored plan ids are not guaranteed to remain in the catalog
        # (catalog evolves); degrade honestly to community rather than
        # raising on a read path.
        plan = PLANS[DEFAULT_PLAN_ID]
    return plan


def billing_summary(org: Org) -> BillingSummary:
    """Project an org's plan, subscription state, and usage into a summary."""
    plan = _plan_for_org(org)
    return BillingSummary(
        org_id=org.org_id,
        plan=plan,
        usage_period=org.usage_period,
        usage_count=org.usage_count,
        monthly_request_quota=org.monthly_request_quota,
        plan_request_quota=plan.monthly_request_quota,
        plan_status=org.plan_status,
        cancel_at_period_end=org.cancel_at_period_end,
        has_stripe_customer=bool(org.stripe_customer_id),
        has_stripe_subscription=bool(org.stripe_subscription_id),
    )


def effective_request_quota(org: Org) -> int:
    """Monthly request quota actually enforced for an org.

    An explicit ``monthly_request_quota`` > 0 is an admin override and
    wins; otherwise the org's plan quota applies (0 = unlimited). This
    is what makes plan tiers real entitlements rather than labels.
    """
    if org.monthly_request_quota > 0:
        return org.monthly_request_quota
    return _plan_for_org(org).monthly_request_quota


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


def _plan_for_price_id(price_id: str) -> str | None:
    """Inverse of :func:`stripe_price_id` — which plan owns this price."""
    for plan in PLANS.values():
        if stripe_price_id(plan.id) == price_id:
            return plan.id
    return None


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


def _validate_redirect_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise BillingError("billing URLs must be absolute https:// URLs")


def _stripe_secret(environ: dict[str, str] | None) -> str:
    env = environ if environ is not None else dict(os.environ)
    secret = env.get("PMCURSOR_STRIPE_SECRET_KEY", "").strip()
    if not secret:
        raise BillingError(
            "Stripe is not configured: set PMCURSOR_STRIPE_SECRET_KEY "
            "and PMCURSOR_STRIPE_PRICE_<PLAN>"
        )
    return secret


def _stripe_post(
    path: str,
    form: dict[str, str],
    *,
    secret: str,
    http: _HttpJson | None,
    timeout: float,
    error_label: str,
) -> dict[str, Any]:
    """POST a form to the Stripe API; returns the decoded JSON object."""
    body = urllib.parse.urlencode(form).encode("utf-8")
    request = http or _default_http_json
    status, raw = request(
        f"{_STRIPE_API}{path}",
        data=body,
        headers={
            "Authorization": f"Bearer {secret}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        timeout=timeout,
    )
    if status != 200:
        raise BillingError(f"{error_label} failed (HTTP {status})")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BillingError(f"{error_label} returned a non-JSON response") from exc
    if not isinstance(payload, dict):
        raise BillingError(f"{error_label} returned an unexpected payload")
    return payload


def _stripe_id(value: Any) -> str:
    """Extract an id from a Stripe field that may be a string or an
    expanded object."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        inner = value.get("id")
        if isinstance(inner, str):
            return inner
    return ""


def create_checkout_session(
    plan_id: str,
    org_id: str,
    *,
    success_url: str,
    cancel_url: str,
    customer_id: str | None = None,
    environ: dict[str, str] | None = None,
    http: _HttpJson | None = None,
    timeout: float = 15.0,
) -> str:
    """Create a Stripe Checkout Session; returns the hosted checkout URL.

    Fails closed: unconfigured secret key, a non-active plan, or a
    missing price id raises :class:`BillingError` before any network
    call. ``success_url`` / ``cancel_url`` must be https — Stripe
    redirects the buyer's browser there, so plaintext redirects are
    refused. ``customer_id`` reuses an existing Stripe customer so a
    resubscribe does not fork a duplicate customer record.
    """
    secret = _stripe_secret(environ)
    plan = get_plan(plan_id)
    if plan.billing_status != "active":
        raise BillingError(
            f"plan {plan_id!r} is {plan.billing_status}; checkout is not "
            "available for planned tiers"
        )
    price_id = stripe_price_id(plan_id, environ=environ)
    if not price_id:
        raise BillingError(
            f"no Stripe price configured for plan {plan_id!r}: set "
            f"PMCURSOR_STRIPE_PRICE_{plan_id.upper()}"
        )
    _validate_redirect_url(success_url)
    _validate_redirect_url(cancel_url)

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
        "client_reference_id": org_id,
        "automatic_tax[enabled]": "true",
        "customer_address_collection": "required",
    }
    if customer_id:
        form["customer"] = customer_id
    payload = _stripe_post(
        _CHECKOUT_SESSION_PATH,
        form,
        secret=secret,
        http=http,
        timeout=timeout,
        error_label="Stripe checkout session",
    )
    url = payload.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise BillingError("Stripe checkout response missing a valid url")
    return url


def create_portal_session(
    customer_id: str,
    *,
    return_url: str,
    environ: dict[str, str] | None = None,
    http: _HttpJson | None = None,
    timeout: float = 15.0,
) -> str:
    """Create a Stripe Billing Portal session; returns its URL.

    The portal is where subscribers update payment methods, download
    invoices, and cancel — the self-serve billing-management surface.
    """
    if not customer_id:
        raise BillingError("org has no Stripe customer to manage")
    _validate_redirect_url(return_url)
    payload = _stripe_post(
        _BILLING_PORTAL_SESSION_PATH,
        {"customer": customer_id, "return_url": return_url},
        secret=_stripe_secret(environ),
        http=http,
        timeout=timeout,
        error_label="Stripe portal session",
    )
    url = payload.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise BillingError("Stripe portal response missing a valid url")
    return url


def set_cancel_at_period_end(
    subscription_id: str,
    cancel: bool,
    *,
    environ: dict[str, str] | None = None,
    http: _HttpJson | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Schedule or undo cancellation at period end for a subscription.

    Returns the updated subscription object. Stripe remains authoritative:
    the ``customer.subscription.updated`` webhook mirrors the flag back
    onto the org, so callers should treat the API response as accepted,
    not confirmed.
    """
    if not subscription_id:
        raise BillingError("org has no Stripe subscription to update")
    sub_id = urllib.parse.quote(subscription_id, safe="")
    return _stripe_post(
        f"/subscriptions/{sub_id}",
        {"cancel_at_period_end": "true" if cancel else "false"},
        secret=_stripe_secret(environ),
        http=http,
        timeout=timeout,
        error_label="Stripe subscription update",
    )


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


def _event_object(event: dict[str, Any]) -> dict[str, Any] | None:
    data = event.get("data")
    obj = data.get("object") if isinstance(data, dict) else None
    return obj if isinstance(obj, dict) else None


def _record(
    registry: OrgStore,
    org_id: str,
    *,
    plan: str,
    plan_status: str,
    customer_id: str,
    subscription_id: str,
    cancel_at_period_end: bool,
) -> str:
    try:
        registry.record_billing_state(
            org_id,
            plan=plan,
            plan_status=plan_status,
            stripe_customer_id=customer_id,
            stripe_subscription_id=subscription_id,
            cancel_at_period_end=cancel_at_period_end,
        )
    except OrgRegistryError as exc:
        raise BillingError(str(exc)) from exc
    return org_id


def _apply_checkout_completed(
    event: dict[str, Any], registry: OrgStore
) -> str:
    """Apply a verified ``checkout.session.completed`` event.

    Records the buyer's plan intent plus Stripe customer/subscription
    linkage. The authoritative subscription status arrives via
    ``customer.subscription.*`` events immediately after, so
    ``plan_status`` is left empty here rather than guessed.
    """
    obj = _event_object(event)
    metadata = obj.get("metadata") if obj is not None else None
    if not isinstance(metadata, dict):
        raise BillingError("checkout.session.completed missing metadata")
    org_id = metadata.get("org_id")
    plan_id = metadata.get("plan_id")
    if not isinstance(org_id, str) or not org_id:
        raise BillingError("checkout session metadata missing org_id")
    if not isinstance(plan_id, str) or not plan_id:
        raise BillingError("checkout session metadata missing plan_id")
    get_plan(plan_id)  # raises BillingError for unknown plans
    customer_id = _stripe_id(obj.get("customer")) if obj else ""
    subscription_id = _stripe_id(obj.get("subscription")) if obj else ""
    return _record(
        registry,
        org_id,
        plan=plan_id,
        plan_status="",
        customer_id=customer_id,
        subscription_id=subscription_id,
        cancel_at_period_end=False,
    )


def _apply_subscription_event(
    event: dict[str, Any], registry: OrgStore
) -> str | None:
    """Apply a ``customer.subscription.*`` event.

    Stripe is authoritative: an entitled status keeps (or grants) the
    metadata-declared plan; any other status — including ``deleted`` —
    downgrades the org to ``community`` while preserving the raw status
    for honest reporting. Returns the org_id, or ``None`` when the event
    carries no ``metadata.org_id`` (e.g. subscriptions created outside
    pmcursor checkout — nothing we can honestly attribute).
    """
    obj = _event_object(event)
    if obj is None:
        raise BillingError(f"{event.get('type')!r} missing data.object")
    metadata = obj.get("metadata")
    org_id = metadata.get("org_id") if isinstance(metadata, dict) else None
    if not isinstance(org_id, str) or not org_id:
        return None
    status = obj.get("status")
    status_str = status if isinstance(status, str) else ""
    deleted = event.get("type") == "customer.subscription.deleted"

    plan_id = ""
    if isinstance(metadata, dict):
        candidate = metadata.get("plan_id")
        if isinstance(candidate, str) and candidate in PLANS:
            plan_id = candidate
    if not plan_id:
        # Fall back to matching the subscription's price id against the
        # configured PMCURSOR_STRIPE_PRICE_<PLAN> env vars.
        items = obj.get("items")
        data = items.get("data") if isinstance(items, dict) else None
        first = data[0] if isinstance(data, list) and data else None
        price = first.get("price") if isinstance(first, dict) else None
        price_id = _stripe_id(price)
        matched = _plan_for_price_id(price_id) if price_id else None
        plan_id = matched or ""
    if not plan_id:
        # Cannot attribute a plan — leave billing state untouched rather
        # than guessing. The event is still acknowledged by the caller.
        return org_id

    entitled = (not deleted) and status_str in _ENTITLED_STATUSES
    effective_plan = plan_id if entitled else DEFAULT_PLAN_ID
    effective_status = "canceled" if deleted else status_str
    cancel_flag = bool(obj.get("cancel_at_period_end")) and entitled
    return _record(
        registry,
        org_id,
        plan=effective_plan,
        plan_status=effective_status,
        customer_id=_stripe_id(obj.get("customer")),
        subscription_id=_stripe_id(obj.get("id")) or _stripe_id(obj.get("subscription")),
        cancel_at_period_end=cancel_flag,
    )


def handle_stripe_event(
    event: dict[str, Any], registry: OrgStore
) -> str | None:
    """Dispatch a signature-verified Stripe event; returns org_id or None.

    Handles ``checkout.session.completed`` and ``customer.subscription.*``.
    Unrelated event types return ``None`` — acknowledged, not applied.
    Raises :class:`BillingError` on malformed events for types we do
    handle; unknown orgs surface the registry's error.
    """
    event_type = event.get("type")
    if event_type == "checkout.session.completed":
        return _apply_checkout_completed(event, registry)
    if event_type in _SUBSCRIPTION_EVENT_TYPES:
        return _apply_subscription_event(event, registry)
    return None


def apply_checkout_completed(
    event: dict[str, Any], registry: OrgStore
) -> str:
    """Backwards-compatible wrapper: apply only checkout.session.completed."""
    if event.get("type") != "checkout.session.completed":
        raise BillingError(
            f"unsupported event type {event.get('type')!r}"
        )
    org_id = _apply_checkout_completed(event, registry)
    return org_id
