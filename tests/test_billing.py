"""Tests for the billing plan catalog and Stripe scaffold (M57)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.parse
from pathlib import Path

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
from pmcursor.tenancy import OrgRegistry, OrgRegistryError, SQLiteOrgRegistry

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
    # Paid tiers are honestly marked planned — no invented prices.
    assert all(p.billing_status == "planned" for p in plans[1:])
    assert all(p.price_cents_monthly is None for p in plans[1:])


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
    env = _stripe_env() | {"PMCURSOR_STRIPE_PRICE_TEAM": "price_team"}
    with pytest.raises(BillingError, match="planned"):
        create_checkout_session(
            "team",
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
) -> dict[str, object]:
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
