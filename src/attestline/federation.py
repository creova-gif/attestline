from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from attestline.indexer import index_repository
from attestline.models import (
    ADRContract,
    DriftReport,
    ModelContract,
    RepoMap,
    RouteContract,
    TelemetryContract,
)


def _prefix_path(alias: str, path: str) -> str:
    clean_alias = alias.strip("/")
    if not clean_alias:
        return path
    return f"{clean_alias}/{path}"


def merge_repo_maps(
    named_repos: Sequence[tuple[str, RepoMap]],
    *,
    root_label: str = "federated",
) -> RepoMap:
    """Merge multiple named RepoMaps into a single federated RepoMap with alias-prefixed paths."""
    models: list[ModelContract] = []
    routes: list[RouteContract] = []
    telemetry: list[TelemetryContract] = []
    adrs: list[ADRContract] = []
    indexed_files: list[str] = []

    for alias, repo_map in named_repos:
        models.extend(
            m.model_copy(update={"file_path": _prefix_path(alias, m.file_path)})
            for m in repo_map.models
        )
        routes.extend(
            r.model_copy(update={"file_path": _prefix_path(alias, r.file_path)})
            for r in repo_map.routes
        )
        telemetry.extend(
            t.model_copy(update={"file_path": _prefix_path(alias, t.file_path)})
            for t in repo_map.telemetry
        )
        adrs.extend(
            a.model_copy(update={"file_path": _prefix_path(alias, a.file_path)})
            for a in repo_map.adrs
        )
        indexed_files.extend(_prefix_path(alias, path) for path in repo_map.indexed_files)

    return RepoMap(
        repo_root=root_label,
        models=models,
        routes=routes,
        telemetry=telemetry,
        adrs=adrs,
        indexed_files=sorted(set(indexed_files)),
    )


def index_federated_repos(named_roots: Sequence[tuple[str, Path]]) -> RepoMap:
    """Index multiple repositories and merge their RepoMaps under their respective aliases."""
    named_repos = [(alias, index_repository(root)) for alias, root in named_roots]
    return merge_repo_maps(named_repos)


def annotate_federated_citations(
    report: DriftReport,
    federated_map: RepoMap,
    aliases: Sequence[str],
) -> DriftReport:
    """Annotate fabricated-citation findings that resolve under a repo alias.

    Federated maps prefix every indexed path with its repo alias, so a PRD
    written for a single repo cites ``app/models.py:4`` where the merged map
    only holds ``web/app/models.py``. Those citations are honestly fabricated
    in the federated view — this appends the resolving alias to each finding's
    remediation so the fix is a one-word prefix rather than archaeology.
    """
    alias_list = [a.strip("/") for a in aliases if a.strip("/")]
    known = set(federated_map.indexed_files)
    findings = list(report.findings)
    for i, finding in enumerate(findings):
        if finding.category != "fabricated_citation":
            continue
        cited, sep, _line = finding.spec_reference.rpartition(":")
        if not sep or not cited:
            continue
        hits = [a for a in alias_list if f"{a}/{cited}" in known]
        if not hits:
            continue
        if len(hits) == 1:
            hint = (
                f" This citation resolves under repo alias '{hits[0]}' — "
                f"cite it as '{hits[0]}/{finding.spec_reference}'."
            )
        else:
            joined = "', '".join(hits)
            hint = (
                f" This citation resolves under aliases '{joined}' — "
                f"add an alias prefix, e.g. '{hits[0]}/{finding.spec_reference}'."
            )
        findings[i] = finding.model_copy(update={"remediation": f"{finding.remediation}{hint}"})
    return report.model_copy(update={"findings": findings})
