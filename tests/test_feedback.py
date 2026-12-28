"""Tests for opt-in finding-verdict capture (proprietary-resources moat)."""

from __future__ import annotations

import email.message
import io
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.server import create_app
from attestline.audit_log import FileAuditStore
from attestline.cli import main
from attestline.feedback import (
    EXPORT_SCHEMA,
    ExceptionCategory,
    FindingVerdict,
    Verdict,
    VerdictStore,
    VerdictSubmissionRecord,
    VerdictSubmissionStore,
    export_labels,
    finding_fingerprint,
    load_report_findings,
    make_verdict,
    submit_labels,
)
from attestline.models import DriftFinding, DriftReport


def _finding(**overrides: object) -> DriftFinding:
    base: dict[str, object] = {
        "category": "missing_field",
        "severity": "high",
        "spec_reference": "Plan.tier: str",
        "code_citation": "app/models.py:4",
        "message": "field missing",
        "remediation": "add it",
    }
    base.update(overrides)
    return DriftFinding.model_validate(base)


def _report(tmp_path: Path, findings: list[DriftFinding]) -> Path:
    report = DriftReport.model_validate(
        {
            "prd_path": "PRD.md",
            "status": "DONE",
            "alignment_score": {
                "overall_score": 80,
                "deterministic_score": 80,
                "workflow_score": 80,
                "has_acceptance_cards": True,
                "has_rollback_section": True,
                "has_out_of_scope_section": True,
                "has_adr_references": True,
            },
            "total_spec_contracts": 5,
            "matched_contracts": 4,
            "total_citations_checked": 3,
            "fabricated_citations_count": 0,
            "findings": [f.model_dump(mode="json") for f in findings],
        }
    )
    path = tmp_path / "report.json"
    path.write_text(report.model_dump_json(indent=2))
    return path


def test_fingerprint_is_stable_across_runs() -> None:
    assert finding_fingerprint(_finding()) == finding_fingerprint(_finding())
    assert finding_fingerprint(_finding()) != finding_fingerprint(_finding(message="different"))


def test_record_and_list_roundtrip(tmp_path: Path) -> None:
    store = VerdictStore(tmp_path / "verdicts.jsonl")
    verdict = make_verdict(
        fingerprint="abcdef0123456789",
        verdict="false_positive",
        exception_category="vendored_code",
        note="generated",
        finding=_finding(),
    )
    store.record(verdict)
    labels = store.labels()
    assert len(labels) == 1
    assert labels[0].fingerprint == "abcdef0123456789"
    assert labels[0].verdict == Verdict.FALSE_POSITIVE
    assert labels[0].exception_category == ExceptionCategory.VENDORED_CODE
    assert labels[0].spec_reference == "Plan.tier: str"
    assert labels[0].drift_category == "missing_field"


def test_store_files_are_owner_only(tmp_path: Path) -> None:
    path = tmp_path / "verdicts.jsonl"
    VerdictStore(path).record(make_verdict(fingerprint="abcdef0123456789", verdict="fixed"))
    assert path.stat().st_mode & 0o777 == 0o600


def test_export_json_is_schema_versioned_and_self_contained(tmp_path: Path) -> None:
    path = tmp_path / "verdicts.jsonl"
    store = VerdictStore(path)
    store.record(
        make_verdict(
            fingerprint="abcdef0123456789",
            verdict="true_positive",
            finding=_finding(),
        )
    )
    payload = json.loads(export_labels(path))
    assert payload["schema"] == EXPORT_SCHEMA
    assert payload["labels"][0]["fingerprint"] == "abcdef0123456789"
    assert payload["labels"][0]["code_citation"] == "app/models.py:4"
    # jsonl export round-trips through the same model
    lines = export_labels(path, fmt="jsonl").strip().splitlines()
    assert FindingVerdict.model_validate_json(lines[0]).verdict == Verdict.TRUE_POSITIVE


def test_record_emits_audit_event_when_store_configured(tmp_path: Path) -> None:
    from attestline.audit_log import FileAuditStore

    audit_path = tmp_path / "audit.jsonl"
    audit = FileAuditStore(audit_path)
    VerdictStore(tmp_path / "v.jsonl").record(
        make_verdict(fingerprint="abcdef0123456789", verdict="duplicate"),
        audit=audit,
    )
    events = audit.query()
    assert len(events) == 1
    assert events[0].event == "feedback_verdict"
    assert events[0].fields["verdict"] == "duplicate"


def test_load_report_findings_rejects_malformed(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"not": "a report"}')
    with pytest.raises(ValueError):
        load_report_findings(bad)


