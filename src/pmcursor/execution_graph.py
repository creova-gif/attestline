"""Project execution graph (execution-intelligence moat, phase 2).

Joins the entities PMCursor can already observe — spec requirements,
indexed contracts, product artifacts, and drift findings — into one
graph of typed nodes and evidence-backed edges. Deterministic only:
every edge cites the rule that created it. People, tickets, calendar,
and outcomes arrive with the integration phases; this graph is honest
about what it does not yet contain.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pmcursor.artifacts import Artifact
from pmcursor.models import DriftReport, RepoMap
from pmcursor.verification import _extract_citations, spec_bullets

GraphNodeKind = Literal["requirement", "contract", "artifact", "finding"]
GraphEdgeKind = Literal["cites", "implements", "contradicts", "links", "evidences"]

_PATH_LINE_RE = re.compile(r"^([\w./-]+\.[a-zA-Z]+)(?::\d+)?$")


class GraphNode(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    kind: GraphNodeKind
    label: str
    detail: str = ""
    degree: int = 0


class GraphEdge(BaseModel):
    model_config = ConfigDict(frozen=True)

    src: str
    dst: str
    kind: GraphEdgeKind
    label: str = ""


class ExecutionGraph(BaseModel):
    model_config = ConfigDict(frozen=True)

    repo_root: str
    prd_path: str = "PRD.md"
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    node_counts: dict[str, int] = {}
    edge_counts: dict[str, int] = {}
    orphans: int = 0
    engine: str = "deterministic-v1"


def _contract_nodes(repo_map: RepoMap) -> list[GraphNode]:
    nodes: list[GraphNode] = []
    for m in repo_map.models:
        nodes.append(
            GraphNode(
                id=f"contract:model:{m.name}",
                kind="contract",
                label=m.name,
                detail=f"model · {m.citation} · {len(m.fields)} fields",
            )
        )
    for r in repo_map.routes:
        nodes.append(
            GraphNode(
                id=f"contract:route:{r.method} {r.path}",
                kind="contract",
                label=f"{r.method} {r.path}",
                detail=f"route · {r.citation} · {r.function_name}",
            )
        )
    for t in repo_map.telemetry:
        nodes.append(
            GraphNode(
                id=f"contract:telemetry:{t.event_name}",
                kind="contract",
                label=t.event_name,
                detail=f"telemetry · {t.citation} · {t.source_kind}",
            )
        )
    for a in repo_map.adrs:
        nodes.append(
            GraphNode(
                id=f"contract:adr:{a.adr_id}",
                kind="contract",
                label=a.adr_id,
                detail=f"adr · {a.citation} · {a.status}",
            )
        )
    return nodes


def _contracts_in_file(repo_map: RepoMap, file_path: str) -> list[str]:
    """Contract node ids whose contract lives in the given file."""
    ids: list[str] = []
    for m in repo_map.models:
        if m.file_path == file_path:
            ids.append(f"contract:model:{m.name}")
    for r in repo_map.routes:
        if r.file_path == file_path:
            ids.append(f"contract:route:{r.method} {r.path}")
    for t in repo_map.telemetry:
        if t.file_path == file_path:
            ids.append(f"contract:telemetry:{t.event_name}")
    for a in repo_map.adrs:
        if a.file_path == file_path:
            ids.append(f"contract:adr:{a.adr_id}")
    return ids


def _file_hit(cited: str, indexed_files: list[str]) -> str | None:
    """Return the indexed file a `path[:line]` citation resolves to."""
    file_part = cited.split(":", 1)[0]
    base = file_part.rsplit("/", 1)[-1]
    for f in indexed_files:
        if f == file_part or f.endswith((f"/{file_part}", f"/{base}")):
            return f
    return None


def _spec_edges(
    prd_markdown: str,
    repo_map: RepoMap,
    spec_refs: dict[str, str],
) -> tuple[list[GraphNode], list[GraphEdge], dict[str, str]]:
    """Requirement nodes + cites/contradicts edges. Returns node-id → label."""
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    labels: dict[str, str] = {}
    contract_nodes = _contract_nodes(repo_map)

    for bullet in spec_bullets(prd_markdown):
        node_id = f"requirement:{bullet.req_id}"
        labels[node_id] = f"{bullet.req_id} · {bullet.section}"
        nodes.append(
            GraphNode(
                id=node_id,
                kind="requirement",
                label=bullet.req_id,
                detail=f"{bullet.section} — {bullet.text[:160]}",
            )
        )
        hay = bullet.text.lower()
        # cites: file citations resolve to contracts in that file.
        for cite in _extract_citations(bullet.text):
            route = re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(\S+)$", cite)
            if route:
                method = route.group(1).upper()
                path = route.group(2).rstrip("/") or "/"
                for r in repo_map.routes:
                    if (
                        r.method.upper() == method
                        and (r.path.rstrip("/") or "/") == path
                    ):
                        edges.append(
                            GraphEdge(
                                src=node_id,
                                dst=f"contract:route:{r.method} {r.path}",
                                kind="cites",
                                label=cite,
                            )
                        )
                continue
            resolved = _file_hit(cite, repo_map.indexed_files)
            if resolved is None:
                continue
            for cid in _contracts_in_file(repo_map, resolved):
                edges.append(
                    GraphEdge(src=node_id, dst=cid, kind="cites", label=cite)
                )
        # implements: contract names mentioned in the requirement text.
        for n in contract_nodes:
            if len(n.label) >= 3 and n.label.lower() in hay:
                edges.append(
                    GraphEdge(src=node_id, dst=n.id, kind="implements", label="")
                )
        # contradicts: drift findings whose spec_reference hits this bullet.
        for fid, ref in spec_refs.items():
            ref_l = ref.lower()
            head = re.split(r"[.:\s]+", ref_l)[0]
            if head and len(head) >= 3 and head in hay:
                edges.append(
                    GraphEdge(
                        src=node_id, dst=fid, kind="contradicts", label=ref
                    )
                )
    return nodes, edges, labels


def _artifact_edges(
    artifacts: list[Artifact], repo_map: RepoMap
) -> tuple[list[GraphNode], list[GraphEdge]]:
    """Artifact nodes + links edges (artifact→artifact, →contract)."""
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    artifact_ids = {a.artifact_id for a in artifacts}
    telemetry_names = {t.event_name for t in repo_map.telemetry}

    for art in artifacts:
        node_id = f"artifact:{art.artifact_id}"
        nodes.append(
            GraphNode(
                id=node_id,
                kind="artifact",
                label=art.title or art.artifact_id,
                detail=f"{art.kind} · {art.artifact_id}",
            )
        )
        for link in art.links:
            if link.kind == "artifact" and link.ref in artifact_ids:
                edges.append(
                    GraphEdge(
                        src=node_id,
                        dst=f"artifact:{link.ref}",
                        kind="links",
                        label="artifact",
                    )
                )
            elif link.kind == "telemetry" and link.ref in telemetry_names:
                edges.append(
                    GraphEdge(
                        src=node_id,
                        dst=f"contract:telemetry:{link.ref}",
                        kind="links",
                        label="telemetry",
                    )
                )
            elif link.kind == "contract":
                resolved = _file_hit(link.ref, repo_map.indexed_files)
                if resolved is not None:
                    for cid in _contracts_in_file(repo_map, resolved):
                        edges.append(
                            GraphEdge(
                                src=node_id,
                                dst=cid,
                                kind="links",
                                label="contract",
                            )
                        )
    return nodes, edges


def _finding_nodes_edges(
    report: DriftReport | None, repo_map: RepoMap
) -> tuple[list[GraphNode], list[GraphEdge], dict[str, str]]:
    """Drift-finding nodes + evidences edges to the contracts they cite."""
    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []
    spec_refs: dict[str, str] = {}
    if report is None:
        return nodes, edges, spec_refs
    for i, f in enumerate(report.findings):
        fid = f"finding:F{i + 1:03d}"
        spec_refs[fid] = f.spec_reference
        nodes.append(
            GraphNode(
                id=fid,
                kind="finding",
                label=f"{f.category} · {f.severity}",
                detail=f"{f.spec_reference} — {f.message[:140]}",
            )
        )
        if f.code_citation:
            resolved = _file_hit(f.code_citation, repo_map.indexed_files)
            if resolved is not None:
                for cid in _contracts_in_file(repo_map, resolved):
                    edges.append(
                        GraphEdge(
                            src=fid, dst=cid, kind="evidences", label=f.code_citation
                        )
                    )
    return nodes, edges, spec_refs


def build_execution_graph(
    prd_markdown: str,
    repo_map: RepoMap,
    *,
    artifacts: list[Artifact] | None = None,
    drift_report: DriftReport | None = None,
    repo_root: str = ".",
    prd_path: str = "PRD.md",
) -> ExecutionGraph:
    """Assemble the execution graph from real, indexed evidence."""
    contract_nodes = _contract_nodes(repo_map)
    finding_nodes, finding_edges, spec_refs = _finding_nodes_edges(
        drift_report, repo_map
    )
    req_nodes, req_edges, _labels = _spec_edges(
        prd_markdown, repo_map, spec_refs
    )
    art_nodes, art_edges = _artifact_edges(artifacts or [], repo_map)

    nodes = [*req_nodes, *contract_nodes, *art_nodes, *finding_nodes]
    edges = [*req_edges, *art_edges, *finding_edges]

    # De-duplicate identical edges.
    seen: set[tuple[str, str, str]] = set()
    unique_edges: list[GraphEdge] = []
    for e in edges:
        key = (e.src, e.dst, e.kind)
        if key not in seen:
            seen.add(key)
            unique_edges.append(e)
    edges = unique_edges

    degree: dict[str, int] = {}
    for e in edges:
        degree[e.src] = degree.get(e.src, 0) + 1
        degree[e.dst] = degree.get(e.dst, 0) + 1
    nodes = [n.model_copy(update={"degree": degree.get(n.id, 0)}) for n in nodes]

    node_counts: dict[str, int] = {}
    for n in nodes:
        node_counts[n.kind] = node_counts.get(n.kind, 0) + 1
    edge_counts: dict[str, int] = {}
    for e in edges:
        edge_counts[e.kind] = edge_counts.get(e.kind, 0) + 1
    orphans = sum(1 for n in nodes if n.degree == 0)

    return ExecutionGraph(
        repo_root=repo_root,
        prd_path=prd_path,
        nodes=nodes,
        edges=edges,
        node_counts=node_counts,
        edge_counts=edge_counts,
        orphans=orphans,
    )
