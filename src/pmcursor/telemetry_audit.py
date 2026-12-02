from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from pmcursor.drift import SPEC_TELEMETRY_RE
from pmcursor.models import RepoMap, TelemetrySourceKind

TelemetryAuditStatus = Literal[
    "aligned",
    "mismatch",
    "missing",
    "undocumented",
]


class TelemetryAuditRow(BaseModel):
    """One telemetry event's spec-vs-code alignment status."""

    model_config = ConfigDict(frozen=True)

    event_name: str
    properties: list[str] = Field(default_factory=list)
    citation: str
    source_kind: TelemetrySourceKind | None = None
    status: TelemetryAuditStatus
    spec_declared: bool
    missing_properties: list[str] = Field(default_factory=list)


class TelemetryAuditReport(BaseModel):
    """Static-index telemetry audit: spec declarations vs indexed contracts."""

    model_config = ConfigDict(frozen=True)

    total_spec_events: int
    total_code_events: int
    aligned_events: int
    mismatched_events: int
    missing_events: int
    undocumented_events: int
    rows: list[TelemetryAuditRow]
    markdown: str


def _parse_spec_telemetry(prd_markdown: str) -> dict[str, list[str]]:
    """Extract ``telemetry:event(prop, ...)`` declarations from the PRD."""
    declared: dict[str, list[str]] = {}
    for match in SPEC_TELEMETRY_RE.finditer(prd_markdown):
        event_name = match.group(1).strip()
        raw_props = match.group(2)
        props = (
            [p.strip() for p in raw_props.split(",") if p.strip()]
            if raw_props is not None
            else []
        )
        declared.setdefault(event_name, props)
    return declared


def _format_markdown(report_fields: dict[str, int], rows: list[TelemetryAuditRow]) -> str:
    lines = [
        "## Telemetry Alignment Audit",
        "",
        f"- Spec events: {report_fields['spec']}",
        f"- Code events: {report_fields['code']}",
        f"- Aligned: {report_fields['aligned']}",
        f"- Mismatched: {report_fields['mismatch']}",
        f"- Missing in code: {report_fields['missing']}",
        f"- Undocumented in spec: {report_fields['undocumented']}",
    ]
    if not rows:
        lines.append("- No telemetry contracts indexed.")
        return "\n".join(lines)
    lines.append("")
    lines.append("| Event | Status | Citation | Missing Props |")
    lines.append("| --- | --- | --- | --- |")
    for row in rows:
        missing = ", ".join(row.missing_properties) or "-"
        lines.append(
            f"| `{row.event_name}` | `{row.status}` | `{row.citation}` | {missing} |"
        )
    return "\n".join(lines)


def audit_telemetry_alignment(
    prd_markdown: str,
    repo_map: RepoMap,
) -> TelemetryAuditReport:
    """Compare PRD ``telemetry:`` declarations against indexed contracts."""
    spec_events = _parse_spec_telemetry(prd_markdown)

    rows: list[TelemetryAuditRow] = []
    aligned = mismatched = missing = undocumented = 0

    for contract in repo_map.telemetry:
        expected = spec_events.get(contract.event_name)
        if expected is None:
            undocumented += 1
            rows.append(
                TelemetryAuditRow(
                    event_name=contract.event_name,
                    properties=list(contract.properties),
                    citation=contract.citation,
                    source_kind=contract.source_kind,
                    status="undocumented",
                    spec_declared=False,
                )
            )
            continue
        expected_set = set(expected)
        actual_set = set(contract.properties)
        missing_props = sorted(expected_set - actual_set)
        if missing_props:
            mismatched += 1
            rows.append(
                TelemetryAuditRow(
                    event_name=contract.event_name,
                    properties=list(contract.properties),
                    citation=contract.citation,
                    source_kind=contract.source_kind,
                    status="mismatch",
                    spec_declared=True,
                    missing_properties=missing_props,
                )
            )
        else:
            aligned += 1
            rows.append(
                TelemetryAuditRow(
                    event_name=contract.event_name,
                    properties=list(contract.properties),
                    citation=contract.citation,
                    source_kind=contract.source_kind,
                    status="aligned",
                    spec_declared=True,
                )
            )

    emitted_names = {c.event_name for c in repo_map.telemetry}
    for event_name in sorted(set(spec_events) - emitted_names):
        missing += 1
        rows.append(
            TelemetryAuditRow(
                event_name=event_name,
                properties=list(spec_events[event_name]),
                citation="— never emitted",
                status="missing",
                spec_declared=True,
            )
        )

    rows.sort(
        key=lambda row: (
            {"missing": 0, "mismatch": 1, "undocumented": 2, "aligned": 3}[row.status],
            row.event_name,
        )
    )

    counts = {
        "spec": len(spec_events),
        "code": len(repo_map.telemetry),
        "aligned": aligned,
        "mismatch": mismatched,
        "missing": missing,
        "undocumented": undocumented,
    }
    return TelemetryAuditReport(
        total_spec_events=len(spec_events),
        total_code_events=len(repo_map.telemetry),
        aligned_events=aligned,
        mismatched_events=mismatched,
        missing_events=missing,
        undocumented_events=undocumented,
        rows=rows,
        markdown=_format_markdown(counts, rows),
    )
