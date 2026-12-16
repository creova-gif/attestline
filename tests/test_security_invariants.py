"""Security invariant tests — pin threat-model mitigations to the code.

Each test here guards a claim made in docs/THREAT_MODEL.md: file
permissions on credential stores and the audit log, the markdown table
injection escape, and the non-loopback bind guard. These run in the normal
pytest CI gate so a refactor that silently weakens a control fails CI.
"""

from __future__ import annotations

import stat
from pathlib import Path

import pytest


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_json_org_store_is_owner_only(tmp_path: Path) -> None:
    from attestline.tenancy import OrgRegistry

    store = tmp_path / "orgs.json"
    OrgRegistry(store).create_org("acme")
    assert _mode(store) == 0o600


def test_sqlite_org_store_is_owner_only(tmp_path: Path) -> None:
    from attestline.tenancy import org_registry_for_path

    store = tmp_path / "orgs.db"
    org_registry_for_path(store, backend="sqlite").create_org("acme")
    assert _mode(store) == 0o600
    # WAL siblings carry the same key hashes while the connection is open.
    wal = Path(str(store) + "-wal")
    shm = Path(str(store) + "-shm")
    if wal.exists():
        assert _mode(wal) == 0o600
    if shm.exists():
        assert _mode(shm) == 0o600


def test_audit_log_is_owner_only(tmp_path: Path) -> None:
    from attestline.audit_log import FileAuditStore

    path = tmp_path / "audit.jsonl"
    FileAuditStore(path).append("auth_failure", {"org_id": "acme"})
    assert _mode(path) == 0o600


def test_audit_log_permissive_file_is_tightened(tmp_path: Path) -> None:
    from attestline.audit_log import FileAuditStore

    path = tmp_path / "audit.jsonl"
    path.write_text("")
    path.chmod(0o644)
    FileAuditStore(path).append("auth_failure", {})
    assert _mode(path) == 0o600


def test_audit_log_rotation_keeps_owner_only(tmp_path: Path) -> None:
    from attestline.audit_log import FileAuditStore

    store = FileAuditStore(tmp_path / "audit.jsonl", max_bytes=1600)
    for _ in range(12):
        store.append("e", {"k": "x" * 60})
    assert store.rotated_path.exists()
    assert _mode(store.store_path) == 0o600
    assert _mode(store.rotated_path) == 0o600


def test_escape_markdown_cell_neutralizes_injection() -> None:
    from attestline.tickets import _escape_markdown_cell

    assert _escape_markdown_cell("a|b") == "a\\|b"
    assert _escape_markdown_cell("row1\nrow2|cell") == "row1 row2\\|cell"
    assert _escape_markdown_cell("  pad\r\nnext  ") == "pad next"


def test_bind_guard_rejects_public_host_without_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from api.server import run_server

    monkeypatch.delenv("ATTESTLINE_API_TOKEN", raising=False)
    with pytest.raises(Exception, match="ATTESTLINE_API_TOKEN"):
        run_server(host="0.0.0.0", port=9999)
