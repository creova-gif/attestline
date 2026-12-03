"""Comms ingestion with consent (execution-intelligence moat, phase 6).

Inbound Slack/Notion webhook intake. Events are HMAC-verified, deduplicated
by the caller, and stored as ``comms_event`` artifacts — but only for orgs
that have explicitly opted in. Opt-in state lives in the same artifact
store as everything else (a ``comms_event`` artifact with
``scope=org-comms-opt-in``), so consent travels with the tenant and works
on every artifact backend.

Honesty constraints:

- Nothing is stored before signature verification and consent checks.
- Provider handshakes (Slack ``url_verification``, Notion
  ``verification_token``) are answered before consent is checked — they
  carry no content and are required to configure the webhook at all.
- Excerpts are truncated; raw payloads are never persisted.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactKind, ArtifactStore
from .tenancy import _utcnow

COMMS_EVENT_KIND: ArtifactKind = "comms_event"
OPT_IN_SCOPE = "org-comms-opt-in"
OPT_IN_TITLE = "comms-ingest-opt-in"
EVENT_SCOPE = "comms-event"

_EXCERPT_LIMIT = 500
_SLACK_TS_TOLERANCE_SECONDS = 300


class CommsOptIn(BaseModel):
    """Response for the comms-ingestion consent toggle."""

    org_id: str
    opted_in: bool
    artifact_id: str


class CommsEventSummary(BaseModel):
    """Normalized fields extracted from a provider webhook payload."""

    provider: str
    event_type: str
    external_id: str = ""
    occurred_at: str = ""
    channel: str = ""
    actor: str = ""
    excerpt: str = ""


class CommsEventView(BaseModel):
    """One stored comms event (artifact projection)."""

    artifact_id: str
    provider: str
    event_type: str
    occurred_at: str
    channel: str
    excerpt: str
    created_at: str


class CommsEventsResponse(BaseModel):
    configured: bool
    opted_in: bool
    events: list[CommsEventView] = Field(default_factory=list)
    note: str = (
        "Inbound comms events stored only after HMAC verification and "
        "org opt-in. Excerpts are truncated; raw payloads are never kept."
    )


def _opt_in_artifact(store: ArtifactStore, org_id: str) -> Artifact | None:
    for art in store.list_artifacts(org_id, kind=COMMS_EVENT_KIND):
        if art.attrs.get("scope") == OPT_IN_SCOPE:
            return art
    return None


def set_comms_opt_in(
    store: ArtifactStore,
    org_id: str,
    *,
    opted_in: bool,
    actor: str = "",
) -> CommsOptIn:
    """Upsert the org's comms-ingestion consent artifact."""
    existing = _opt_in_artifact(store, org_id)
    attrs = {
        "scope": OPT_IN_SCOPE,
        "opted_in": opted_in,
        "updated_at": _utcnow(),
    }
    if existing is not None:
        art = store.update_artifact(org_id, existing.artifact_id, attrs=attrs)
        if art is None:
            raise RuntimeError("opt-in artifact vanished during update")
        return CommsOptIn(
            org_id=org_id, opted_in=opted_in, artifact_id=art.artifact_id
        )
    art = store.create_artifact(
        org_id,
        COMMS_EVENT_KIND,
        OPT_IN_TITLE,
        attrs=attrs,
        created_by=actor,
    )
    return CommsOptIn(
        org_id=org_id, opted_in=opted_in, artifact_id=art.artifact_id
    )


def comms_opt_in(store: ArtifactStore, org_id: str) -> bool:
    art = _opt_in_artifact(store, org_id)
    return bool(art and art.attrs.get("opted_in") is True)


# --- signature verification -------------------------------------------------


def _hmac_sha256_hex(payload_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload_body, hashlib.sha256).hexdigest()


def verify_slack_signature(
    payload_body: bytes,
    timestamp_header: str,
    signature_header: str,
    secret: str,
    *,
    now: float | None = None,
) -> bool:
    """Verify Slack's ``v0:{ts}:{body}`` HMAC-SHA256 signature.

    Rejects timestamps older than ``_SLACK_TS_TOLERANCE_SECONDS`` to blunt
    replay of captured requests.
    """
    if not secret or not timestamp_header or not signature_header:
        return False
    try:
        ts = int(timestamp_header)
    except ValueError:
        return False
    current = time.time() if now is None else now
    if abs(current - ts) > _SLACK_TS_TOLERANCE_SECONDS:
        return False
    basestring = f"v0:{timestamp_header}:".encode() + payload_body
    expected = "v0=" + hmac.new(
        secret.encode("utf-8"), basestring, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature_header)


