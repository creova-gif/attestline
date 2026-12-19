"""Keelway handoff bridge — requirement artifacts → gated engineering tasks.

``attestline handoff <req>`` packages a ``requirement`` artifact (title,
body, attrs, and its stored evidence links) into an MCP ``tools/call``
against a Keelway gateway. Keelway enforces Cedar policy and the P-10
human-approval gate, and records every decision on its SHA-256
hash-chained execution tape — so the handoff is *gated* and *taped*
by construction, not by promise.

The bridge never claims more than the gateway returned:

- ``dispatched`` — the gateway returned a JSON-RPC ``result``; the
  upstream task call was accepted after policy (and P-10, if gated).
- ``approval_denied`` — the P-10 gate denied or timed out
  (JSON-RPC ``-32005``). The attempt is still on the tape.
- ``policy_denied`` — Cedar evaluation denied (``-32000``).
- ``budget_exceeded`` — upstream budget lease refused (``-32004``).
- ``gateway_error`` — any other JSON-RPC error from the gateway.
- ``unreachable`` — transport/HTTP failure; nothing was dispatched.

Every attempt stamps ``attrs.handoff`` on the artifact (status, tool,
trace_id, timestamp, detail) and — regardless of outcome — records a
W3C ``traceparent`` trace ID that correlates the call to the gateway's
tape receipts. Successful dispatches additionally persist an
``external`` evidence link ``keelway:<trace_id>``, which is honestly
unverifiable by the M42 verifier (external refs carry no stamp).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from datetime import UTC
from typing import Any, Protocol

from pydantic import BaseModel

from .artifacts import (
    Artifact,
    ArtifactStore,
    ArtifactStoreError,
    EvidenceLink,
    effective_fields,
)
from .fields import FieldDefinitionError, validate_attrs_against_fields
from .publisher import _validate_outbound_url

ENV_KEELWAY_URL = "ATTESTLINE_KEELWAY_URL"
ENV_KEELWAY_TOKEN = "ATTESTLINE_KEELWAY_TOKEN"  # noqa: S105 — env var name, not a secret
ENV_KEELWAY_TOOL = "ATTESTLINE_KEELWAY_TOOL"
ENV_KEELWAY_TIMEOUT = "ATTESTLINE_KEELWAY_TIMEOUT"

_DEFAULT_TIMEOUT_SECONDS = 30.0
_MAX_RESPONSE_BYTES = 1_048_576

# JSON-RPC error codes emitted by keelway-mcp-gateway (mcp.rs).
_JSONRPC_POLICY_DENIED = -32000
_JSONRPC_BUDGET_EXCEEDED = -32004
_JSONRPC_APPROVAL_DENIED = -32005

HandoffStatus = str  # dispatched | approval_denied | policy_denied | budget_exceeded | gateway_error | unreachable


class HandoffError(RuntimeError):
    """Raised when a handoff cannot even be attempted."""


class HandoffReceipt(BaseModel):
    """Outcome of one handoff attempt, stamped onto the artifact."""

    artifact_id: str
    org_id: str
    status: HandoffStatus
    tool: str
    trace_id: str
    gateway: str = ""
    detail: str = ""
    at: str = ""


class KeelwayGateway(Protocol):
    """Minimal client surface — one MCP ``tools/call`` round-trip."""

    def call_tool(self, name: str, arguments: dict[str, Any], trace_id: str) -> dict[str, Any]:
        """POST a JSON-RPC tools/call; return the parsed response object."""
        ...


class HttpKeelwayGateway:
    """Keelway gateway client over streamable-HTTP MCP (``POST {url}/mcp``)."""

    def __init__(
        self, url: str, token: str, timeout_seconds: float = _DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        _validate_outbound_url(url, allow_private_urls=True)
        self._endpoint = f"{url.rstrip('/')}/mcp"
        self._token = token
        self._timeout = timeout_seconds

    @property
    def endpoint(self) -> str:
        return self._endpoint

    def call_tool(self, name: str, arguments: dict[str, Any], trace_id: str) -> dict[str, Any]:
        span_id = uuid.uuid4().hex[:16]
        payload = {
            "jsonrpc": "2.0",
            "id": uuid.uuid4().hex,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        req = urllib.request.Request(  # noqa: S310 — URL validated in __init__
            self._endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {self._token}",
                "traceparent": f"00-{trace_id}-{span_id}-01",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:  # noqa: S310
                raw = resp.read(_MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            body = exc.read(_MAX_RESPONSE_BYTES).decode("utf-8", "replace")
            raise HandoffError(f"keelway gateway returned HTTP {exc.code}: {body[:500]}") from exc
        except (OSError, urllib.error.URLError) as exc:
            raise HandoffError(f"keelway gateway unreachable at {self._endpoint}: {exc}") from exc
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise HandoffError("keelway gateway response exceeded size limit")
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise HandoffError("keelway gateway returned non-JSON response") from exc
        if not isinstance(decoded, dict):
            raise HandoffError("keelway gateway returned a non-object response")
        return decoded


def default_keelway_gateway() -> KeelwayGateway | None:
    """Return an HttpKeelwayGateway when URL+token are configured, else None."""
    url = os.environ.get(ENV_KEELWAY_URL, "").strip()
    token = os.environ.get(ENV_KEELWAY_TOKEN, "").strip()
    if not url or not token:
        return None
    try:
        timeout_raw = os.environ.get(ENV_KEELWAY_TIMEOUT, "").strip()
        timeout = float(timeout_raw) if timeout_raw else _DEFAULT_TIMEOUT_SECONDS
        return HttpKeelwayGateway(url, token, timeout)
    except (ValueError, HandoffError):
        return None


def configured_keelway_tool() -> str:
    """Federated tool name (``alias__tool``) from env, or empty string."""
    return os.environ.get(ENV_KEELWAY_TOOL, "").strip()


def _utcnow() -> str:
    from datetime import datetime

    return datetime.now(UTC).isoformat()


def _evidence_snapshot(art: Artifact) -> list[dict[str, Any]]:
    return [
        {
            "kind": link.kind,
            "ref": link.ref,
            "note": link.note,
            "verified_at": link.verified_at,
        }
        for link in art.links
    ]


def build_task_arguments(art: Artifact, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Assemble the ``tools/call`` arguments for a requirement artifact.

    The ``task`` object carries everything the gateway/upstream needs to
    file an engineering task *with its evidence chain attached* — the
    differentiator vs. a bare ticket title.
    """
    task: dict[str, Any] = {
        "artifact_id": art.artifact_id,
        "org_id": art.org_id,
        "kind": art.kind,
        "title": art.title,
        "body": art.body,
        "product": art.product,
        "attrs": dict(art.attrs),
        "evidence": _evidence_snapshot(art),
    }
    arguments: dict[str, Any] = {"task": task}
    if extra:
        arguments.update(extra)
    return arguments


