"""Unified data-portability export — the brand-trust moat's "exportable,
portable customer data" capability.

``attestline export`` bundles every customer data store into a single
directory the customer owns:

- ``orgs.json`` — full-fidelity org registry (key *hashes* are portable;
  plaintext secrets never exist server-side to begin with)
- ``artifacts.json`` — per-org product artifacts (feedback, requirements,
  decisions) read through the backend-agnostic store protocol, so file,
  sqlite, and postgres backends all export identically
- ``audit/`` — the audit log's live + rotated generations copied verbatim
  (hash-chained bytes stay verifiable after export)
- ``finding-verdicts.jsonl`` — the verdict label store copied verbatim
- ``manifest.json`` — schema version, scope, per-component record counts
  and sha256, plus the list of components that were skipped as
  unconfigured, so an import can verify nothing was silently dropped
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field

if TYPE_CHECKING:
    from attestline.artifacts import ArtifactStore
    from attestline.tenancy import OrgStore

EXPORT_SCHEMA = "attestline.data-export/1"


class ExportComponent(BaseModel):
    """One exported component: where it landed and how to verify it."""

    model_config = ConfigDict(frozen=True)

    file: str
    records: int = Field(ge=0)
    sha256: str
    bytes: int = Field(ge=0)


class ExportManifest(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_: str = Field(default=EXPORT_SCHEMA, alias="schema")
    exported_at: str
    org_id: str | None = None
    components: dict[str, ExportComponent]
    skipped: list[str] = Field(default_factory=list)


def _utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_component(
    out_dir: Path,
    rel_name: str,
    payload: bytes,
    records: int,
    component: str,
    components: dict[str, ExportComponent],
) -> None:
    target = out_dir / rel_name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    components[component] = ExportComponent(
        file=rel_name,
        records=records,
        sha256=hashlib.sha256(payload).hexdigest(),
        bytes=len(payload),
    )


def _count_lines(path: Path) -> int:
    return sum(1 for line in path.read_bytes().splitlines() if line.strip())


def export_bundle(
    *,
    org_store: OrgStore | None = None,
    artifact_store: ArtifactStore | None = None,
    audit_paths: list[Path] | None = None,
    verdict_path: Path | None = None,
    out_dir: Path,
    org_id: str | None = None,
) -> ExportManifest:
    """Write the export bundle and return its manifest.

    Every component is best-effort: an unconfigured or missing store is
    recorded in ``skipped`` rather than failing the whole export.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    components: dict[str, ExportComponent] = {}
    skipped: list[str] = []

    orgs = []
    if org_store is not None:
        orgs = org_store.list_orgs()
        if org_id is not None:
            orgs = [o for o in orgs if o.org_id == org_id]
    if orgs:
        payload = json.dumps(
            {"orgs": [o.model_dump(mode="json") for o in orgs]},
            indent=2,
        ).encode()
        _write_component(out_dir, "orgs.json", payload, len(orgs), "orgs", components)
    elif org_store is not None:
        skipped.append("orgs (registry empty or org not found)")
    else:
        skipped.append("orgs (no org store configured)")

    if artifact_store is not None and orgs:
        grouped: dict[str, list[dict[str, object]]] = {}
        total = 0
        for org in orgs:
            artifacts = artifact_store.list_artifacts(org.org_id)
            if artifacts:
                grouped[org.org_id] = [a.model_dump(mode="json") for a in artifacts]
                total += len(artifacts)
        if grouped:
            _write_component(
                out_dir,
                "artifacts.json",
                json.dumps(grouped, indent=2).encode(),
                total,
                "artifacts",
                components,
            )
        else:
            skipped.append("artifacts (none recorded)")
    elif artifact_store is None:
        skipped.append("artifacts (no artifact store configured)")

    audit_written = 0
    for source in audit_paths or []:
        if not source.is_file():
            continue
        _write_component(
            out_dir,
            f"audit/{source.name}",
            source.read_bytes(),
            _count_lines(source),
            "audit" if audit_written == 0 else f"audit_rotated_{audit_written}",
            components,
        )
        audit_written += 1
    if audit_written == 0:
        skipped.append("audit (no audit log configured or store missing)")

    if verdict_path is not None and verdict_path.is_file():
        _write_component(
            out_dir,
            "finding-verdicts.jsonl",
            verdict_path.read_bytes(),
            _count_lines(verdict_path),
            "verdicts",
            components,
        )
    else:
        skipped.append("verdicts (no verdict store found)")

    manifest = ExportManifest(
        exported_at=_utcnow(),
        org_id=org_id,
        components=components,
        skipped=skipped,
    )
    (out_dir / "manifest.json").write_text(
        manifest.model_dump_json(indent=2, by_alias=True), encoding="utf-8"
    )
    return manifest
