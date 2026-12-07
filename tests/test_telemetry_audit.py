from __future__ import annotations

from attestline.models import RepoMap, TelemetryContract
from attestline.telemetry_audit import audit_telemetry_alignment


def _repo_map() -> RepoMap:
    return RepoMap(
        repo_root=".",
        models=[],
        routes=[],
        telemetry=[
            TelemetryContract(
                event_name="audit.completed",
                source_kind="track_event",
                properties=["audit_id", "score", "findings"],
                file_path="telemetry/events.py",
                line=52,
            ),
            TelemetryContract(
                event_name="index.completed",
                source_kind="track_event",
                properties=["files", "skipped", "sha"],
                file_path="telemetry/events.py",
                line=71,
            ),
        ],
        adrs=[],
    )


def test_audit_marks_aligned_mismatch_missing_undocumented() -> None:
    prd = (
        "REQ-1\n"
        "`telemetry:audit.completed(audit_id, score)`\n"
        "`telemetry:index.completed(files, skipped, extra_prop)`\n"
        "`telemetry:prd.verified(req_id)`\n"
    )
    report = audit_telemetry_alignment(prd, _repo_map())

    by_name = {row.event_name: row for row in report.rows}
    assert by_name["audit.completed"].status == "aligned"
    assert by_name["index.completed"].status == "mismatch"
    assert by_name["index.completed"].missing_properties == ["extra_prop"]
    assert by_name["prd.verified"].status == "missing"
    assert by_name["prd.verified"].citation == "— never emitted"
    assert report.total_spec_events == 3
    assert report.total_code_events == 2
    assert report.aligned_events == 1
    assert report.mismatched_events == 1
    assert report.missing_events == 1
    assert report.undocumented_events == 0


def test_undeclared_code_event_is_undocumented() -> None:
    report = audit_telemetry_alignment("# PRD\n", _repo_map())
    assert report.undocumented_events == 2
    assert all(row.status == "undocumented" for row in report.rows)
    assert report.missing_events == 0