def test_cli_verdict_full_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    report = _report(tmp_path, [_finding(), _finding(message="other")])

    # discovery mode: --from-drift without --verdict prints the index table
    assert main(["verdict", "--from-drift", str(report)]) == 0
    out = capsys.readouterr().out
    assert "[0]" in out and "[1]" in out
    fp = finding_fingerprint(_finding())
    assert fp in out

    # record via report + index
    rc = main(
        [
            "verdict",
            "--from-drift",
            str(report),
            "--index",
            "0",
            "--verdict",
            "false_positive",
            "--category",
            "test_fixture",
            "--note",
            "fixture only",
        ]
    )
    assert rc == 0
    assert fp in capsys.readouterr().out

    # list
    assert main(["verdict", "--list"]) == 0
    out = capsys.readouterr().out
    assert "false_positive" in out and "test_fixture" in out

    # export to file
    out_path = tmp_path / "export.json"
    assert main(["verdict", "--export", "--out", str(out_path)]) == 0
    payload = json.loads(out_path.read_text())
    assert payload["schema"] == EXPORT_SCHEMA
    assert payload["labels"][0]["note"] == "fixture only"


def test_cli_verdict_index_out_of_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    report = _report(tmp_path, [_finding()])
    rc = main(["verdict", "--from-drift", str(report), "--index", "5", "--verdict", "fixed"])
    assert rc == 2
    assert "out of range" in capsys.readouterr().err


def test_cli_verdict_requires_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    rc = main(["verdict", "--verdict", "fixed"])
    assert rc == 2
    assert "--fingerprint" in capsys.readouterr().err


def test_cli_verdict_empty_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["verdict", "--list"]) == 0
    assert "no verdicts" in capsys.readouterr().out


def test_cli_verdict_audit_log_records_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    audit_path = tmp_path / "audit.jsonl"
    monkeypatch.setenv("ATTESTLINE_AUDIT_LOG", str(audit_path))
    store = tmp_path / "v.jsonl"
    rc = main(
        [
            "verdict",
            "--fingerprint",
            "abcdef0123456789",
            "--verdict",
            "wont_fix",
            "--store",
            str(store),
        ]
    )
    assert rc == 0
    content = audit_path.read_text()
    assert "feedback_verdict" in content
    monkeypatch.delenv("ATTESTLINE_AUDIT_LOG", raising=False)
    assert not os.environ.get("ATTESTLINE_AUDIT_LOG")


# ---------------------------------------------------------------------------
# verdict --submit + /v1/feedback/verdicts (authorized collection path)
# ---------------------------------------------------------------------------


