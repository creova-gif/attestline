"""GitHub OAuth SSO: browser sign-in minting org-scoped session tokens.

Flow:

1. ``GET /v1/auth/github/authorize`` 302s the browser to GitHub's OAuth
   authorize page with an HMAC-signed, expiring ``state`` (CSRF without
   server-side state).
2. GitHub redirects to ``GET /v1/auth/github/callback``; the server
   exchanges ``code`` for a user token, fetches ``/user`` + ``/user/orgs``,
   and matches returned org slugs against each Attestline org's
   ``github_orgs`` allowlist (set by the deployment admin).
3. Exactly one match → an ``als_`` session token is minted and the browser
   is redirected to the UI with it in the URL fragment (never logged or
   stored server-side). Multiple matches → a short-lived ``alpre_``
   pre-session token carries the candidate org ids for the UI's picker,
   exchanged via ``POST /v1/auth/github/select``.

Session tokens are HMAC-signed (no server session table) and always
member-role: SSO is member onboarding — admin keys stay issued by the
deployment admin. The session secret comes from ``ATTESTLINE_SSO_SECRET``,
falls back to a derivation of the API admin token, and last-resort to an
ephemeral per-process secret (sessions then die on restart).

Configuration (all optional; SSO is disabled unless client id+secret are
set):

- ``ATTESTLINE_GITHUB_OAUTH_CLIENT_ID`` / ``ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET``
- ``ATTESTLINE_PUBLIC_URL`` — this API's external base; the OAuth
  ``redirect_uri`` is ``<base>/v1/auth/github/callback``
- ``ATTESTLINE_UI_URL`` — where the callback redirects on completion
- ``ATTESTLINE_SSO_SECRET`` — HMAC key for state/session signatures
- ``ATTESTLINE_SSO_TTL_HOURS`` — session lifetime (default 12)
- ``ATTESTLINE_GITHUB_API_BASE`` / ``ATTESTLINE_GITHUB_OAUTH_BASE`` — GHES
  overrides (default ``https://api.github.com`` / ``https://github.com``)
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
import json
import secrets
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict

from attestline.publisher import _validate_outbound_url

SESSION_PREFIX = "als"
LEGACY_SESSION_PREFIXES = ("pms",)
PRE_SESSION_PREFIX = "alpre"
LEGACY_PRE_SESSION_PREFIXES = ("prec",)
_STATE_MAX_AGE_SECONDS = 600
_PRE_SESSION_TTL_SECONDS = 300
_DEFAULT_TTL_HOURS = 12
_HTTP_TIMEOUT_SECONDS = 10.0
_MAX_ORG_PAGES = 10


class SSOError(RuntimeError):
    """OAuth flow failure (misconfiguration, GitHub errors, bad state)."""


@dataclass(frozen=True)
class SSOConfig:
    """Everything the SSO flow needs, resolved once per request."""

    client_id: str
    client_secret: str
    api_base: str  # public API base for the OAuth redirect_uri
    ui_url: str  # where the callback redirects the browser
    session_secret: bytes
    ttl_hours: int
    github_api_base: str  # https://api.github.com or GHES
    github_oauth_base: str  # https://github.com or GHES

    @property
    def callback_url(self) -> str:
        return f"{self.api_base.rstrip('/')}/v1/auth/github/callback"


class SSOSession(BaseModel):
    """Verified identity carried by an ``als_`` session token."""

    model_config = ConfigDict(frozen=True)

    login: str
    org_id: str
    expires_at: int | None = None


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sign(secret: bytes, payload: str) -> str:
    return _b64(hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).digest())


def _seal(secret: bytes, payload: dict[str, Any]) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_sign(secret, body)}"


def _unseal(secret: bytes, token: str) -> dict[str, Any] | None:
    body, sep, sig = token.rpartition(".")
    if not sep or not body or not sig:
        return None
    # compare_digest raises TypeError on non-ASCII str input — reject first.
    if not sig.isascii() or not hmac.compare_digest(_sign(secret, body), sig):
        return None
    try:
        parsed = json.loads(_unb64(body))
    except (ValueError, UnicodeDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _expired(payload: dict[str, Any]) -> bool:
    exp = payload.get("exp")
    return not isinstance(exp, (int, float)) or exp < time.time()


# --- OAuth state (CSRF) -----------------------------------------------------


def new_state(secret: bytes) -> str:
    """A single-use-shaped ``nonce.ts.sig`` — unforgeable, freshness-bound."""
    nonce = secrets.token_hex(16)
    ts = str(int(time.time()))
    body = f"{nonce}.{ts}"
    return f"{body}.{_sign(secret, 'state|' + body)}"


def verify_state(secret: bytes, state: str) -> bool:
    nonce, sep, rest = state.partition(".")
    ts, sep2, sig = rest.rpartition(".")
    if not sep or not sep2 or not nonce or not ts.isdigit():
        return False
    body = f"{nonce}.{ts}"
    if not hmac.compare_digest(_sign(secret, "state|" + body), sig):
        return False
    return abs(time.time() - int(ts)) <= _STATE_MAX_AGE_SECONDS


# --- Session / pre-session tokens --------------------------------------------


def mint_session(config: SSOConfig, login: str, org_id: str) -> str:
    """``als_`` token: member-role credential for one org, TTL-bound."""
    payload = {
        "sub": login,
        "org": org_id,
        "exp": int(time.time() + config.ttl_hours * 3600),
    }
    return f"{SESSION_PREFIX}_{_seal(config.session_secret, payload)}"


def verify_session(config: SSOConfig, token: str) -> SSOSession | None:
    """Resolve a presented ``als_`` token, or None (bad sig/expired/shape).

    Legacy ``pms_`` sessions minted before the rebrand still verify until
    they expire — only newly minted sessions carry the new prefix.
    """
    prefix = next(
        (p for p in (SESSION_PREFIX, *LEGACY_SESSION_PREFIXES) if token.startswith(f"{p}_")),
        None,
    )
    if prefix is None:
        return None
    payload = _unseal(config.session_secret, token[len(prefix) + 1 :])
    if payload is None or _expired(payload):
        return None
    sub, org = payload.get("sub"), payload.get("org")
    if not isinstance(sub, str) or not isinstance(org, str) or not sub or not org:
        return None
    exp = payload.get("exp")
    return SSOSession(
        login=sub,
        org_id=org,
        expires_at=int(exp) if isinstance(exp, (int, float)) else None,
    )


def mint_pre_session(config: SSOConfig, login: str, org_ids: list[str]) -> str:
    """``alpre_`` token: carries candidate org ids through the UI picker."""
    payload = {
        "sub": login,
        "orgs": org_ids,
        "exp": int(time.time() + _PRE_SESSION_TTL_SECONDS),
    }
    return f"{PRE_SESSION_PREFIX}_{_seal(config.session_secret, payload)}"


def verify_pre_session(config: SSOConfig, token: str) -> tuple[str, list[str]] | None:
    """Resolve an ``alpre_`` (or legacy ``prec_``) token to ``(login, org_ids)``, or None."""
    prefix = next(
        (
            p
            for p in (PRE_SESSION_PREFIX, *LEGACY_PRE_SESSION_PREFIXES)
            if token.startswith(f"{p}_")
        ),
        None,
    )
    if prefix is None:
        return None
    payload = _unseal(config.session_secret, token[len(prefix) + 1 :])
    if payload is None or _expired(payload):
        return None
    sub, orgs = payload.get("sub"), payload.get("orgs")
    if (
        not isinstance(sub, str)
        or not sub
        or not isinstance(orgs, list)
        or not all(isinstance(o, str) for o in orgs)
    ):
        return None
    return sub, orgs


# --- GitHub calls ------------------------------------------------------------


def build_authorize_url(config: SSOConfig, state: str) -> str:
    query = urlencode(
        {
            "client_id": config.client_id,
            "redirect_uri": config.callback_url,
            "scope": "read:user read:org",
            "state": state,
        }
    )
    return f"{config.github_oauth_base.rstrip('/')}/login/oauth/authorize?{query}"


def _request_json(
    url: str,
    *,
    method: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
) -> Any:
    # All URLs here derive from operator-configured bases — GHES legitimately
    # lives at private IP literals, unlike caller-supplied URLs.
    _validate_outbound_url(url, allow_private_urls=True)
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(  # noqa: S310 — URL validated above
        url,
        data=body,
        headers={"Accept": "application/vnd.github+json", **headers},
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=_HTTP_TIMEOUT_SECONDS) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise SSOError(f"GitHub returned HTTP {exc.code} for {url!r}") from exc
    except (OSError, http.client.HTTPException) as exc:
        # URLError ⊂ OSError covers connect failures; HTTPException covers
        # truncated/InvalidURL reads — both mean "retry the sign-in".
        raise SSOError(f"GitHub unreachable for {url!r}: {exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SSOError(f"GitHub returned non-JSON for {url!r}") from exc


def exchange_code(config: SSOConfig, code: str) -> str:
    """Trade the OAuth ``code`` for a user access token."""
    parsed = _request_json(
        f"{config.github_oauth_base.rstrip('/')}/login/oauth/access_token",
        method="POST",
        headers={
            # The OAuth endpoint is form-encoded by default — it only returns
            # JSON when explicitly asked.
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        payload={
            "client_id": config.client_id,
            "client_secret": config.client_secret,
            "code": code,
            "redirect_uri": config.callback_url,
        },
    )
    if not isinstance(parsed, dict):
        raise SSOError("GitHub token exchange returned unexpected payload")
    error = parsed.get("error")
    if error:
        raise SSOError(f"GitHub token exchange failed: {error}")
    token = parsed.get("access_token")
    if not isinstance(token, str) or not token:
        raise SSOError("GitHub token exchange returned no access_token")
    return token


def fetch_user_login(config: SSOConfig, access_token: str) -> str:
    parsed = _request_json(
        f"{config.github_api_base.rstrip('/')}/user",
        method="GET",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if not isinstance(parsed, dict):
        raise SSOError("GitHub /user returned no login")
    login = parsed.get("login")
    if not isinstance(login, str):
        raise SSOError("GitHub /user returned no login")
    return login


def fetch_user_org_slugs(config: SSOConfig, access_token: str) -> set[str]:
    """Lowercased slugs of all GitHub orgs the user belongs to.

    ``/user/orgs`` paginates at 100; users above that (common in large
    GitHub estates) would otherwise hit a wrong-deny when their org sits
    on a later page. Pages stop on a short page, capped at 10.
    """
    slugs: set[str] = set()
    for page in range(1, _MAX_ORG_PAGES + 1):
        parsed = _request_json(
            f"{config.github_api_base.rstrip('/')}/user/orgs?per_page=100&page={page}",
            method="GET",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if not isinstance(parsed, list):
            raise SSOError("GitHub /user/orgs returned unexpected payload")
        for item in parsed:
            if isinstance(item, dict) and isinstance(item.get("login"), str):
                slugs.add(item["login"].lower())
        if len(parsed) < 100:
            break
    return slugs


_EPHEMERAL_SECRET: bytes | None = None
_EPHEMERAL_LOCK = threading.Lock()


def _ephemeral_secret() -> bytes:
    """Process-shared fallback secret — stable so mint/verify agree."""
    global _EPHEMERAL_SECRET
    with _EPHEMERAL_LOCK:
        if _EPHEMERAL_SECRET is None:
            _EPHEMERAL_SECRET = secrets.token_bytes(32)
    return _EPHEMERAL_SECRET


def default_sso_config(env: Mapping[str, str], api_token: str | None) -> SSOConfig | None:
    """Resolve the SSO config from environment, or None when not configured."""
    client_id = env.get("ATTESTLINE_GITHUB_OAUTH_CLIENT_ID", "").strip()
    client_secret = env.get("ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        return None
    explicit = env.get("ATTESTLINE_SSO_SECRET", "").strip()
    if explicit:
        secret = hashlib.sha256(f"attestline-sso|{explicit}".encode()).digest()
    elif api_token:
        secret = hashlib.sha256(f"attestline-sso|{api_token}".encode()).digest()
    else:
        secret = _ephemeral_secret()  # sessions die on restart
    try:
        ttl = int(env.get("ATTESTLINE_SSO_TTL_HOURS", str(_DEFAULT_TTL_HOURS)))
    except ValueError:
        ttl = _DEFAULT_TTL_HOURS

    def _url(key: str, fallback: str) -> str:
        # env.get returns "" (or whitespace) for present-but-empty values —
        # e.g. a sourced .env.example — normalize those to the default.
        raw = (env.get(key) or "").strip()
        return (raw or fallback).rstrip("/")

    return SSOConfig(
        client_id=client_id,
        client_secret=client_secret,
        api_base=_url("ATTESTLINE_PUBLIC_URL", "http://localhost:8000"),
        ui_url=_url("ATTESTLINE_UI_URL", "http://localhost:3001"),
        session_secret=secret,
        ttl_hours=max(1, ttl),
        github_api_base=_url("ATTESTLINE_GITHUB_API_BASE", "https://api.github.com"),
        github_oauth_base=_url("ATTESTLINE_GITHUB_OAUTH_BASE", "https://github.com"),
    )
