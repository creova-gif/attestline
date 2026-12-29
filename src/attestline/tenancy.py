"""Multi-tenant organization registry for the Attestline team layer.

An :class:`OrgRegistry` persists organizations and their API keys to a JSON
store file. Keys are issued as ``alk_<key_id>_<secret>`` — the secret is shown
once at issue time and only its SHA-256 hash is stored. Resolution parses the
key id, hashes the presented secret, and compares digests in constant time;
revoked keys never resolve.

The registry is opt-in: :func:`default_org_registry` returns ``None`` unless
``ATTESTLINE_ORG_STORE`` points at a store file. When configured, the API server
accepts org keys as bearer credentials in addition to the global
``ATTESTLINE_API_TOKEN`` admin token and binds the resolved ``org_id`` to the
request.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import math
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

OrgRole = Literal["admin", "member"]

ORG_KEY_PREFIX = "alk"
LEGACY_ORG_KEY_PREFIXES = ("pmk",)
_ACCEPTED_KEY_PREFIXES = frozenset((ORG_KEY_PREFIX, *LEGACY_ORG_KEY_PREFIXES))
_KEY_ID_ALPHABET = "0123456789abcdef"
_ORG_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
DEFAULT_ORG_ID = "default"
ENV_ORG_STORE = "ATTESTLINE_ORG_STORE"
ENV_ORG_BACKEND = "ATTESTLINE_ORG_BACKEND"
ENV_PG_DSN = "ATTESTLINE_PG_DSN"
BACKEND_FILE = "file"
BACKEND_SQLITE = "sqlite"
BACKEND_POSTGRES = "postgres"
DEFAULT_STORE_PATH = Path(".attestline") / "orgs.json"


logger = logging.getLogger("attestline.audit")


class OrgRegistryError(RuntimeError):
    """Raised when an org-registry operation cannot be completed."""


class OrgApiKey(BaseModel):
    model_config = ConfigDict(frozen=True)

    key_id: str
    key_hash: str
    label: str = ""
    created_at: str
    revoked: bool = False
    last_used_at: str | None = None
    # member: repo access only. admin: may also issue/revoke keys and edit
    # workspace roots for its own org. Keys written before roles existed
    # deserialize as member — deployment admin can issue an admin key.
    role: OrgRole = "member"


class OrgSSOMember(BaseModel):
    """A GitHub identity that has signed into an org via SSO.

    Directory bookkeeping only — sessions remain stateless `als_` tokens;
    this records who has signed in so org admins get a member list.
    """

    model_config = ConfigDict(frozen=True)

    subject: str  # GitHub login
    first_seen_at: str
    last_seen_at: str
    sign_in_count: int = 1


class Org(BaseModel):
    model_config = ConfigDict(frozen=True)

    org_id: str
    name: str
    created_at: str
    keys: list[OrgApiKey] = Field(default_factory=list)
    # Absolute repo-root paths this org may index/audit. An org key with an
    # empty list can authenticate but cannot reach any repository — roots are
    # a least-privilege grant registered by the deployment admin.
    workspace_roots: list[str] = Field(default_factory=list)
    # GitHub organization slugs (lowercased) whose members may SSO into this
    # org — the membership boundary for the OAuth flow, registered by the
    # deployment admin like workspace roots.
    github_orgs: list[str] = Field(default_factory=list)
    # SSO member directory — one record per GitHub identity that has minted a
    # session, upserted on each sign-in. Not a revocation mechanism.
    sso_members: list[OrgSSOMember] = Field(default_factory=list)
    # Usage metering — counts metered key resolutions for the current UTC
    # month (`usage_period` = "YYYY-MM"); the counter resets on the first
    # metered use of a new period. `monthly_request_quota = 0` = unlimited.
    usage_period: str = ""
    usage_count: int = 0
    monthly_request_quota: int = 0
    # Billing plan id (see attestline.billing.PLANS). "community" is the
    # default free tier; set via billing checkout webhooks or admin action.
    plan: str = "community"
    # Stripe linkage — written only by verified billing webhooks (or
    # admin tooling). Empty strings mean "no Stripe customer/subscription".
    stripe_customer_id: str = ""
    stripe_subscription_id: str = ""
    # Raw Stripe subscription status (active/past_due/canceled/…) mirrored
    # by webhooks; "" means no subscription has ever been observed.
    plan_status: str = ""
    # True while a subscription is scheduled to cancel at period end —
    # the org keeps plan benefits until Stripe sends subscription.deleted.
    cancel_at_period_end: bool = False


def _utcnow() -> str:
    return datetime.now(UTC).isoformat()


def _usage_period() -> str:
    """Current UTC month bucket (``YYYY-MM``) for usage metering."""
    return datetime.now(UTC).strftime("%Y-%m")


def seconds_until_next_usage_period() -> int:
    """Seconds until the current UTC month bucket rolls over.

    The ``Retry-After`` value for quota-exceeded responses — metering
    resets on the first metered request of the next UTC month.
    """
    now = datetime.now(UTC)
    nxt = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if nxt.month == 12:
        nxt = nxt.replace(year=nxt.year + 1, month=1)
    else:
        nxt = nxt.replace(month=nxt.month + 1)
    return max(1, math.ceil((nxt - now).total_seconds()))


def _metered(org: Org) -> Org:
    """Org copy with the metered-request counter incremented.

    Resets on the first metered request of a new UTC month, else
    increments — same semantics as the single-statement SQL counters in
    the SQLite/Postgres backends.
    """
    period = _usage_period()
    count = 0 if org.usage_period != period else org.usage_count
    return org.model_copy(update={"usage_period": period, "usage_count": count + 1})


def _hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def _parse_key(token: str) -> tuple[str, str] | None:
    parts = token.split("_", 2)
    if len(parts) != 3 or parts[0] not in _ACCEPTED_KEY_PREFIXES or not parts[1] or not parts[2]:
        return None
    key_id, secret = parts[1], parts[2]
    if not all(c in _KEY_ID_ALPHABET for c in key_id):
        return None
    return key_id, secret


def parse_org_key(token: str) -> tuple[str, str] | None:
    """Parse a ``alk_<key_id>_<secret>`` token into ``(key_id, secret)``.

    Legacy ``pmk_`` keys issued before the rebrand still parse — existing
    keys keep working; only newly minted keys carry the new prefix.
    """
    return _parse_key(token)


def _resolve_org_id(name: str, org_id: str | None) -> str:
    resolved = org_id or re.sub(r"[^a-z0-9_-]+", "-", name.strip().lower()).strip("-_")
    if not _ORG_ID_RE.match(resolved):
        raise OrgRegistryError(f"invalid org_id {resolved!r}: must match {_ORG_ID_RE.pattern}")
    if not name.strip():
        raise OrgRegistryError("org name must be non-empty")
    return resolved


_GITHUB_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,38}$")


def _normalize_github_slug(slug: str) -> str:
    """Lowercase + validate a GitHub org slug (alnum + inner hyphens)."""
    normalized = slug.strip().lower()
    if not _GITHUB_SLUG_RE.match(normalized):
        raise OrgRegistryError(f"invalid GitHub org slug {slug!r}")
    return normalized


def _new_key_record(label: str, role: OrgRole = "member") -> tuple[OrgApiKey, str]:
    key_id = secrets.token_hex(8)
    secret = secrets.token_hex(24)
    return (
        OrgApiKey(
            key_id=key_id,
            key_hash=_hash_secret(secret),
            label=label,
            created_at=_utcnow(),
            role=role,
        ),
        f"{ORG_KEY_PREFIX}_{key_id}_{secret}",
    )


class OrgStore(Protocol):
    """Common interface for org-registry backends (file JSON or SQLite)."""

    @property
    def store_path(self) -> Path: ...

    def verify(self) -> None: ...

    def list_orgs(self) -> list[Org]: ...

    def get_org(self, org_id: str) -> Org | None: ...

    def create_org(self, name: str, org_id: str | None = None) -> tuple[Org, str]: ...

    def issue_key(self, org_id: str, label: str = "", role: OrgRole = "member") -> str: ...

    def add_workspace_root(self, org_id: str, root: str) -> Org: ...

    def remove_workspace_root(self, org_id: str, root: str) -> Org: ...

    def set_workspace_roots(self, org_id: str, roots: list[str]) -> Org: ...

    def set_github_orgs(self, org_id: str, slugs: list[str]) -> Org: ...

    def orgs_by_github_slug(self, slug: str) -> list[str]: ...

    def set_monthly_quota(self, org_id: str, quota: int) -> Org: ...

    def set_plan(self, org_id: str, plan: str) -> Org: ...

    def record_billing_state(
        self,
        org_id: str,
        *,
        plan: str,
        plan_status: str,
        stripe_customer_id: str,
        stripe_subscription_id: str,
        cancel_at_period_end: bool = False,
    ) -> Org: ...

    def record_metered_request(self, org_id: str) -> int: ...

    def record_sso_sign_in(self, org_id: str, subject: str) -> Org: ...

    def revoke_key(self, key_id: str) -> bool: ...

    def resolve_key_metered(
        self, token: str, *, record_use: bool = True
    ) -> tuple[str | None, int]: ...

    def resolve_key(self, token: str, *, record_use: bool = True) -> str | None: ...

    def delete_org(self, org_id: str) -> Org | None: ...

    def import_org(self, org: Org) -> None: ...


class OrgRegistry:
    """File-backed registry of organizations and their API keys."""

    def __init__(self, store_path: Path) -> None:
        self._store_path = store_path
        self._lock = threading.RLock()
        self._orgs: dict[str, Org] = {}
        self._stamp: tuple[int, int] = (-1, -1)
        self._load()

    @property
    def store_path(self) -> Path:
        return self._store_path

    def _file_stamp(self) -> tuple[int, int]:
        try:
            st = self._store_path.stat()
        except OSError:
            return (-1, -1)
        return (st.st_mtime_ns, st.st_size)

    def _load_if_changed(self) -> None:
        """Re-read the store when another process rewrote it.

        The file backend holds orgs in memory and rewrites the whole file
        on each mutation — without this, a running server clobbers
        `attestline orgs` CLI changes (quota, roots, keys) on its next save.
        The (mtime, size) stamp keeps the common case to a single stat.
        """
        stamp = self._file_stamp()
        if stamp != self._stamp:
            self._orgs = self._read_orgs()
            self._stamp = stamp

    def _read_orgs(self) -> dict[str, Org]:
        if not self._store_path.exists():
            return {}
        if not self._store_path.is_file():
            raise OrgRegistryError(f"org store {self._store_path} is not a regular file")
        try:
            data = json.loads(self._store_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise OrgRegistryError(f"org store {self._store_path} is unreadable: {exc}") from exc
        orgs_obj = data.get("orgs") if isinstance(data, dict) else None
        orgs: dict[str, Org] = {}
        try:
            for item in orgs_obj or []:
                org = Org.model_validate(item)
                orgs[org.org_id] = org
        except ValidationError as exc:
            raise OrgRegistryError(f"org store {self._store_path} is invalid: {exc}") from exc
        return orgs

    def _load(self) -> None:
        with self._lock:
            self._orgs = self._read_orgs()
            self._stamp = self._file_stamp()

    def verify(self) -> None:
        """Probe the store for readability without mutating in-memory state.

        Raises :class:`OrgRegistryError` when the file is missing its parent
        data, unreadable, or schema-invalid. Used by the /readyz probe so a
        node with a broken org store reports not-ready instead of failing
        every org-key request.
        """
        self._read_orgs()

    def _save(self) -> None:
        self._store_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"orgs": [org.model_dump(mode="json") for org in self._orgs.values()]}
        fd, tmp_name = tempfile.mkstemp(prefix=".orgs-", dir=self._store_path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2)
                fh.write("\n")
            os.replace(tmp_name, self._store_path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        self._stamp = self._file_stamp()

    def list_orgs(self) -> list[Org]:
        with self._lock:
            self._load_if_changed()
            return sorted(self._orgs.values(), key=lambda o: o.org_id)

    def get_org(self, org_id: str) -> Org | None:
        with self._lock:
            self._load_if_changed()
            return self._orgs.get(org_id)

    def import_org(self, org: Org) -> None:
        """Insert a fully-formed org, preserving key hashes (backend migration)."""
        with self._lock:
            self._load_if_changed()
            if org.org_id in self._orgs:
                raise OrgRegistryError(f"org {org.org_id!r} already exists")
            self._orgs[org.org_id] = org
            self._save()

    def delete_org(self, org_id: str) -> Org | None:
        """Remove an org and all of its keys, roots, and memberships.

        Returns the removed org so callers can report what was torn down,
        or ``None`` when the org doesn't exist. Deleting the org record
        retires every key it held — they stop resolving immediately.
        """
        with self._lock:
            self._load_if_changed()
            org = self._orgs.pop(org_id, None)
            if org is None:
                return None
            try:
                self._save()
            except BaseException:
                self._orgs[org_id] = org
                raise
        logger.info("event=org_deleted org_id=%s keys=%d", org_id, len(org.keys))
        return org

    def create_org(self, name: str, org_id: str | None = None) -> tuple[Org, str]:
        """Create an org and return it with its first plaintext API key."""
        resolved_id = _resolve_org_id(name, org_id)
        with self._lock:
            self._load_if_changed()
            if resolved_id in self._orgs:
                raise OrgRegistryError(f"org {resolved_id!r} already exists")
            record, plaintext = _new_key_record("initial", role="admin")
            org = Org(
                org_id=resolved_id,
                name=name.strip(),
                created_at=_utcnow(),
                keys=[record],
            )
            self._orgs[resolved_id] = org
            self._save()
            logger.info(
                "event=org_created org_id=%s key_id=%s role=%s",
                resolved_id,
                record.key_id,
                record.role,
            )
            return org, plaintext

    def issue_key(self, org_id: str, label: str = "", role: OrgRole = "member") -> str:
        """Issue an additional API key for an org; returns plaintext once."""
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            record, plaintext = _new_key_record(label, role=role)
            self._orgs[org_id] = org.model_copy(update={"keys": [*org.keys, record]})
            self._save()
            logger.info(
                "event=org_key_issued org_id=%s key_id=%s role=%s",
                org_id,
                record.key_id,
                record.role,
            )
            return plaintext

    def add_workspace_root(self, org_id: str, root: str) -> Org:
        """Grant an org access to a repo root path (stored resolved)."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            if resolved in org.workspace_roots:
                return org
            updated = org.model_copy(update={"workspace_roots": [*org.workspace_roots, resolved]})
            self._orgs[org_id] = updated
            self._save()
            logger.info(
                "event=org_roots_updated org_id=%s action=add root=%s",
                org_id,
                resolved,
            )
            return updated

    def remove_workspace_root(self, org_id: str, root: str) -> Org:
        """Revoke an org's access to a repo root path."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            remaining = [r for r in org.workspace_roots if r != resolved]
            if remaining == list(org.workspace_roots):
                raise OrgRegistryError(f"org {org_id!r} has no workspace root {resolved!r}")
            updated = org.model_copy(update={"workspace_roots": remaining})
            self._orgs[org_id] = updated
            self._save()
            logger.info(
                "event=org_roots_updated org_id=%s action=remove root=%s",
                org_id,
                resolved,
            )
            return updated

    def set_workspace_roots(self, org_id: str, roots: list[str]) -> Org:
        """Atomically replace an org's workspace-root list.

        Wanted roots are resolved once and swapped in wholesale under a
        single lock+save, so concurrent replacements cannot interleave and
        stored roots are never re-resolved — a stored path that has since
        become a symlink elsewhere is still dropped.
        """
        resolved = [str(Path(root).expanduser().resolve()) for root in roots]
        wanted = list(dict.fromkeys(resolved))
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            updated = org.model_copy(update={"workspace_roots": wanted})
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                # Keep memory consistent with what is actually on disk.
                self._orgs[org_id] = org
                raise
            for root in org.workspace_roots:
                if root not in wanted:
                    logger.info(
                        "event=org_roots_updated org_id=%s action=remove root=%s",
                        org_id,
                        root,
                    )
            for root in wanted:
                if root not in org.workspace_roots:
                    logger.info(
                        "event=org_roots_updated org_id=%s action=add root=%s",
                        org_id,
                        root,
                    )
            return updated

    def set_github_orgs(self, org_id: str, slugs: list[str]) -> Org:
        """Atomically replace an org's GitHub-org SSO allowlist."""
        wanted = list(dict.fromkeys(_normalize_github_slug(s) for s in slugs))
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            updated = org.model_copy(update={"github_orgs": wanted})
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                # Keep memory consistent with what is actually on disk.
                self._orgs[org_id] = org
                raise
            logger.info(
                "event=org_github_orgs_updated org_id=%s slugs=%s",
                org_id,
                ",".join(wanted),
            )
            return updated

    def orgs_by_github_slug(self, slug: str) -> list[str]:
        """Org ids whose GitHub-org allowlist contains ``slug``."""
        needle = slug.strip().lower()
        with self._lock:
            self._load_if_changed()
            return [org_id for org_id, org in self._orgs.items() if needle in org.github_orgs]

    def set_monthly_quota(self, org_id: str, quota: int) -> Org:
        """Set the org's monthly metered-request quota (0 = unlimited)."""
        if quota < 0:
            raise OrgRegistryError("quota must be >= 0")
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            updated = org.model_copy(update={"monthly_request_quota": quota})
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                self._orgs[org_id] = org
                raise
            logger.info("event=org_quota_updated org_id=%s quota=%d", org_id, quota)
            return updated

    def set_plan(self, org_id: str, plan: str) -> Org:
        """Set the org's billing plan id (validated by the billing layer)."""
        if not plan or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            updated = org.model_copy(update={"plan": plan})
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                self._orgs[org_id] = org
                raise
            logger.info("event=org_plan_updated org_id=%s plan=%s", org_id, plan)
            return updated

    def record_billing_state(
        self,
        org_id: str,
        *,
        plan: str,
        plan_status: str,
        stripe_customer_id: str,
        stripe_subscription_id: str,
        cancel_at_period_end: bool = False,
    ) -> Org:
        """Atomically persist plan + Stripe linkage from a billing webhook."""
        if not plan or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            updated = org.model_copy(
                update={
                    "plan": plan,
                    "plan_status": plan_status,
                    "stripe_customer_id": stripe_customer_id,
                    "stripe_subscription_id": stripe_subscription_id,
                    "cancel_at_period_end": cancel_at_period_end,
                }
            )
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                self._orgs[org_id] = org
                raise
            logger.info(
                "event=org_billing_updated org_id=%s plan=%s status=%s",
                org_id,
                plan,
                plan_status,
            )
            return updated

    def record_metered_request(self, org_id: str) -> int:
        """Increment the org's monthly metered-request counter; returns the
        assigned slot count (0 for unknown orgs — metering is observational,
        never an auth or existence boundary)."""
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                return 0
            metered = _metered(org)
            self._orgs[org_id] = metered
            try:
                self._save()
            except BaseException:
                self._orgs[org_id] = org
                raise
            return metered.usage_count

    def record_sso_sign_in(self, org_id: str, subject: str) -> Org:
        """Upsert the SSO member directory entry for ``subject``."""
        now = _utcnow()
        with self._lock:
            self._load_if_changed()
            org = self._orgs.get(org_id)
            if org is None:
                raise OrgRegistryError(f"org {org_id!r} does not exist")
            members = list(org.sso_members)
            for i, member in enumerate(members):
                if member.subject == subject:
                    members[i] = member.model_copy(
                        update={
                            "last_seen_at": now,
                            "sign_in_count": member.sign_in_count + 1,
                        }
                    )
                    break
            else:
                members.append(
                    OrgSSOMember(
                        subject=subject,
                        first_seen_at=now,
                        last_seen_at=now,
                    )
                )
            updated = org.model_copy(update={"sso_members": members})
            self._orgs[org_id] = updated
            try:
                self._save()
            except BaseException:
                # Keep memory consistent with what is actually on disk.
                self._orgs[org_id] = org
                raise
            return updated

    def revoke_key(self, key_id: str) -> bool:
        """Revoke a key by its key id. Returns True when a key was revoked."""
        with self._lock:
            self._load_if_changed()
            for org_id, org in self._orgs.items():
                keys = [
                    key.model_copy(update={"revoked": True}) if key.key_id == key_id else key
                    for key in org.keys
                ]
                if keys != list(org.keys):
                    self._orgs[org_id] = org.model_copy(update={"keys": keys})
                    self._save()
                    logger.info(
                        "event=org_key_revoked org_id=%s key_id=%s",
                        org_id,
                        key_id,
                    )
                    return True
            return False

    def resolve_key_metered(self, token: str, *, record_use: bool = True) -> tuple[str | None, int]:
        """Resolve + meter; returns ``(org_id, assigned_usage_count)``.

        ``assigned_usage_count`` is the slot this request's own increment
        took in the org's monthly counter (0 when the token doesn't
        resolve or ``record_use=False``) — the race-precise value quota
        enforcement must check, not a re-read of the org.
        """
        parsed = _parse_key(token.strip())
        if parsed is None:
            return None, 0
        key_id, secret = parsed
        presented_hash = _hash_secret(secret)
        with self._lock:
            self._load_if_changed()
            for org_id, org in self._orgs.items():
                for key in org.keys:
                    if key.key_id != key_id or key.revoked:
                        continue
                    if hmac.compare_digest(key.key_hash, presented_hash):
                        if not record_use:
                            return org_id, 0
                        keys = [
                            key.model_copy(update={"last_used_at": _utcnow()})
                            if key.key_id == key_id
                            else key
                            for key in org.keys
                        ]
                        metered = _metered(org).model_copy(update={"keys": keys})
                        self._orgs[org_id] = metered
                        try:
                            self._save()
                        except BaseException:
                            self._orgs[org_id] = org
                            raise
                        return org_id, metered.usage_count
            return None, 0

    def resolve_key(self, token: str, *, record_use: bool = True) -> str | None:
        """Resolve a presented ``alk_`` (or legacy ``pmk_``) key to its org id, or None.

        Revoked keys never resolve. On success the key's ``last_used_at`` is
        stamped — the metering hook the SaaS layer builds on. Pass
        ``record_use=False`` for read-only lookups (e.g. rate-limit bucketing)
        that must not write the store.
        """
        return self.resolve_key_metered(token, record_use=record_use)[0]


