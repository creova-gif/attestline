"""Tests for GitHub OAuth SSO — signing helpers and the endpoint flow."""

from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline import sso
from attestline.sso import (
    SSOConfig,
    default_sso_config,
    mint_pre_session,
    mint_session,
    new_state,
    verify_pre_session,
    verify_session,
    verify_state,
)
from attestline.tenancy import Org, OrgRegistry

SECRET = "test-sso-secret"


def _config(tmp_path: Path | None = None) -> SSOConfig:
    return SSOConfig(
        client_id="cid",
        client_secret="csec",
        api_base="http://api.test",
        ui_url="http://ui.test",
        session_secret=hashlib.sha256(f"attestline-sso|{SECRET}".encode()).digest(),
        ttl_hours=12,
        github_api_base="https://api.github.com",
        github_oauth_base="https://github.com",
    )


# --- signing helpers --------------------------------------------------------


def test_state_roundtrip_and_tamper() -> None:
    config = _config()
    state = new_state(config.session_secret)
    assert verify_state(config.session_secret, state)
    assert not verify_state(config.session_secret, state + "x")
    assert not verify_state(config.session_secret, "garbage")
    assert not verify_state(b"other-secret", state)


def test_state_rejects_old_timestamp() -> None:
    config = _config()
    old = str(int(time.time()) - 700)
    body = f"abc.{old}"
    sig = sso._sign(config.session_secret, "state|" + body)
    assert not verify_state(config.session_secret, f"{body}.{sig}")


def test_session_roundtrip() -> None:
    config = _config()
    token = mint_session(config, "octocat", "acme")
    assert token.startswith("als_")
    session = verify_session(config, token)
    assert session is not None
    assert (session.login, session.org_id) == ("octocat", "acme")


def test_session_rejects_tamper_wrong_secret_and_shape() -> None:
    config = _config()
    token = mint_session(config, "octocat", "acme")
    assert verify_session(config, token + "x") is None
    other = SSOConfig(**{**config.__dict__, "session_secret": b"different"})
    assert verify_session(other, token) is None
    assert verify_session(config, "pmk_abc_def") is None
    assert verify_session(config, "pms_") is None


def test_session_legacy_pms_prefix_still_verifies() -> None:
    config = _config()
    token = mint_session(config, "octocat", "acme")
    legacy = "pms_" + token.split("_", 1)[1]
    session = verify_session(config, legacy)
    assert session is not None
    assert (session.login, session.org_id) == ("octocat", "acme")


def test_pre_session_legacy_prec_prefix_still_verifies() -> None:
    config = _config()
    token = mint_pre_session(config, "octocat", ["acme", "eng"])
    legacy = "prec_" + token.split("_", 1)[1]
    assert verify_pre_session(config, legacy) == ("octocat", ["acme", "eng"])


def test_session_expiry() -> None:
    config = _config()
    # ttl_hours is clamped in default_sso_config, not in the dataclass —
    # an already-expired exp claim is what verify_session checks.
    payload = {"sub": "x", "org": "a", "exp": int(time.time()) - 1}
    token = "pms_" + sso._seal(config.session_secret, payload)
    assert verify_session(config, token) is None
    assert mint_session(config, "x", "a")  # sanity: fresh tokens verify


def test_pre_session_roundtrip_and_shape() -> None:
    config = _config()
    token = mint_pre_session(config, "octocat", ["acme", "beta"])
    assert token.startswith("alpre_")
    resolved = verify_pre_session(config, token)
    assert resolved == ("octocat", ["acme", "beta"])
    assert verify_pre_session(config, token + "x") is None
    # A session token is not a pre-session and vice versa.
    assert verify_pre_session(config, mint_session(config, "o", "a")) is None
    assert verify_session(config, token) is None


def test_default_sso_config_env_resolution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert default_sso_config({}, "tok") is None
    env = {
        "ATTESTLINE_GITHUB_OAUTH_CLIENT_ID": "cid",
        "ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET": "csec",
        "ATTESTLINE_SSO_SECRET": "explicit",
        "ATTESTLINE_PUBLIC_URL": "https://api.example.com/",
        "ATTESTLINE_UI_URL": "https://ui.example.com/",
        "ATTESTLINE_SSO_TTL_HOURS": "4",
    }
    config = default_sso_config(env, "tok")
    assert config is not None
    assert config.callback_url == "https://api.example.com/v1/auth/github/callback"
    assert config.ui_url == "https://ui.example.com"
    assert config.ttl_hours == 4
    # api_token-derived secret stays stable across resolutions.
    env.pop("ATTESTLINE_SSO_SECRET")
    a = default_sso_config(env, "tok")
    b = default_sso_config(env, "tok")
    assert a is not None and b is not None
    assert a.session_secret == b.session_secret
    # Ephemeral fallback is also process-stable (mint/verify agree).
    c = default_sso_config(env, None)
    d = default_sso_config(env, None)
    assert c is not None and d is not None
    assert c.session_secret == d.session_secret