def verify_notion_signature(
    payload_body: bytes, signature_header: str, secret: str
) -> bool:
    """Verify Notion's ``X-Notion-Signature`` hex HMAC-SHA256 signature."""
    if not secret or not signature_header:
        return False
    expected = _hmac_sha256_hex(payload_body, secret)
    return hmac.compare_digest(expected, signature_header.strip())


# --- payload parsing --------------------------------------------------------


def _truncate(text: str, limit: int = _EXCERPT_LIMIT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def slack_challenge(data: dict[str, Any]) -> str | None:
    """Return the url_verification challenge token, if present."""
    if data.get("type") == "url_verification":
        challenge = data.get("challenge")
        if isinstance(challenge, str) and challenge:
            return challenge
    return None


def notion_challenge(data: dict[str, Any]) -> str | None:
    """Return the verification_token handshake value, if present."""
    token = data.get("verification_token")
    if isinstance(token, str) and token:
        return token
    return None


def parse_slack_event(data: dict[str, Any]) -> CommsEventSummary | None:
    """Normalize a Slack ``event_callback`` envelope, or None to ignore."""
    if data.get("type") != "event_callback":
        return None
    event = data.get("event")
    if not isinstance(event, dict):
        return None
    event_type = str(event.get("type") or "unknown")
    # Only user-generated content is worth storing; skip bookkeeping events.
    if event_type in {"reaction_added", "member_joined_channel"}:
        return None
    text = event.get("text")
    excerpt = _truncate(text) if isinstance(text, str) else ""
    return CommsEventSummary(
        provider="slack",
        event_type=event_type,
        external_id=str(data.get("event_id") or ""),
        occurred_at=str(event.get("ts") or data.get("event_time") or ""),
        channel=str(event.get("channel") or ""),
        actor=str(event.get("user") or event.get("bot_id") or ""),
        excerpt=excerpt,
    )


def parse_notion_event(data: dict[str, Any]) -> CommsEventSummary | None:
    """Normalize a Notion webhook event, or None to ignore."""
    event_type = data.get("type")
    if not isinstance(event_type, str) or not event_type:
        return None
    if event_type.startswith("bot.") or event_type == "comment.created":
        return None
    entity = data.get("entity")
    entity_id = ""
    if isinstance(entity, dict):
        entity_id = str(entity.get("id") or "")
    return CommsEventSummary(
        provider="notion",
        event_type=event_type,
        external_id=str(data.get("id") or entity_id),
        occurred_at=str(data.get("timestamp") or ""),
        channel=entity_id,
        actor="",
        excerpt=_truncate(
            f"Notion {event_type}" + (f" on {entity_id}" if entity_id else "")
        ),
    )


# --- storage ---------------------------------------------------------------


def record_comms_event(
    store: ArtifactStore,
    org_id: str,
    summary: CommsEventSummary,
    *,
    actor: str = "",
) -> CommsEventView:
    """Persist one verified, consented comms event as an artifact."""
    art = store.create_artifact(
        org_id,
        COMMS_EVENT_KIND,
        f"{summary.provider}:{summary.event_type}",
        attrs={
            "scope": EVENT_SCOPE,
            "provider": summary.provider,
            "event_type": summary.event_type,
            "external_id": summary.external_id,
            "occurred_at": summary.occurred_at,
            "channel": summary.channel,
            "actor": summary.actor,
            "excerpt": summary.excerpt,
        },
        created_by=actor,
    )
    return _event_view(art)


def _event_view(art: Artifact) -> CommsEventView:
    attrs = art.attrs
    return CommsEventView(
        artifact_id=art.artifact_id,
        provider=str(attrs.get("provider") or ""),
        event_type=str(attrs.get("event_type") or ""),
        occurred_at=str(attrs.get("occurred_at") or ""),
        channel=str(attrs.get("channel") or ""),
        excerpt=str(attrs.get("excerpt") or ""),
        created_at=art.created_at,
    )


def list_comms_events(
    store: ArtifactStore,
    org_id: str,
    *,
    provider: str | None = None,
    limit: int = 50,
) -> list[CommsEventView]:
    """List stored comms events for an org, newest first."""
    arts = [
        a
        for a in store.list_artifacts(org_id, kind=COMMS_EVENT_KIND)
        if a.attrs.get("scope") == EVENT_SCOPE
        and (provider is None or a.attrs.get("provider") == provider)
    ]
    arts.sort(key=lambda a: a.created_at, reverse=True)
    return [_event_view(a) for a in arts[: max(1, min(limit, 200))]]