class SQLiteOrgRegistry:
    """SQLite-backed registry of organizations and their API keys.

    Safe for multi-writer deployments: WAL journal mode plus
    ``PRAGMA busy_timeout`` lets several uvicorn workers (and concurrent CLI
    invocations) share one store file, and every mutation runs in a single
    ``BEGIN IMMEDIATE`` transaction. Unlike :class:`OrgRegistry`, key
    resolution is an indexed lookup rather than a scan.
    """

    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS orgs(
        org_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        created_at TEXT NOT NULL,
        usage_period TEXT NOT NULL DEFAULT '',
        usage_count INTEGER NOT NULL DEFAULT 0,
        monthly_request_quota INTEGER NOT NULL DEFAULT 0,
        plan TEXT NOT NULL DEFAULT 'community',
        stripe_customer_id TEXT NOT NULL DEFAULT '',
        stripe_subscription_id TEXT NOT NULL DEFAULT '',
        plan_status TEXT NOT NULL DEFAULT '',
        cancel_at_period_end INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS org_keys(
        key_id TEXT PRIMARY KEY,
        org_id TEXT NOT NULL REFERENCES orgs(org_id),
        key_hash TEXT NOT NULL,
        label TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        last_used_at TEXT,
        revoked INTEGER NOT NULL DEFAULT 0,
        role TEXT NOT NULL DEFAULT 'member'
    );
    CREATE TABLE IF NOT EXISTS org_roots(
        org_id TEXT NOT NULL REFERENCES orgs(org_id),
        root TEXT NOT NULL,
        PRIMARY KEY (org_id, root)
    );
    CREATE TABLE IF NOT EXISTS org_github_orgs(
        org_id TEXT NOT NULL REFERENCES orgs(org_id),
        slug TEXT NOT NULL,
        PRIMARY KEY (org_id, slug)
    );
    CREATE INDEX IF NOT EXISTS idx_org_github_orgs_slug
        ON org_github_orgs(slug);
    CREATE TABLE IF NOT EXISTS sso_members(
        org_id TEXT NOT NULL REFERENCES orgs(org_id),
        subject TEXT NOT NULL,
        first_seen_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        sign_in_count INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY (org_id, subject)
    );
    """

    def __init__(self, store_path: Path) -> None:
        self._store_path = store_path
        self._lock = threading.RLock()
        if self._store_path.exists() and not self._store_path.is_file():
            raise OrgRegistryError(f"org store {self._store_path} is not a regular file")
        try:
            self._store_path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise OrgRegistryError(
                f"org store {self._store_path} parent cannot be created: {exc}"
            ) from exc
        self._conn = sqlite3.connect(
            str(self._store_path), check_same_thread=False, isolation_level=None
        )
        try:
            # busy_timeout first: it must apply to journal-mode negotiation too.
            # WAL transition can still race a concurrent fresh-store opener, so
            # retry the short init sequence on transient lock contention.
            for attempt in range(3):
                try:
                    self._conn.execute("PRAGMA busy_timeout=5000")
                    self._conn.execute("PRAGMA journal_mode=WAL")
                    self._conn.execute("PRAGMA foreign_keys=ON")
                    self._conn.executescript(self._SCHEMA)
                    break
                except sqlite3.OperationalError as exc:
                    if "locked" not in str(exc) or attempt == 2:
                        raise
                    time.sleep(0.05 * (attempt + 1))
        except sqlite3.Error as exc:
            raise OrgRegistryError(f"org store {self._store_path} cannot be opened: {exc}") from exc
        self._migrate()
        # The store holds key hashes and org metadata — owner-only, matching
        # the file backend's mkstemp(0600) guarantee. WAL/SHM siblings carry
        # the same data and are created with default umask, so chmod all three.
        for suffix in ("", "-wal", "-shm"):
            target = Path(str(self._store_path) + suffix)
            if target.exists():
                target.chmod(0o600)

    def _migrate(self) -> None:
        """Add columns introduced after the first schema (idempotent).

        The check and the ALTER run inside BEGIN IMMEDIATE so two workers
        opening a pre-role store can't both observe the missing column and
        race the ALTER (the second would hit 'duplicate column name').
        """
        try:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                columns = {
                    row[1] for row in self._conn.execute("PRAGMA table_info(org_keys)").fetchall()
                }
                if "role" not in columns:
                    self._conn.execute(
                        "ALTER TABLE org_keys ADD COLUMN role TEXT NOT NULL DEFAULT 'member'"
                    )
                org_columns = {
                    row[1] for row in self._conn.execute("PRAGMA table_info(orgs)").fetchall()
                }
                for column, ddl in (
                    ("usage_period", "TEXT NOT NULL DEFAULT ''"),
                    ("usage_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("monthly_request_quota", "INTEGER NOT NULL DEFAULT 0"),
                    ("plan", "TEXT NOT NULL DEFAULT 'community'"),
                    ("stripe_customer_id", "TEXT NOT NULL DEFAULT ''"),
                    (
                        "stripe_subscription_id",
                        "TEXT NOT NULL DEFAULT ''",
                    ),
                    ("plan_status", "TEXT NOT NULL DEFAULT ''"),
                    (
                        "cancel_at_period_end",
                        "INTEGER NOT NULL DEFAULT 0",
                    ),
                ):
                    if column not in org_columns:
                        self._conn.execute(f"ALTER TABLE orgs ADD COLUMN {column} {ddl}")
                self._conn.execute("COMMIT")
            except sqlite3.Error:
                self._conn.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            raise OrgRegistryError(f"org store {self._store_path} migration failed: {exc}") from exc

    @property
    def store_path(self) -> Path:
        return self._store_path

    def _fetchone(self, sql: str, params: tuple[str, ...] = ()) -> Any:
        try:
            return self._conn.execute(sql, params).fetchone()
        except sqlite3.Error as exc:
            raise OrgRegistryError(f"org store {self._store_path} read failed: {exc}") from exc

    def _fetchall(self, sql: str, params: tuple[str, ...] = ()) -> list[Any]:
        try:
            return list(self._conn.execute(sql, params).fetchall())
        except sqlite3.Error as exc:
            raise OrgRegistryError(f"org store {self._store_path} read failed: {exc}") from exc

    def _rollback(self) -> None:
        if self._conn.in_transaction:
            self._conn.rollback()

    def verify(self) -> None:
        """Probe store integrity (``PRAGMA quick_check``) without mutating."""
        row = self._fetchone("PRAGMA quick_check")
        if row is None or row[0] != "ok":
            raise OrgRegistryError(f"org store {self._store_path} failed integrity check")

    def _org_from_rows(self, org_row: tuple[str, str, str]) -> Org:
        org_id, name, created_at = org_row
        keys = [
            OrgApiKey(
                key_id=key_id,
                key_hash=key_hash,
                label=label,
                created_at=k_created,
                last_used_at=last_used,
                revoked=bool(revoked),
                role="admin" if role == "admin" else "member",
            )
            for key_id, key_hash, label, k_created, last_used, revoked, role in self._fetchall(
                "SELECT key_id, key_hash, label, created_at, last_used_at, revoked, role"
                " FROM org_keys WHERE org_id = ? ORDER BY rowid",
                (org_id,),
            )
        ]
        roots = [
            row[0]
            for row in self._fetchall(
                "SELECT root FROM org_roots WHERE org_id = ? ORDER BY rowid", (org_id,)
            )
        ]
        github_orgs = [
            row[0]
            for row in self._fetchall(
                "SELECT slug FROM org_github_orgs WHERE org_id = ? ORDER BY rowid",
                (org_id,),
            )
        ]
        sso_members = [
            OrgSSOMember(
                subject=row[0],
                first_seen_at=row[1],
                last_seen_at=row[2],
                sign_in_count=row[3],
            )
            for row in self._fetchall(
                "SELECT subject, first_seen_at, last_seen_at, sign_in_count"
                " FROM sso_members WHERE org_id = ? ORDER BY subject",
                (org_id,),
            )
        ]
        usage = self._fetchone(
            "SELECT usage_period, usage_count, monthly_request_quota, plan,"
            " stripe_customer_id, stripe_subscription_id, plan_status,"
            " cancel_at_period_end"
            " FROM orgs WHERE org_id = ?",
            (org_id,),
        )
        return Org(
            org_id=org_id,
            name=name,
            created_at=created_at,
            keys=keys,
            workspace_roots=roots,
            github_orgs=github_orgs,
            sso_members=sso_members,
            usage_period="" if usage is None else str(usage[0]),
            usage_count=0 if usage is None else int(usage[1]),
            monthly_request_quota=0 if usage is None else int(usage[2]),
            plan=("community" if usage is None or usage[3] is None else str(usage[3])),
            stripe_customer_id=("" if usage is None else str(usage[4] or "")),
            stripe_subscription_id=("" if usage is None else str(usage[5] or "")),
            plan_status="" if usage is None else str(usage[6] or ""),
            cancel_at_period_end=(False if usage is None else bool(int(usage[7] or 0))),
        )

    def _require_org(self, org_id: str) -> tuple[str, str, str]:
        row = self._fetchone(
            "SELECT org_id, name, created_at FROM orgs WHERE org_id = ?", (org_id,)
        )
        if row is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return row[0], row[1], row[2]

    def list_orgs(self) -> list[Org]:
        with self._lock:
            return [
                self._org_from_rows(row)
                for row in self._fetchall(
                    "SELECT org_id, name, created_at FROM orgs ORDER BY org_id"
                )
            ]

    def get_org(self, org_id: str) -> Org | None:
        with self._lock:
            row = self._fetchone(
                "SELECT org_id, name, created_at FROM orgs WHERE org_id = ?", (org_id,)
            )
            return None if row is None else self._org_from_rows(row)

    def import_org(self, org: Org) -> None:
        """Insert a fully-formed org, preserving key hashes (backend migration)."""
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute(
                    "INSERT INTO orgs(org_id, name, created_at, usage_period,"
                    " usage_count, monthly_request_quota, plan,"
                    " stripe_customer_id, stripe_subscription_id, plan_status,"
                    " cancel_at_period_end)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        org.org_id,
                        org.name,
                        org.created_at,
                        org.usage_period,
                        org.usage_count,
                        org.monthly_request_quota,
                        org.plan,
                        org.stripe_customer_id,
                        org.stripe_subscription_id,
                        org.plan_status,
                        1 if org.cancel_at_period_end else 0,
                    ),
                )
                for key in org.keys:
                    self._conn.execute(
                        "INSERT INTO org_keys"
                        "(key_id, org_id, key_hash, label, created_at,"
                        " last_used_at, revoked, role) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            key.key_id,
                            org.org_id,
                            key.key_hash,
                            key.label,
                            key.created_at,
                            key.last_used_at,
                            int(key.revoked),
                            key.role,
                        ),
                    )
                for root in org.workspace_roots:
                    self._conn.execute(
                        "INSERT INTO org_roots(org_id, root) VALUES (?, ?)",
                        (org.org_id, root),
                    )
                for slug in org.github_orgs:
                    self._conn.execute(
                        "INSERT INTO org_github_orgs(org_id, slug) VALUES (?, ?)",
                        (org.org_id, slug),
                    )
                for member in org.sso_members:
                    self._conn.execute(
                        "INSERT INTO sso_members"
                        "(org_id, subject, first_seen_at, last_seen_at,"
                        " sign_in_count) VALUES (?, ?, ?, ?, ?)",
                        (
                            org.org_id,
                            member.subject,
                            member.first_seen_at,
                            member.last_seen_at,
                            member.sign_in_count,
                        ),
                    )
                self._conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                self._rollback()
                raise OrgRegistryError(f"org {org.org_id!r} already exists") from exc
            except sqlite3.Error as exc:
                self._rollback()
                raise OrgRegistryError(f"import_org failed: {exc}") from exc

    def create_org(self, name: str, org_id: str | None = None) -> tuple[Org, str]:
        """Create an org and return it with its first plaintext API key."""
        resolved_id = _resolve_org_id(name, org_id)
        record, plaintext = _new_key_record("initial", role="admin")
        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute(
                    "INSERT INTO orgs(org_id, name, created_at) VALUES (?, ?, ?)",
                    (resolved_id, name.strip(), _utcnow()),
                )
                self._conn.execute(
                    "INSERT INTO org_keys"
                    "(key_id, org_id, key_hash, label, created_at, role)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        record.key_id,
                        resolved_id,
                        record.key_hash,
                        record.label,
                        record.created_at,
                        record.role,
                    ),
                )
                self._conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                self._rollback()
                raise OrgRegistryError(f"org {resolved_id!r} already exists") from exc
            except sqlite3.Error as exc:
                self._rollback()
                raise OrgRegistryError(f"create_org failed: {exc}") from exc
        logger.info(
            "event=org_created org_id=%s key_id=%s role=%s",
            resolved_id,
            record.key_id,
            record.role,
        )
        org = self.get_org(resolved_id)
        if org is None:
            raise OrgRegistryError(f"org {resolved_id!r} missing after insert")
        return org, plaintext

    def issue_key(self, org_id: str, label: str = "", role: OrgRole = "member") -> str:
        """Issue an additional API key for an org; returns plaintext once."""
        record, plaintext = _new_key_record(label, role=role)
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "INSERT INTO org_keys"
                    "(key_id, org_id, key_hash, label, created_at, role)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        record.key_id,
                        org_id,
                        record.key_hash,
                        record.label,
                        record.created_at,
                        record.role,
                    ),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"issue_key failed: {exc}") from exc
        logger.info(
            "event=org_key_issued org_id=%s key_id=%s role=%s",
            org_id,
            record.key_id,
            record.role,
        )
        return plaintext

    def add_workspace_root(self, org_id: str, root: str) -> Org:
        """Grant an org access to a repo root path (stored resolved)."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._require_org(org_id)
            try:
                cursor = self._conn.execute(
                    "INSERT OR IGNORE INTO org_roots(org_id, root) VALUES (?, ?)",
                    (org_id, resolved),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"add_workspace_root failed: {exc}") from exc
            if cursor.rowcount == 0:
                org = self.get_org(org_id)
                if org is None:
                    raise OrgRegistryError(f"org {org_id!r} does not exist")
                return org
        logger.info("event=org_roots_updated org_id=%s action=add root=%s", org_id, resolved)
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def remove_workspace_root(self, org_id: str, root: str) -> Org:
        """Revoke an org's access to a repo root path."""
        resolved = str(Path(root).expanduser().resolve())
        with self._lock:
            self._require_org(org_id)
            try:
                cursor = self._conn.execute(
                    "DELETE FROM org_roots WHERE org_id = ? AND root = ?",
                    (org_id, resolved),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"remove_workspace_root failed: {exc}") from exc
            if cursor.rowcount == 0:
                raise OrgRegistryError(f"org {org_id!r} has no workspace root {resolved!r}")
        logger.info("event=org_roots_updated org_id=%s action=remove root=%s", org_id, resolved)
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_workspace_roots(self, org_id: str, roots: list[str]) -> Org:
        """Atomically replace an org's workspace-root list in one transaction.

        Wanted roots are resolved once and swapped in wholesale, so
        concurrent replacements cannot interleave and stored roots are never
        re-resolved — a stored path that has since become a symlink
        elsewhere is still dropped.
        """
        wanted = list(dict.fromkeys(str(Path(root).expanduser().resolve()) for root in roots))
        with self._lock:
            self._require_org(org_id)
            previous = [
                row[0]
                for row in self._fetchall("SELECT root FROM org_roots WHERE org_id = ?", (org_id,))
            ]
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute("DELETE FROM org_roots WHERE org_id = ?", (org_id,))
                for root in wanted:
                    self._conn.execute(
                        "INSERT INTO org_roots(org_id, root) VALUES (?, ?)",
                        (org_id, root),
                    )
                self._conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback()
                raise OrgRegistryError(f"set_workspace_roots failed: {exc}") from exc
        for root in previous:
            if root not in wanted:
                logger.info(
                    "event=org_roots_updated org_id=%s action=remove root=%s",
                    org_id,
                    root,
                )
        for root in wanted:
            if root not in previous:
                logger.info(
                    "event=org_roots_updated org_id=%s action=add root=%s",
                    org_id,
                    root,
                )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_github_orgs(self, org_id: str, slugs: list[str]) -> Org:
        """Atomically replace an org's GitHub-org SSO allowlist."""
        wanted = list(dict.fromkeys(_normalize_github_slug(s) for s in slugs))
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self._conn.execute("DELETE FROM org_github_orgs WHERE org_id = ?", (org_id,))
                for slug in wanted:
                    self._conn.execute(
                        "INSERT INTO org_github_orgs(org_id, slug) VALUES (?, ?)",
                        (org_id, slug),
                    )
                self._conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback()
                raise OrgRegistryError(f"set_github_orgs failed: {exc}") from exc
        logger.info(
            "event=org_github_orgs_updated org_id=%s slugs=%s",
            org_id,
            ",".join(wanted),
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def orgs_by_github_slug(self, slug: str) -> list[str]:
        """Org ids whose GitHub-org allowlist contains ``slug``."""
        needle = slug.strip().lower()
        with self._lock:
            return [
                row[0]
                for row in self._fetchall(
                    "SELECT org_id FROM org_github_orgs WHERE slug = ? ORDER BY org_id",
                    (needle,),
                )
            ]

    def set_monthly_quota(self, org_id: str, quota: int) -> Org:
        """Set the org's monthly metered-request quota (0 = unlimited)."""
        if quota < 0:
            raise OrgRegistryError("quota must be >= 0")
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "UPDATE orgs SET monthly_request_quota = ? WHERE org_id = ?",
                    (quota, org_id),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"set_monthly_quota failed: {exc}") from exc
        logger.info("event=org_quota_updated org_id=%s quota=%d", org_id, quota)
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def set_plan(self, org_id: str, plan: str) -> Org:
        """Set the org's billing plan id (validated by the billing layer)."""
        if not plan or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "UPDATE orgs SET plan = ? WHERE org_id = ?",
                    (plan, org_id),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"set_plan failed: {exc}") from exc
        logger.info("event=org_plan_updated org_id=%s plan=%s", org_id, plan)
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def record_billing_state(
        self,
        org_id: str,
        *,
        plan: str,
        plan_status: str,
        stripe_customer_id: str,
        stripe_subscription_id: str,
        cancel_at_period_end: bool = False,
    ) -> Org:
        """Atomically persist plan + Stripe linkage from a billing webhook."""
        if not plan or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in plan):
            raise OrgRegistryError(f"invalid plan id {plan!r}")
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "UPDATE orgs SET plan = ?, plan_status = ?,"
                    " stripe_customer_id = ?, stripe_subscription_id = ?,"
                    " cancel_at_period_end = ?"
                    " WHERE org_id = ?",
                    (
                        plan,
                        plan_status,
                        stripe_customer_id,
                        stripe_subscription_id,
                        1 if cancel_at_period_end else 0,
                        org_id,
                    ),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"record_billing_state failed: {exc}") from exc
        logger.info(
            "event=org_billing_updated org_id=%s plan=%s status=%s",
            org_id,
            plan,
            plan_status,
        )
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def _meter_request(self, org_id: str) -> int:
        # Single-statement metered-use counter: resets on the first use
        # of a new UTC month, else increments. RETURNING makes the
        # assigned slot atomic — cross-process races can't leak a
        # competitor's count into this request's enforcement check.
        period = _usage_period()
        row = self._conn.execute(
            "UPDATE orgs SET"
            " usage_period = ?,"
            " usage_count = CASE"
            "   WHEN usage_period != ? THEN 1"
            "   ELSE usage_count + 1 END"
            " WHERE org_id = ?"
            " RETURNING usage_count",
            (period, period, org_id),
        ).fetchone()
        return int(row[0]) if row is not None else 0

    def record_metered_request(self, org_id: str) -> int:
        """Increment the org's monthly metered-request counter; returns the
        assigned slot count (0 for unknown orgs)."""
        with self._lock:
            try:
                return self._meter_request(org_id)
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"record_metered_request failed: {exc}") from exc

    def record_sso_sign_in(self, org_id: str, subject: str) -> Org:
        """Upsert the SSO member directory entry for ``subject``."""
        now = _utcnow()
        with self._lock:
            self._require_org(org_id)
            try:
                self._conn.execute(
                    "INSERT INTO sso_members"
                    "(org_id, subject, first_seen_at, last_seen_at,"
                    " sign_in_count) VALUES (?, ?, ?, ?, 1)"
                    " ON CONFLICT(org_id, subject) DO UPDATE SET"
                    " last_seen_at = excluded.last_seen_at,"
                    " sign_in_count = sso_members.sign_in_count + 1",
                    (org_id, subject, now, now),
                )
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"record_sso_sign_in failed: {exc}") from exc
        org = self.get_org(org_id)
        if org is None:
            raise OrgRegistryError(f"org {org_id!r} does not exist")
        return org

    def revoke_key(self, key_id: str) -> bool:
        """Revoke a key by its key id. Returns True when a key was revoked."""
        with self._lock:
            try:
                cursor = self._conn.execute(
                    "UPDATE org_keys SET revoked = 1 WHERE key_id = ? AND revoked = 0",
                    (key_id,),
                )
                if cursor.rowcount == 0:
                    return False
                row = self._fetchone("SELECT org_id FROM org_keys WHERE key_id = ?", (key_id,))
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"revoke_key failed: {exc}") from exc
        org_id = row[0] if row else ""
        logger.info("event=org_key_revoked org_id=%s key_id=%s", org_id, key_id)
        return True

    def delete_org(self, org_id: str) -> Org | None:
        """Remove an org and all of its keys, roots, and memberships.

        Child-table rows go in the same ``BEGIN IMMEDIATE`` transaction so a
        crash can't leave orphaned keys or roots behind. Returns the removed
        org, or ``None`` when the org doesn't exist.
        """
        with self._lock:
            org = self.get_org(org_id)
            if org is None:
                return None
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                try:
                    for sql in (
                        "DELETE FROM org_keys WHERE org_id = ?",
                        "DELETE FROM org_roots WHERE org_id = ?",
                        "DELETE FROM org_github_orgs WHERE org_id = ?",
                        "DELETE FROM sso_members WHERE org_id = ?",
                        "DELETE FROM orgs WHERE org_id = ?",
                    ):
                        self._conn.execute(sql, (org_id,))
                    self._conn.execute("COMMIT")
                except BaseException:
                    self._rollback()
                    raise
            except sqlite3.Error as exc:
                raise OrgRegistryError(f"delete_org failed: {exc}") from exc
        logger.info("event=org_deleted org_id=%s keys=%d", org_id, len(org.keys))
        return org

    def resolve_key_metered(self, token: str, *, record_use: bool = True) -> tuple[str | None, int]:
        """Resolve + meter; returns ``(org_id, assigned_usage_count)``.

        ``assigned_usage_count`` is the slot this request's own increment
        took in the org's monthly counter (0 when the token doesn't
        resolve or ``record_use=False``) — the race-precise value quota
        enforcement must check, not a re-read of the org.
        """
        parsed = _parse_key(token.strip())
        if parsed is None:
            return None, 0
        key_id, secret = parsed
        presented_hash = _hash_secret(secret)
        with self._lock:
            row = self._fetchone(
                "SELECT org_id, key_hash, revoked FROM org_keys WHERE key_id = ?",
                (key_id,),
            )
            if row is None or row[2] or not hmac.compare_digest(row[1], presented_hash):
                return None, 0
            assigned = 0
            if record_use:
                try:
                    self._conn.execute(
                        "UPDATE org_keys SET last_used_at = ? WHERE key_id = ?",
                        (_utcnow(), key_id),
                    )
                    assigned = self._meter_request(str(row[0]))
                except sqlite3.Error as exc:
                    raise OrgRegistryError(f"resolve_key failed: {exc}") from exc
            return str(row[0]), assigned

    def resolve_key(self, token: str, *, record_use: bool = True) -> str | None:
        """Resolve a presented ``alk_`` (or legacy ``pmk_``) key to its org id, or None.

        Revoked keys never resolve. On success the key's ``last_used_at`` is
        stamped — the metering hook the SaaS layer builds on. Pass
        ``record_use=False`` for read-only lookups (e.g. rate-limit bucketing)
        that must not write the store.
        """
        return self.resolve_key_metered(token, record_use=record_use)[0]