# --- endpoint flow -----------------------------------------------------------

ENV = {
    "ATTESTLINE_GITHUB_OAUTH_CLIENT_ID": "cid",
    "ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET": "csec",
    "ATTESTLINE_SSO_SECRET": SECRET,
    "ATTESTLINE_PUBLIC_URL": "http://api.test",
    "ATTESTLINE_UI_URL": "http://ui.test",
}


@pytest.fixture()
def sso_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)


def _registry(tmp_path: Path) -> OrgRegistry:
    return OrgRegistry(tmp_path / "orgs.json")


def _client(tmp_path: Path, registry: OrgRegistry) -> TestClient:
    return TestClient(create_app(api_token="admintoken", org_registry=registry))


def _authorize_state(client: TestClient) -> str:
    resp = client.get("/v1/auth/github/authorize", follow_redirects=False)
    assert resp.status_code == 302
    location = resp.headers["location"]
    assert location.startswith("https://github.com/login/oauth/authorize?")
    query = parse_qs(urlparse(str(location)).query)
    return query["state"][0]


def test_auth_status_and_authorize(tmp_path: Path, sso_env: None) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    status = client.get("/v1/auth/status").json()
    assert status["github_sso"] is True
    assert status["authorize_url"].endswith("/v1/auth/github/authorize")
    _authorize_state(client)


def test_auth_disabled_without_config(tmp_path: Path) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    assert client.get("/v1/auth/status").json()["github_sso"] is False
    assert client.get("/v1/auth/github/authorize", follow_redirects=False).status_code == 503


