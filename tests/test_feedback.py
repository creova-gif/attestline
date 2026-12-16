"""Tests for opt-in finding-verdict capture (proprietary-resources moat)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from attestline.cli import main
from attestline.feedback import (
    EXPORT_SCHEMA,
    ExceptionCategory,
    FindingVerdict,
    Verdict,
    VerdictStore,
    export_labels,
    finding_fingerprint,
    load_report_findings,
    make_verdict,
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


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