def test_submit_labels_posts_export_document(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    store = tmp_path / "verdicts.jsonl"
    VerdictStore(store).record(
        make_verdict(
            fingerprint="abcdef0123456789",
            verdict="false_positive",
            exception_category="vendored_code",
            note="generated file",
        )
    )
    captured: dict[str, object] = {}

    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> io.BytesIO:
        captured["url"] = req.full_url
        captured["token"] = req.headers.get("X-attestline-token")
        captured["body"] = req.data
        return io.BytesIO(
            b'{"accepted": 1, "org_id": "partner-org", "received_at": "2026-01-01T00:00:00Z"}'
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    receipt = submit_labels("http://partner.local/", "org-key-1", store_path=store)

    assert captured["url"] == "http://partner.local/v1/feedback/verdicts"
    assert captured["token"] == "org-key-1"
    body_bytes = captured["body"]
    assert isinstance(body_bytes, bytes)
    posted = json.loads(body_bytes)
    assert posted["schema"] == EXPORT_SCHEMA
    assert posted["labels"][0]["verdict"] == "false_positive"
    assert receipt["accepted"] == 1


def test_submit_labels_http_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_urlopen(req: urllib.request.Request, timeout: int = 0) -> object:
        raise urllib.error.HTTPError(
            req.full_url,
            401,
            "unauthorized",
            hdrs=email.message.Message(),
            fp=io.BytesIO(b"bad token"),
        )

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(RuntimeError, match="HTTP 401"):
        submit_labels("http://x", "tok", store_path=tmp_path / "v.jsonl")


def test_verdict_submission_store_is_org_scoped_and_owner_only(tmp_path: Path) -> None:
    store = VerdictSubmissionStore(tmp_path / "subs.jsonl")
    label = make_verdict(fingerprint="abcdef0123456789", verdict="fixed")
    store.append(
        VerdictSubmissionRecord(
            org_id="acme", submitted_at="t1", exported_at="e1", labels=[label]
        )
    )
    store.append(
        VerdictSubmissionRecord(org_id="beta", submitted_at="t2", labels=[])
    )
    acme = store.submissions(org_id="acme")
    assert len(acme) == 1 and acme[0].labels[0].verdict == Verdict.FIXED
    assert len(store.submissions()) == 2
    assert (tmp_path / "subs.jsonl").stat().st_mode & 0o777 == 0o600


def test_verdict_submission_endpoint_roundtrip(tmp_path: Path) -> None:
    """Partner export → POST → collected → GET reflects exactly what was shared."""
    store = tmp_path / "verdicts.jsonl"
    vs = VerdictStore(store)
    vs.record(
        make_verdict(
            fingerprint="abcdef0123456789",
            verdict="false_positive",
            exception_category="vendored_code",
            note="generated file, vendor fork",
            finding=_finding(),
        )
    )
    vs.record(make_verdict(fingerprint="bbbbccccddddeeee", verdict="fixed"))
    app = create_app(
        api_token="admintoken",
        audit_store=FileAuditStore(tmp_path / "audit.jsonl"),
        verdict_store=VerdictSubmissionStore(tmp_path / "subs.jsonl"),
    )
    client = TestClient(app)
    headers = {"Authorization": "Bearer admintoken"}

    body = json.loads(export_labels(store))
    assert client.post("/v1/feedback/verdicts", json=body).status_code == 401

    resp = client.post("/v1/feedback/verdicts", json=body, headers=headers)
    assert resp.status_code == 200
    assert resp.json()["accepted"] == 2

    history = client.get("/v1/feedback/verdicts", headers=headers)
    assert history.status_code == 200
    payload = history.json()
    assert payload["configured"] is True
    assert len(payload["entries"]) == 1
    entry = payload["entries"][0]
    assert entry["accepted"] == 2
    assert entry["verdicts"] == {"false_positive": 1, "fixed": 1}
    assert entry["categories"] == {"vendored_code": 1}
    # lossless collection: free-text notes survive intact
    assert entry["labels"][0]["note"] == "generated file, vendor fork"
    assert entry["labels"][0]["spec_reference"] == "Plan.tier: str"


def test_verdict_submission_fails_closed_without_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ATTESTLINE_VERDICT_STORE", raising=False)
    app = create_app(api_token="admintoken")
    client = TestClient(app)
    resp = client.post(
        "/v1/feedback/verdicts",
        json={"schema": EXPORT_SCHEMA, "labels": []},
        headers={"Authorization": "Bearer admintoken"},
    )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"]


def test_verdict_submission_rejects_wrong_schema(tmp_path: Path) -> None:
    app = create_app(
        api_token="admintoken",
        audit_store=FileAuditStore(tmp_path / "audit.jsonl"),
        verdict_store=VerdictSubmissionStore(tmp_path / "subs.jsonl"),
    )
    client = TestClient(app)
    resp = client.post(
        "/v1/feedback/verdicts",
        json={"schema": "other/9", "labels": []},
        headers={"Authorization": "Bearer admintoken"},
    )
    assert resp.status_code == 400
    assert "unsupported verdict export schema" in resp.json()["detail"]


def test_cli_verdict_submit_requires_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "v.jsonl"
    VerdictStore(store).record(
        make_verdict(fingerprint="abcdef0123456789", verdict="fixed")
    )
    monkeypatch.delenv("ATTESTLINE_API_TOKEN", raising=False)
    rc = main(["verdict", "--submit", "--store", str(store)])
    assert rc == 2
    assert "--api-token" in capsys.readouterr().err


def test_cli_verdict_submit_empty_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    rc = main(["verdict", "--submit", "--store", str(tmp_path / "v.jsonl")])
    assert rc == 0
    assert "nothing to submit" in capsys.readouterr().out


def test_cli_verdict_submit_posts_labels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "v.jsonl"
    VerdictStore(store).record(
        make_verdict(fingerprint="abcdef0123456789", verdict="wont_fix")
    )
    captured: dict[str, object] = {}

    def fake_submit(
        api_url: str, api_token: str, *, store_path: Path, timeout: int = 60
    ) -> dict[str, Any]:
        captured["api_url"] = api_url
        captured["api_token"] = api_token
        captured["store_path"] = store_path
        return {"accepted": 1, "org_id": "partner-org", "received_at": "2026-01-01T00:00:00Z"}

    monkeypatch.setattr("attestline.cli.submit_labels", fake_submit)
    rc = main(
        [
            "verdict",
            "--submit",
            "--store",
            str(store),
            "--api-url",
            "http://partner.local",
            "--api-token",
            "org-key-1",
        ]
    )
    assert rc == 0
    assert "Submitted 1 verdict(s)" in capsys.readouterr().out
    assert captured["api_url"] == "http://partner.local"
    assert captured["api_token"] == "org-key-1"
    assert captured["store_path"] == store


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