def test_callback_rejects_bad_state(tmp_path: Path, sso_env: None) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    resp = client.get(
        "/v1/auth/github/callback?code=abc&state=forged",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "sso_error=bad_state" in resp.headers["location"]


def _fake_github(monkeypatch: pytest.MonkeyPatch, login: str, orgs: set[str]) -> None:
    monkeypatch.setattr("api.server.exchange_code", lambda cfg, code: "gho_test")
    monkeypatch.setattr("api.server.fetch_user_login", lambda cfg, tok: login)
    monkeypatch.setattr("api.server.fetch_user_org_slugs", lambda cfg, tok: orgs)


def test_callback_mints_session_for_single_org(
    tmp_path: Path, sso_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.set_github_orgs("acme", ["my-co"])
    _fake_github(monkeypatch, "octocat", {"my-co"})
    client = _client(tmp_path, registry)

    state = _authorize_state(client)
    resp = client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    location = resp.headers["location"]
    assert location.startswith("http://ui.test/workspace#sso_token=als_")
    token = location.split("#sso_token=")[1]

    # The minted session authenticates as a member of acme.
    who = client.get("/v1/whoami", headers={"Authorization": f"Bearer {token}"})
    assert who.status_code == 200
    body = who.json()
    assert body["auth"] == "sso"
    assert body["org_id"] == "acme"
    assert body["role"] == "member"
    assert body["subject"] == "octocat"
    assert isinstance(body["expires_at"], int)
    assert body["expires_at"] > int(time.time())

    me = client.get("/v1/orgs/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    members = me.json()["sso_members"]
    assert [m["subject"] for m in members] == ["octocat"]
    assert members[0]["sign_in_count"] == 1
    # But a session token is member-role — org-admin endpoints deny it.
    denied = client.post(
        "/v1/orgs/acme/keys",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert denied.status_code == 403

    # A second sign-in bumps the directory count rather than duplicating.
    state = _authorize_state(client)
    client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    org = registry.get_org("acme")
    assert org is not None
    assert [m.subject for m in org.sso_members] == ["octocat"]
    assert org.sso_members[0].sign_in_count == 2


def test_callback_still_mints_when_member_record_fails(
    tmp_path: Path, sso_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A store write failure (e.g. OSError from the file backend's _save)
    must not break sign-in — directory bookkeeping is best-effort."""
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.set_github_orgs("acme", ["my-co"])

    def _boom(org_id: str, subject: str) -> Org:
        raise OSError("disk full")

    monkeypatch.setattr(registry, "record_sso_sign_in", _boom)
    _fake_github(monkeypatch, "octocat", {"my-co"})
    client = _client(tmp_path, registry)

    state = _authorize_state(client)
    resp = client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "#sso_token=als_" in resp.headers["location"]


def test_callback_no_org_match(
    tmp_path: Path, sso_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.set_github_orgs("acme", ["other-co"])
    _fake_github(monkeypatch, "octocat", {"my-co"})
    client = _client(tmp_path, registry)
    state = _authorize_state(client)
    resp = client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    assert "sso_error=no_org" in resp.headers["location"]


def test_callback_multi_org_pre_session_and_select(
    tmp_path: Path, sso_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.create_org("Beta", org_id="beta")
    registry.set_github_orgs("acme", ["my-co"])
    registry.set_github_orgs("beta", ["my-co"])
    _fake_github(monkeypatch, "octocat", {"my-co"})
    client = _client(tmp_path, registry)

    state = _authorize_state(client)
    resp = client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    location = resp.headers["location"]
    assert "#sso_pre=alpre_" in location
    pre = location.split("#sso_pre=")[1]

    # Choosing an org not in the pre-session is refused.
    denied = client.post(
        "/v1/auth/github/select",
        json={"pre_token": pre, "org_id": "ghost"},
    )
    assert denied.status_code == 403

    chosen = client.post(
        "/v1/auth/github/select",
        json={"pre_token": pre, "org_id": "beta"},
    )
    assert chosen.status_code == 200
    body = chosen.json()
    assert body["org_id"] == "beta"
    assert body["login"] == "octocat"
    assert body["token"].startswith("als_")
    who = client.get(
        "/v1/whoami",
        headers={"Authorization": f"Bearer {body['token']}"},
    )
    assert who.json()["org_id"] == "beta"


def test_select_rejects_bad_pre_token(tmp_path: Path, sso_env: None) -> None:
    client = _client(tmp_path, _registry(tmp_path))
    resp = client.post(
        "/v1/auth/github/select",
        json={"pre_token": "prec_forged.sig", "org_id": "acme"},
    )
    assert resp.status_code == 401


def test_session_stops_resolving_after_org_removed(tmp_path: Path, sso_env: None) -> None:
    """A session for an org that no longer exists gets 401, not a silent pass."""
    config = default_sso_config(ENV, "admintoken")
    assert config is not None
    token = mint_session(config, "octocat", "ghost-org")
    client = _client(tmp_path, _registry(tmp_path))
    resp = client.get("/v1/orgs/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_github_orgs_endpoint_admin_gated(tmp_path: Path, sso_env: None) -> None:
    registry = OrgRegistry(tmp_path / "orgs.json")
    _, key = registry.create_org("Acme", org_id="acme")
    client = _client(tmp_path, registry)

    denied = client.put(
        "/v1/orgs/acme/github-orgs",
        json={"github_orgs": ["my-co"]},
        headers={"Authorization": f"Bearer {key}"},
    )
    assert denied.status_code == 403

    ok = client.put(
        "/v1/orgs/acme/github-orgs",
        json={"github_orgs": ["My-Co", "second"]},
        headers={"Authorization": "Bearer admintoken"},
    )
    assert ok.status_code == 200
    assert ok.json()["github_orgs"] == ["my-co", "second"]


def test_sso_events_reach_audit_store(
    tmp_path: Path, sso_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from attestline.audit_log import FileAuditStore

    store = FileAuditStore(tmp_path / "audit.jsonl")
    registry = OrgRegistry(tmp_path / "orgs.json")
    registry.create_org("Acme", org_id="acme")
    registry.set_github_orgs("acme", ["my-co"])
    _fake_github(monkeypatch, "octocat", {"my-co"})
    client = TestClient(
        create_app(api_token="admintoken", org_registry=registry, audit_store=store)
    )
    state = _authorize_state(client)
    client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    events = [e.event for e in store.query(limit=50)]
    assert "sso_session_minted" in events
    minted = [e for e in store.query(limit=50) if e.event == "sso_session_minted"]
    assert minted[0].org_id == "acme"
    assert minted[0].fields["login"] == "octocat"


def test_callback_requires_state_cookie(tmp_path: Path, sso_env: None) -> None:
    """A signed state without the browser-bound cookie is rejected — a
    callback URL harvested on another browser cannot plant a session."""
    client = _client(tmp_path, _registry(tmp_path))
    state = _authorize_state(client)
    client.cookies.clear()
    resp = client.get(
        f"/v1/auth/github/callback?code=ok&state={state}",
        follow_redirects=False,
    )
    assert "sso_error=bad_state" in resp.headers["location"]


def test_session_rejected_when_registry_disabled(tmp_path: Path, sso_env: None) -> None:
    """With no org registry a session must not authenticate — there is no
    tenant boundary to enforce workspace roots against."""
    config = default_sso_config(ENV, "admintoken")
    assert config is not None
    token = mint_session(config, "octocat", "acme")
    # org_registry=None + ATTESTLINE_ORG_STORE unset → registry stays None.
    client = TestClient(create_app(api_token="admintoken", org_registry=None))
    resp = client.get("/v1/whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_env_token_secret_mint_verify_consistency(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """create_app(api_token=None) + env token + no ATTESTLINE_SSO_SECRET:
    the callback and _require_auth must derive the same signing secret."""
    monkeypatch.setenv("ATTESTLINE_API_TOKEN", "envtok")
    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_ID", "cid")
    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET", "csec")
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    client = TestClient(create_app(api_token=None, org_registry=registry))
    # What the verify path derives: explicit secret unset → api-token-derived.
    cfg = default_sso_config(os.environ, "envtok")
    assert cfg is not None
    token = mint_session(cfg, "octocat", "acme")
    resp = client.get("/v1/whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["auth"] == "sso"


def test_empty_optional_env_falls_back_to_defaults() -> None:
    """Present-but-empty optional URLs (a sourced .env.example) use the
    documented defaults instead of breaking the authorize URL."""
    config = default_sso_config(
        {
            "ATTESTLINE_GITHUB_OAUTH_CLIENT_ID": "cid",
            "ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET": "csec",
            "ATTESTLINE_PUBLIC_URL": "",
            "ATTESTLINE_UI_URL": "",
            "ATTESTLINE_GITHUB_API_BASE": "",
            "ATTESTLINE_GITHUB_OAUTH_BASE": "",
        },
        "tok",
    )
    assert config is not None
    assert config.api_base == "http://localhost:8000"
    assert config.ui_url == "http://localhost:3001"
    assert config.github_api_base == "https://api.github.com"
    assert config.github_oauth_base == "https://github.com"


def test_sso_sessions_use_org_rate_limit_bucket(tmp_path: Path, sso_env: None) -> None:
    """SSO sessions resolve to their org's rate-limit bucket — a shared
    proxy IP can't pool or starve tenants."""
    registry = _registry(tmp_path)
    registry.create_org("Acme", org_id="acme")
    config = default_sso_config(ENV, "admintoken")
    assert config is not None
    token = mint_session(config, "octocat", "acme")
    client = TestClient(
        create_app(
            api_token="admintoken",
            org_registry=registry,
            rate_limit_per_minute=2,
            trust_proxy=True,
        )
    )
    headers = {"Authorization": f"Bearer {token}"}
    first = client.get("/v1/whoami", headers={**headers, "X-Forwarded-For": "1.1.1.1"})
    second = client.get("/v1/whoami", headers={**headers, "X-Forwarded-For": "2.2.2.2"})
    third = client.get("/v1/whoami", headers={**headers, "X-Forwarded-For": "3.3.3.3"})
    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 429


def test_fetch_user_org_slugs_paginates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = _config(tmp_path)
    pages: dict[int, list[dict[str, str]]] = {
        1: [{"login": f"org-{i}"} for i in range(100)],
        2: [{"login": "target-org"}, {"login": "other"}],
    }
    calls: list[str] = []

    def fake_request(url: str, **kwargs: object) -> object:
        calls.append(url)
        page = int(parse_qs(urlparse(url).query)["page"][0])
        return pages.get(page, [])

    monkeypatch.setattr(sso, "_request_json", fake_request)

    slugs = sso.fetch_user_org_slugs(config, "token")

    assert "target-org" in slugs
    assert len(slugs) == 102
    assert len(calls) == 2