def migrate_registry(source: OrgStore, dest: OrgStore) -> int:
    """Copy every org from ``source`` into an empty ``dest``; returns the count.

    Key hashes, labels, revocation, ``last_used_at``, and workspace roots carry
    over, so existing plaintext ``pmk_`` keys keep resolving after a backend
    switch (file ↔ SQLite). ``dest`` must be empty — merging is refused to
    keep the operation predictable. A mid-copy failure leaves ``dest``
    partially populated; re-run against a fresh store.
    """
    orgs = source.list_orgs()
    if dest.list_orgs():
        raise OrgRegistryError("destination org store is not empty; refusing to merge")
    for org in orgs:
        dest.import_org(org)
    logger.info(
        "event=org_store_migrated orgs=%d keys=%d",
        len(orgs),
        sum(len(o.keys) for o in orgs),
    )
    return len(orgs)


def org_registry_for_path(store_path: Path | str, backend: str | None = None) -> OrgStore:
    """Build the registry backend for a store path.

    ``backend`` is ``file`` (default), ``sqlite``, or ``postgres``; when
    unset it reads ``ATTESTLINE_ORG_BACKEND``. For ``postgres`` the path
    argument is reinterpreted as the connection DSN — pass it as a plain
    string, since ``Path`` normalization collapses the ``://``. Unknown
    values raise ``OrgRegistryError``.
    """
    selected = (
        (backend if backend is not None else os.environ.get(ENV_ORG_BACKEND, BACKEND_FILE))
        .strip()
        .lower()
    )
    if selected == BACKEND_SQLITE:
        return SQLiteOrgRegistry(store_path if isinstance(store_path, Path) else Path(store_path))
    if selected == BACKEND_POSTGRES:
        # Inline import is the documented exception to the top-of-module
        # rule: pg_tenancy imports Org/model helpers from this module, so a
        # top-level import here would be circular. The lazy import also
        # keeps ``import attestline`` psycopg-free for non-postgres users.
        from .pg_tenancy import PostgresOrgStore

        return PostgresOrgStore(str(store_path))
    if selected in {"", BACKEND_FILE}:
        return OrgRegistry(store_path if isinstance(store_path, Path) else Path(store_path))
    raise OrgRegistryError(
        f"unknown {ENV_ORG_BACKEND} value {selected!r}: "
        f"expected '{BACKEND_FILE}', '{BACKEND_SQLITE}',"
        f" or '{BACKEND_POSTGRES}'"
    )


def default_org_registry(env: dict[str, str] | None = None) -> OrgStore | None:
    """Build a registry when ``ATTESTLINE_ORG_STORE`` is set, else None.

    Backend is selected by ``ATTESTLINE_ORG_BACKEND`` (``file`` default,
    ``sqlite`` for multi-writer deployments, ``postgres`` for a shared
    database). With ``postgres``, the DSN may come from either
    ``ATTESTLINE_PG_DSN`` or ``ATTESTLINE_ORG_STORE`` itself.
    """
    environ = env if env is not None else os.environ
    backend = environ.get(ENV_ORG_BACKEND, "").strip()
    raw = environ.get(ENV_ORG_STORE, "").strip()
    if backend.lower() == BACKEND_POSTGRES:
        raw = environ.get(ENV_PG_DSN, "").strip() or raw
    if not raw:
        return None
    if backend.lower() == BACKEND_POSTGRES:
        # Raw string, not Path: Path normalization would collapse the
        # "://" in the DSN.
        return org_registry_for_path(raw, backend)
    return org_registry_for_path(Path(raw), backend)