def _classify_response(response: dict[str, Any]) -> tuple[HandoffStatus, str]:
    """Map a JSON-RPC response object to a handoff status + detail."""
    error = response.get("error")
    if isinstance(error, dict):
        code = error.get("code")
        message = str(error.get("message", ""))
        data = error.get("data")
        reason = ""
        if isinstance(data, dict):
            reason = str(data.get("reason", ""))
        detail = reason or message
        if code == _JSONRPC_APPROVAL_DENIED:
            return "approval_denied", detail
        if code == _JSONRPC_POLICY_DENIED:
            return "policy_denied", detail
        if code == _JSONRPC_BUDGET_EXCEEDED:
            return "budget_exceeded", detail
        return "gateway_error", f"JSON-RPC error {code}: {detail}"
    if "result" in response:
        result = response["result"]
        # MCP tool failures arrive as `result` + `isError: true` — a
        # *completed* call that failed, not a refused one. Stamping it
        # "dispatched" would falsify the receipt.
        if isinstance(result, dict) and result.get("isError"):
            detail = "tool reported an error"
            content = result.get("content")
            if isinstance(content, list) and content:
                first = content[0]
                if isinstance(first, dict) and first.get("text"):
                    detail = str(first["text"])[:500]
            return "gateway_error", detail
        return "dispatched", "upstream accepted the task call"
    return "gateway_error", "response had neither result nor error"


