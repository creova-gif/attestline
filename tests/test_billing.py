"""Tests for the billing plan catalog and Stripe scaffold (M57)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.parse
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from pmcursor.billing import (
    PLANS,
    BillingError,
    apply_checkout_completed,
    billing_summary,
    create_checkout_session,
    get_plan,
    list_plans,
    stripe_price_id,
    verify_stripe_signature,
)
from pmcursor.tenancy import (
    Org,
    OrgRegistry,
    OrgRegistryError,
    SQLiteOrgRegistry,
)

ADMIN = {"Authorization": "Bearer admintoken"}


def _registry(tmp_path: Path) -> OrgRegistry:
    return OrgRegistry(tmp_path / "orgs.json")


def _client(tmp_path: Path, registry: OrgRegistry) -> TestClient:
    return TestClient(
        create_app(api_token="admintoken", org_registry=registry)
    )


def _org_plan(registry: OrgRegistry | SQLiteOrgRegistry, org_id: str) -> str:
    org = registry.get_org(org_id)
    assert org is not None
    return org.plan


# --- catalog ---------------------------------------------------------------


def test_plans_catalog_shape() -> None:
    plans = list_plans()
    assert [p.id for p in plans] == ["community", "team", "enterprise"]
    assert plans[0].billing_status == "active"
    assert plans[0].price_cents_monthly == 0
    # Team is the self-serve paid tier at $29/mo.
    assert plans[1].billing_status == "active"
    assert plans[1].price_cents_monthly == 2900
    # Enterprise stays honestly planned — custom pricing via sales.
    assert plans[2].billing_status == "planned"
    assert plans[2].price_cents_monthly is None


def test_get_plan_unknown_raises() -> None:
    with pytest.raises(BillingError, match="unknown plan"):
        get_plan("gold")


def test_billing_summary_reports_plan_and_usage(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    org, _ = registry.create_org("Acme", org_id="acme")
    assert org.plan == "community"
    registry.set_plan("acme", "team")
    registry.record_metered_request("acme")
    registry.record_metered_request("acme")
    fetched = registry.get_org("acme")
    assert fetched is not None
    summary = billing_summary(fetched)
    assert summary.plan.id == "team"
    assert summary.usage_count == 2
    assert summary.plan_request_quota == PLANS["team"].monthly_request_quota
    assert summary.monthly_request_quota == 0


def test_billing_summary_unknown_stored_plan_degrades(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    org, _ = registry.create_org("Acme", org_id="acme")
    stale = org.model_copy(update={"plan": "retired-tier"})
    summary = billing_summary(stale)
    assert summary.plan.id == "community"


# --- registry set_plan -----------------------------------------------------


def test_set_plan_roundtrip_and_validation(tmp_path: Path) -> None:
    for reg in (_registry(tmp_path / "a"), SQLiteOrgRegistry(tmp_path / "a.db")):
        org, _ = reg.create_org("Acme", org_id="acme")
        assert org.plan == "community"
        updated = reg.set_plan("acme", "enterprise")
        assert updated.plan == "enterprise"
        assert _org_plan(reg, "acme") == "enterprise"
        with pytest.raises(OrgRegistryError, match="invalid plan"):
            reg.set_plan("acme", "Bad Plan!")
        with pytest.raises(OrgRegistryError, match="does not exist"):
            reg.set_plan("ghost", "team")


def test_set_plan_survives_file_reload(tmp_path: Path) -> None:
    path = tmp_path / "orgs.json"
    registry = OrgRegistry(path)
    registry.create_org("Acme", org_id="acme")
    registry.set_plan("acme", "team")
    reloaded = OrgRegistry(path)
    assert _org_plan(reloaded, "acme") == "team"


# --- checkout sessions -----------------------------------------------------


def _stripe_env() -> dict[str, str]:
    return {
        "PMCURSOR_STRIPE_SECRET_KEY": "sk_test_x",
        "PMCURSOR_STRIPE_PRICE_COMMUNITY": "price_community",
        "PMCURSOR_STRIPE_PRICE_TEAM": "price_team",
    }


def _ok_http(
    url: str, *, data: bytes, headers: dict[str, str], timeout: float
) -> tuple[int, bytes]:
    assert url == "https://api.stripe.com/v1/checkout/sessions"
    assert headers["Authorization"] == "Bearer sk_test_x"
    form = dict(
        urllib.parse.unquote_plus(part).split("=", 1)
        for part in data.decode().split("&")
    )
    assert form["metadata[org_id]"] == "acme"
    assert form["metadata[plan_id]"] == "community"
    assert form["automatic_tax[enabled]"] == "true"
    assert form["customer_address_collection"] == "required"
    return 200, json.dumps({"url": "https://checkout.stripe.com/pay/cs_test"}).encode()


def test_checkout_requires_stripe_config() -> None:
    with pytest.raises(BillingError, match="not configured"):
        create_checkout_session(
            "community",
            "acme",
            success_url="https://app.example.com/ok",
            cancel_url="https://app.example.com/no",
            environ={},
        )


def test_checkout_rejects_planned_plan() -> None:
    env = _stripe_env() | {"PMCURSOR_STRIPE_PRICE_ENTERPRISE": "price_ent"}
    with pytest.raises(BillingError, match="planned"):
        create_checkout_session(
            "enterprise",
            "acme",
            success_url="https://app.example.com/ok",
            cancel_url="https://app.example.com/no",
            environ=env,
            http=_ok_http,
        )


def test_checkout_requires_price_id() -> None:
    with pytest.raises(BillingError, match="no Stripe price"):
        create_checkout_session(
            "community",
            "acme",
            success_url="https://app.example.com/ok",
            cancel_url="https://app.example.com/no",
            environ={"PMCURSOR_STRIPE_SECRET_KEY": "sk_test_x"},
        )


def test_checkout_rejects_non_https_redirects() -> None:
    env = _stripe_env()
    for bad in ("http://app.example.com/ok", "ftp://x", "not-a-url"):
        with pytest.raises(BillingError, match="https"):
            create_checkout_session(
                "community",
                "acme",
                success_url=bad,
                cancel_url="https://app.example.com/no",
                environ=env,
                http=_ok_http,
            )


def test_checkout_success_returns_url() -> None:
    url = create_checkout_session(
        "community",
        "acme",
        success_url="https://app.example.com/ok",
        cancel_url="https://app.example.com/no",
        environ=_stripe_env(),
        http=_ok_http,
    )
    assert url == "https://checkout.stripe.com/pay/cs_test"


def test_checkout_stripe_http_error() -> None:
    def failing(
        url: str, *, data: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        return 402, b'{"error": "card_declined"}'

    with pytest.raises(BillingError, match="HTTP 402"):
        create_checkout_session(
            "community",
            "acme",
            success_url="https://app.example.com/ok",
            cancel_url="https://app.example.com/no",
            environ=_stripe_env(),
            http=failing,
        )


def test_stripe_price_id_env_normalization() -> None:
    env = {"PMCURSOR_STRIPE_PRICE_TEAM_PLUS": "price_x"}
    assert stripe_price_id("team-plus", environ=env) == "price_x"
    assert stripe_price_id("team_plus", environ=env) == "price_x"
    assert stripe_price_id("nope", environ=env) is None


# --- webhook signature -----------------------------------------------------


def _sign(payload: bytes, secret: str, ts: int | None = None) -> str:
    t = int(time.time()) if ts is None else ts
    sig = hmac.new(
        secret.encode(), f"{t}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    return f"t={t},v1={sig}"


def test_verify_stripe_signature_valid() -> None:
    payload = b'{"type":"checkout.session.completed"}'
    header = _sign(payload, "whsec_test")
    assert verify_stripe_signature(payload, header, "whsec_test")


def test_verify_stripe_signature_rejects_tampering() -> None:
    payload = b'{"type":"checkout.session.completed"}'
    header = _sign(payload, "whsec_test")
    assert not verify_stripe_signature(
        payload + b" ", header, "whsec_test"
    )
    assert not verify_stripe_signature(payload, header, "whsec_other")
    assert not verify_stripe_signature(payload, "", "whsec_test")
    assert not verify_stripe_signature(payload, "garbage", "whsec_test")


def test_verify_stripe_signature_rejects_stale_timestamp() -> None:
    payload = b"{}"
    old = int(time.time()) - 3600
    header = _sign(payload, "whsec_test", ts=old)
    assert not verify_stripe_signature(payload, header, "whsec_test")


def test_verify_stripe_signature_accepts_any_v1() -> None:
    payload = b"{}"
    t = int(time.time())
    good = hmac.new(
        b"whsec_test", f"{t}.".encode() + payload, hashlib.sha256
    ).hexdigest()
    header = f"t={t},v1={'0' * 64},v1={good}"
    assert verify_stripe_signature(payload, header, "whsec_test")


# --- webhook event application ---------------------------------------------


def _checkout_event(
    org_id: str = "acme", plan_id: str = "team"
) -> dict[str, Any]:
    return {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "metadata": {"org_id": org_id, "plan_id": plan_id}
            }
        },
    }


def test_apply_checkout_completed_sets_plan(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    org_id = apply_checkout_completed(_checkout_event(), registry)
    assert org_id == "acme"
    assert _org_plan(registry, "acme") == "team"


def test_apply_checkout_completed_rejects_bad_events(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    with pytest.raises(BillingError, match="unsupported event"):
        apply_checkout_completed({"type": "invoice.paid"}, registry)
    with pytest.raises(BillingError, match="metadata"):
        apply_checkout_completed({"type": "checkout.session.completed"}, registry)
    with pytest.raises(BillingError, match="org_id"):
        apply_checkout_completed(
            {"type": "checkout.session.completed",
             "data": {"object": {"metadata": {"plan_id": "team"}}}},
            registry,
        )
    with pytest.raises(BillingError, match="unknown plan"):
        apply_checkout_completed(_checkout_event(plan_id="gold"), registry)
    with pytest.raises(BillingError, match="does not exist"):
        apply_checkout_completed(_checkout_event(org_id="ghost"), registry)


# --- API surface -----------------------------------------------------------


def test_plans_endpoint_is_public(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    resp = client.get("/v1/billing/plans")
    assert resp.status_code == 200
    ids = [p["id"] for p in resp.json()["plans"]]
    assert ids == ["community", "team", "enterprise"]


def test_summary_endpoint_org_scoping(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    client = _client(tmp_path, registry)

    org_headers = {"Authorization": f"Bearer {key}"}
    resp = client.get("/v1/billing/summary", headers=org_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["org_id"] == "acme"
    assert body["plan"]["id"] == "community"

    # Org key cannot read another org even by requesting its id.
    resp = client.get(
        "/v1/billing/summary?org_id=beta", headers=org_headers
    )
    assert resp.json()["org_id"] == "acme"

    # Admin can target any org.
    resp = client.get("/v1/billing/summary?org_id=beta", headers=ADMIN)
    assert resp.json()["org_id"] == "beta"

    resp = client.get("/v1/billing/summary?org_id=ghost", headers=ADMIN)
    assert resp.status_code == 404

    assert client.get("/v1/billing/summary").status_code == 401


def test_checkout_endpoint_fails_closed_unconfigured(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    # A member-role key must be denied even though the org exists.
    member_key = registry.issue_key("acme", label="ci")
    client = _client(tmp_path, registry)
    body = {
        "plan_id": "community",
        "success_url": "https://app.example.com/ok",
        "cancel_url": "https://app.example.com/no",
    }
    # Deployment admin reaches the config check → 503.
    resp = client.post("/v1/billing/checkout", json=body, headers=ADMIN)
    assert resp.status_code == 503
    # Member key is denied before config is even consulted.
    resp = client.post(
        "/v1/billing/checkout",
        json=body,
        headers={"Authorization": f"Bearer {member_key}"},
    )
    assert resp.status_code == 403
    # Unauthenticated → 401.
    assert client.post("/v1/billing/checkout", json=body).status_code == 401


def test_checkout_endpoint_unknown_plan_400(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)
    # With Stripe env configured, unknown plan surfaces as 400.
    monkey_env = {
        "PMCURSOR_STRIPE_SECRET_KEY": "sk_test_x",
        "PMCURSOR_STRIPE_PRICE_COMMUNITY": "price_c",
    }

    old = {k: os.environ.get(k) for k in monkey_env}
    os.environ.update(monkey_env)
    try:
        resp = client.post(
            "/v1/billing/checkout",
            json={
                "plan_id": "gold",
                "success_url": "https://app.example.com/ok",
                "cancel_url": "https://app.example.com/no",
            },
            headers=ADMIN,
        )
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    assert resp.status_code == 400


def test_webhook_endpoint_signature_gate(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    # Unconfigured → 503.
    resp = client.post("/v1/billing/webhook", content=b"{}")
    assert resp.status_code == 503


    os.environ["PMCURSOR_STRIPE_WEBHOOK_SECRET"] = "whsec_test"
    try:
        payload = json.dumps(_checkout_event()).encode()
        # Bad signature → 400, plan untouched.
        resp = client.post(
            "/v1/billing/webhook",
            content=payload,
            headers={"Stripe-Signature": "t=1,v1=bad"},
        )
        assert resp.status_code == 400
        assert _org_plan(registry, "acme") == "community"

        # Valid signature → plan applied.
        resp = client.post(
            "/v1/billing/webhook",
            content=payload,
            headers={"Stripe-Signature": _sign(payload, "whsec_test")},
        )
        assert resp.status_code == 200
        assert resp.json()["org_id"] == "acme"
        assert _org_plan(registry, "acme") == "team"
    finally:
        os.environ.pop("PMCURSOR_STRIPE_WEBHOOK_SECRET", None)


# --- CLI -------------------------------------------------------------------


def test_cli_orgs_set_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from pmcursor.cli import main

    store = tmp_path / "orgs.json"
    assert (
        main(["orgs", "create", "--name", "Acme", "--store", str(store)])
        == 0
    )
    capsys.readouterr()
    assert (
        main(
            [
                "orgs",
                "set-plan",
                "--org-id",
                "acme",
                "--plan",
                "team",
                "--store",
                str(store),
            ]
        )
        == 0
    )
    assert "plan now team" in capsys.readouterr().out
    assert (
        main(
            [
                "orgs",
                "show",
                "--org-id",
                "acme",
                "--store",
                str(store),
            ]
        )
        == 0
    )
    assert "plan team" in capsys.readouterr().out
    # Invalid plan id rejected by the registry.
    assert (
        main(
            [
                "orgs",
                "set-plan",
                "--org-id",
                "acme",
                "--plan",
                "no good",
                "--store",
                str(store),
            ]
        )
        != 0
    )


# --- subscription lifecycle webhooks ----------------------------------------


def _subscription_event(
    *,
    event_type: str = "customer.subscription.updated",
    org_id: str = "acme",
    plan_id: str = "team",
    status: str = "active",
    customer: str = "cus_123",
    subscription: str = "sub_123",
    cancel_at_period_end: bool = False,
) -> dict[str, Any]:
    return {
        "type": event_type,
        "data": {
            "object": {
                "id": subscription,
                "object": "subscription",
                "status": status,
                "customer": customer,
                "cancel_at_period_end": cancel_at_period_end,
                "metadata": {"org_id": org_id, "plan_id": plan_id},
                "items": {
                    "data": [{"price": {"id": "price_team"}}]
                },
            }
        },
    }


def _billing_state(registry: OrgRegistry, org_id: str = "acme") -> Org:
    org = registry.get_org(org_id)
    assert org is not None
    return org


def test_subscription_created_activates_plan(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    org_id = handle_stripe_event(
        _subscription_event(event_type="customer.subscription.created"),
        registry,
    )
    assert org_id == "acme"
    org = _billing_state(registry)
    assert org.plan == "team"
    assert org.plan_status == "active"
    assert org.stripe_customer_id == "cus_123"
    assert org.stripe_subscription_id == "sub_123"
    assert org.cancel_at_period_end is False


def test_subscription_past_due_stays_entitled(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.set_plan("acme", "team")
    handle_stripe_event(
        _subscription_event(status="past_due"), registry
    )
    org = _billing_state(registry)
    assert org.plan == "team"
    assert org.plan_status == "past_due"


def test_subscription_unpaid_downgrades_to_community(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.set_plan("acme", "team")
    handle_stripe_event(
        _subscription_event(status="unpaid"), registry
    )
    org = _billing_state(registry)
    assert org.plan == "community"
    assert org.plan_status == "unpaid"


def test_subscription_deleted_downgrades_and_clears_cancel(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.set_plan("acme", "team")
    handle_stripe_event(
        _subscription_event(
            event_type="customer.subscription.deleted",
            status="canceled",
        ),
        registry,
    )
    org = _billing_state(registry)
    assert org.plan == "community"
    assert org.plan_status == "canceled"
    assert org.cancel_at_period_end is False


def test_subscription_cancel_at_period_end_flag(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    handle_stripe_event(
        _subscription_event(cancel_at_period_end=True), registry
    )
    org = _billing_state(registry)
    assert org.plan == "team"  # still entitled until period end
    assert org.cancel_at_period_end is True


def test_subscription_event_without_org_metadata_is_ignored(
    tmp_path: Path,
) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    event = _subscription_event()
    obj = event["data"]["object"]
    obj["metadata"] = {}
    assert handle_stripe_event(event, registry) is None
    assert _org_plan(registry, "acme") == "community"


def test_subscription_event_price_fallback(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    event = _subscription_event()
    obj = event["data"]["object"]
    obj["metadata"] = {"org_id": "acme"}
    # plan_id absent → resolved via price id → PMCURSOR_STRIPE_PRICE_TEAM.
    old = os.environ.get("PMCURSOR_STRIPE_PRICE_TEAM")
    os.environ["PMCURSOR_STRIPE_PRICE_TEAM"] = "price_team"
    try:
        handle_stripe_event(event, registry)
    finally:
        if old is None:
            os.environ.pop("PMCURSOR_STRIPE_PRICE_TEAM", None)
        else:
            os.environ["PMCURSOR_STRIPE_PRICE_TEAM"] = old
    assert _org_plan(registry, "acme") == "team"


def test_handle_stripe_event_ignores_unrelated_types(tmp_path: Path) -> None:
    from pmcursor.billing import handle_stripe_event

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    assert handle_stripe_event({"type": "invoice.paid"}, registry) is None
    assert handle_stripe_event({}, registry) is None


def test_checkout_completed_records_stripe_linkage(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    event = _checkout_event()
    obj = event["data"]["object"]
    obj["customer"] = "cus_9"
    obj["subscription"] = "sub_9"
    apply_checkout_completed(event, registry)
    org = _billing_state(registry)
    assert org.plan == "team"
    assert org.stripe_customer_id == "cus_9"
    assert org.stripe_subscription_id == "sub_9"
    assert org.plan_status == ""  # awaiting subscription.* event


# --- portal / cancel / resume -----------------------------------------------


def test_portal_session_requires_customer() -> None:
    from pmcursor.billing import create_portal_session

    with pytest.raises(BillingError, match="no Stripe customer"):
        create_portal_session(
            "",
            return_url="https://app.example.com/billing",
            environ=_stripe_env(),
        )


def test_portal_session_returns_url() -> None:
    from pmcursor.billing import create_portal_session

    def http(
        url: str, *, data: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        assert url.endswith("/billing_portal/sessions")
        form = dict(
            urllib.parse.unquote_plus(p).split("=", 1)
            for p in data.decode().split("&")
        )
        assert form["customer"] == "cus_123"
        assert form["return_url"] == "https://app.example.com/billing"
        return 200, json.dumps(
            {"url": "https://billing.stripe.com/session/xyz"}
        ).encode()

    url = create_portal_session(
        "cus_123",
        return_url="https://app.example.com/billing",
        environ=_stripe_env(),
        http=http,
    )
    assert url == "https://billing.stripe.com/session/xyz"


def test_portal_session_rejects_non_https_return() -> None:
    from pmcursor.billing import create_portal_session

    with pytest.raises(BillingError, match="https"):
        create_portal_session(
            "cus_123",
            return_url="http://app.example.com/billing",
            environ=_stripe_env(),
        )


def test_set_cancel_at_period_end_posts_flag() -> None:
    from pmcursor.billing import set_cancel_at_period_end

    seen: dict[str, str] = {}

    def http(
        url: str, *, data: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        assert "/subscriptions/sub_123" in url
        seen.update(
            dict(
                urllib.parse.unquote_plus(p).split("=", 1)
                for p in data.decode().split("&")
            )
        )
        return 200, json.dumps(
            {"id": "sub_123", "cancel_at_period_end": True}
        ).encode()

    sub = set_cancel_at_period_end(
        "sub_123", True, environ=_stripe_env(), http=http
    )
    assert seen["cancel_at_period_end"] == "true"
    assert sub["cancel_at_period_end"] is True

    seen.clear()

    def http2(
        url: str, *, data: bytes, headers: dict[str, str], timeout: float
    ) -> tuple[int, bytes]:
        seen.update(
            dict(
                urllib.parse.unquote_plus(p).split("=", 1)
                for p in data.decode().split("&")
            )
        )
        return 200, b'{"id": "sub_123", "cancel_at_period_end": false}'

    set_cancel_at_period_end(
        "sub_123", False, environ=_stripe_env(), http=http2
    )
    assert seen["cancel_at_period_end"] == "false"


# --- effective quota ---------------------------------------------------------


def test_effective_request_quota_override_wins(tmp_path: Path) -> None:
    from pmcursor.billing import effective_request_quota

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    org = _billing_state(registry)
    # Community plan quota applies when no explicit quota is set.
    assert effective_request_quota(org) == 10_000
    # Team plan raises the entitlement.
    registry.set_plan("acme", "team")
    org = _billing_state(registry)
    assert effective_request_quota(org) == 100_000
    # Explicit admin override beats the plan quota.
    registry.set_monthly_quota("acme", 7)
    org = _billing_state(registry)
    assert effective_request_quota(org) == 7


def test_effective_request_quota_enterprise_unlimited(tmp_path: Path) -> None:
    from pmcursor.billing import effective_request_quota

    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.set_plan("acme", "enterprise")
    assert effective_request_quota(_billing_state(registry)) == 0


# --- API: portal / cancel / resume -------------------------------------------


def _stripe_customer_org(tmp_path: Path) -> tuple[OrgRegistry, TestClient]:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    registry.record_billing_state(
        "acme",
        plan="team",
        plan_status="active",
        stripe_customer_id="cus_123",
        stripe_subscription_id="sub_123",
    )
    client = _client(tmp_path, registry)
    return registry, client


def test_portal_endpoint_unconfigured_503(tmp_path: Path) -> None:
    _, client = _stripe_customer_org(tmp_path)
    resp = client.post(
        "/v1/billing/portal",
        json={"return_url": "https://app.example.com/billing"},
        headers=ADMIN,
    )
    assert resp.status_code == 503


def test_portal_endpoint_requires_admin_and_customer(
    tmp_path: Path,
) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    member_key = registry.issue_key("acme", label="ci")
    client = _client(tmp_path, registry)
    member = {"Authorization": f"Bearer {member_key}"}

    old = os.environ.get("PMCURSOR_STRIPE_SECRET_KEY")
    os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = "sk_test_x"
    try:
        # Member key → 403 before any Stripe call.
        resp = client.post(
            "/v1/billing/portal",
            json={
                "return_url": "https://app.example.com/billing",
                "org_id": "acme",
            },
            headers=member,
        )
        assert resp.status_code == 403
        # Admin but org has no Stripe customer → 409.
        resp = client.post(
            "/v1/billing/portal",
            json={
                "return_url": "https://app.example.com/billing",
                "org_id": "acme",
            },
            headers=ADMIN,
        )
        assert resp.status_code == 409
        # Non-https return_url → 400.
        resp = client.post(
            "/v1/billing/portal",
            json={
                "return_url": "http://app.example.com/billing",
                "org_id": "acme",
            },
            headers=ADMIN,
        )
        assert resp.status_code == 400
    finally:
        if old is None:
            os.environ.pop("PMCURSOR_STRIPE_SECRET_KEY", None)
        else:
            os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = old


def test_portal_endpoint_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, client = _stripe_customer_org(tmp_path)
    import api.server as server_mod

    def fake_portal(
        customer_id: str, *, return_url: str, **kwargs: object
    ) -> str:
        assert customer_id == "cus_123"
        return "https://billing.stripe.com/session/xyz"

    monkeypatch.setenv("PMCURSOR_STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(server_mod, "create_portal_session", fake_portal)
    resp = client.post(
        "/v1/billing/portal",
        json={
            "return_url": "https://app.example.com/billing",
            "org_id": "acme",
        },
        headers=ADMIN,
    )
    assert resp.status_code == 200
    assert resp.json()["portal_url"].startswith("https://billing.stripe.com")


def test_cancel_and_resume_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, client = _stripe_customer_org(tmp_path)
    import api.server as server_mod

    calls: list[tuple[str, bool]] = []

    def fake_set_cancel(
        subscription_id: str, cancel: bool, **kwargs: object
    ) -> dict[str, object]:
        calls.append((subscription_id, cancel))
        return {"id": subscription_id, "cancel_at_period_end": cancel}

    monkeypatch.setenv("PMCURSOR_STRIPE_SECRET_KEY", "sk_test_x")
    monkeypatch.setattr(server_mod, "set_cancel_at_period_end", fake_set_cancel)
    resp = client.post(
        "/v1/billing/cancel", json={"org_id": "acme"}, headers=ADMIN
    )
    assert resp.status_code == 200
    assert resp.json()["cancel_at_period_end"] is True
    assert calls == [("sub_123", True)]

    resp = client.post(
        "/v1/billing/resume", json={"org_id": "acme"}, headers=ADMIN
    )
    assert resp.status_code == 200
    assert resp.json()["cancel_at_period_end"] is False
    assert calls[-1] == ("sub_123", False)


def test_cancel_endpoint_requires_subscription(tmp_path: Path) -> None:
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    old_key = os.environ.get("PMCURSOR_STRIPE_SECRET_KEY")
    os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = "sk_test_x"
    try:
        resp = client.post(
            "/v1/billing/cancel", json={"org_id": "acme"}, headers=ADMIN
        )
        assert resp.status_code == 409
    finally:
        if old_key is None:
            os.environ.pop("PMCURSOR_STRIPE_SECRET_KEY", None)
        else:
            os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = old_key


# --- plan-quota enforcement ---------------------------------------------------


def test_plan_quota_enforced_when_billing_configured(tmp_path: Path) -> None:
    """With Stripe configured and no explicit quota, the community plan's
    10k monthly quota is the enforcement boundary."""
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    from pmcursor.tenancy import _usage_period

    old = os.environ.get("PMCURSOR_STRIPE_SECRET_KEY")
    os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = "sk_test_x"
    try:
        # Park the org's counter at the community quota for this period —
        # the next metered request assigns slot 10_001 and must 429.
        org = _billing_state(registry)
        registry._orgs["acme"] = org.model_copy(
            update={
                "usage_period": _usage_period(),
                "usage_count": 10_000,
            }
        )
        headers = {"Authorization": f"Bearer {key}"}
        resp = client.get("/v1/billing/summary", headers=headers)
        assert resp.status_code == 429
        assert "quota" in resp.json()["detail"].lower()
    finally:
        if old is None:
            os.environ.pop("PMCURSOR_STRIPE_SECRET_KEY", None)
        else:
            os.environ["PMCURSOR_STRIPE_SECRET_KEY"] = old


def test_plan_quota_not_enforced_without_billing(tmp_path: Path) -> None:
    """Self-hosted deployments without Stripe keep explicit-quota-only
    enforcement — plan quotas don't apply."""
    registry = _registry(tmp_path)
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    from pmcursor.tenancy import _usage_period

    org = _billing_state(registry)
    registry._orgs["acme"] = org.model_copy(
        update={"usage_period": _usage_period(), "usage_count": 50_000}
    )
    headers = {"Authorization": f"Bearer {key}"}
    resp = client.get("/v1/billing/summary", headers=headers)
    assert resp.status_code == 200