def handoff_requirement(
    store: ArtifactStore,
    org_id: str,
    artifact_id: str,
    *,
    gateway: KeelwayGateway,
    tool: str,
    extra_arguments: dict[str, Any] | None = None,
    gateway_label: str = "",
) -> HandoffReceipt:
    """Hand a ``requirement`` artifact off to Keelway as a gated task.

    Always stamps ``attrs.handoff`` with the attempt outcome so the
    artifact honestly records dispatched/denied/failed states. Raises
    ``ArtifactStoreError`` for missing artifacts, non-requirement kinds,
    or a missing tool name; raises ``HandoffError`` only when the
    gateway itself cannot be constructed (transport failures are
    recorded as ``unreachable`` receipts, not raised).
    """
    if not tool.strip():
        raise HandoffError(
            f"no keelway tool configured — set {ENV_KEELWAY_TOOL} "
            "(federated name like 'tasks__create_task') or pass --tool"
        )
    art = store.get_artifact(org_id, artifact_id)
    if art is None:
        raise ArtifactStoreError(f"artifact {artifact_id!r} not found")
    if art.kind != "requirement":
        raise ArtifactStoreError(
            f"artifact {artifact_id!r} is kind={art.kind!r}, not requirement — "
            "handoff is defined for requirements"
        )

    # The post-dispatch stamp merges attrs + a `handoff` dict through
    # update_artifact, which re-validates against field definitions.
    # Check that contract *before* dispatching — a failure after
    # tools/call would strand a real task with no recorded receipt.
    prospective = dict(art.attrs)
    prospective["handoff"] = {}
    try:
        validate_attrs_against_fields(
            effective_fields(store.list_field_defs(org_id), art.product),
            prospective,
            enforce_required=False,
        )
    except FieldDefinitionError as exc:
        raise ArtifactStoreError(
            f"artifact attrs violate field definitions — handoff not dispatched: {exc}"
        ) from exc

    trace_id = uuid.uuid4().hex
    arguments = build_task_arguments(art, extra_arguments)
    at = _utcnow()

    try:
        response = gateway.call_tool(tool, arguments, trace_id)
    except HandoffError as exc:
        status: HandoffStatus = "unreachable"
        detail = str(exc)
    else:
        status, detail = _classify_response(response)

    handoff_attrs: dict[str, Any] = {
        "status": status,
        "tool": tool,
        "trace_id": trace_id,
        "at": at,
        "detail": detail,
    }
    if gateway_label:
        handoff_attrs["gateway"] = gateway_label

    merged = dict(art.attrs)
    merged["handoff"] = handoff_attrs
    try:
        store.update_artifact(org_id, artifact_id, attrs=merged)
    except FieldDefinitionError:
        # A `handoff` field definition added while the gateway call was
        # pending must not strand an accepted task. `handoff.receipt`
        # uses a dotted key — outside the field-key grammar — so it can
        # never be declared and always passes attr validation.
        fallback = dict(art.attrs)
        fallback.pop("handoff", None)
        fallback["handoff.receipt"] = handoff_attrs
        try:
            store.update_artifact(org_id, artifact_id, attrs=fallback)
        except (ArtifactStoreError, FieldDefinitionError) as exc:
            raise HandoffError(
                f"handoff {status} but the receipt write failed for "
                f"trace_id={trace_id} — find the accepted task in the "
                f"keelway tape: {exc}"
            ) from exc

    if status == "dispatched":
        store.add_link(
            org_id,
            artifact_id,
            EvidenceLink(
                kind="external",
                ref=f"keelway:{trace_id}",
                note="handoff receipt (keelway tape)",
            ),
        )

    return HandoffReceipt(
        artifact_id=artifact_id,
        org_id=org_id,
        status=status,
        tool=tool,
        trace_id=trace_id,
        gateway=gateway_label,
        detail=detail,
        at=at,
    )
