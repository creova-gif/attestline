"""AI PRD binding — draft a PRD grounded in the artifact graph.

``draft_prd`` renders the org's product artifacts into PRD markdown.
Every section cites the artifact's real evidence links — verified edges
are marked, inferred ones labeled — so the draft can never assert
implementation that isn't in the graph. When an ``LLMClient`` is
supplied it writes only the executive summary, strictly from the
computed facts block; the deterministic template remains the fallback
and the report stamps which method produced it.
"""

from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel, Field

from .artifacts import Artifact, ArtifactStore
from .llm import LLMClient

logger = logging.getLogger(__name__)

PRDMethod = Literal["deterministic", "claude"]

_SECTION_ORDER: tuple[tuple[str, str], ...] = (
    ("insight", "Insights"),
    ("opportunity", "Opportunities"),
    ("requirement", "Requirements"),
    ("roadmap_item", "Roadmap"),
    ("experiment", "Experiments"),
    ("release", "Releases"),
    ("decision", "Decisions"),
)

_KIND_LABEL = {
    "source": "Sources",
    "insight": "Insights",
    "opportunity": "Opportunities",
    "requirement": "Requirements",
    "roadmap_item": "Roadmap",
    "experiment": "Experiments",
    "release": "Releases",
    "decision": "Decisions",
}

_SYSTEM_PROMPT = (
    "You are a senior product manager. Write a 2-3 sentence executive "
    "summary for a PRD draft. Use ONLY the facts provided — artifact "
    "counts, titles, and evidence numbers. Never invent requirements, "
    "metrics, timelines, or file references."
)


class PRDDraft(BaseModel):
    """A PRD markdown draft plus provenance about how it was made."""

    method: PRDMethod
    product: str
    markdown: str
    artifact_count: int = 0
    verified_link_count: int = 0
    sections: dict[str, int] = Field(default_factory=dict)


def _evidence_line(art: Artifact) -> str:
    if not art.links:
        return "  - *no evidence links*"
    parts = []
    for link in art.links:
        mark = "verified" if link.verified_at else "inferred"
        parts.append(f"`{link.kind}:{link.ref}` ({mark})")
    return "  - evidence: " + ", ".join(parts)


def _item_block(art: Artifact) -> list[str]:
    lines = [f"### {art.title}", ""]
    if art.body:
        lines += [art.body, ""]
    if art.attrs:
        attrs = ", ".join(f"`{k}={v}`" for k, v in sorted(art.attrs.items()))
        lines += [f"*{attrs}*", ""]
    lines.append(_evidence_line(art))
    lines.append("")
    return lines


def _facts_block(artifacts: list[Artifact]) -> str:
    counts: dict[str, int] = {}
    verified = 0
    titles: list[str] = []
    for art in artifacts:
        counts[art.kind] = counts.get(art.kind, 0) + 1
        verified += sum(1 for l in art.links if l.verified_at)
        if art.kind == "requirement":
            titles.append(art.title)
    lines = [
        f"Product artifacts: {len(artifacts)}",
        f"By kind: {counts}",
        f"Verified evidence links: {verified}",
    ]
    if titles:
        lines.append("Requirement titles: " + "; ".join(titles[:10]))
    return "\n".join(lines)


def _deterministic_markdown(
    product: str, artifacts: list[Artifact]
) -> tuple[str, dict[str, int], int]:
    sections: dict[str, int] = {}
    verified = 0
    lines = [
        f"# PRD Draft — {product or 'default product'}",
        "",
        (
            "*Generated from the Attestline artifact graph. Every item cites "
            "its stored evidence links; `verified` edges were confirmed "
            "against the repo index, `inferred` edges were declared only.*"
        ),
        "",
    ]
    for kind, label in _SECTION_ORDER:
        group = [a for a in artifacts if a.kind == kind]
        if not group:
            continue
        sections[kind] = len(group)
        lines += [f"## {label}", ""]
        for art in group:
            verified += sum(1 for l in art.links if l.verified_at)
            lines += _item_block(art)
    # Sources are evidence, not PRD content — listed last, compactly.
    sources = [a for a in artifacts if a.kind == "source"]
    if sources:
        sections["source"] = len(sources)
        lines += ["## Sources", ""]
        for art in sources:
            verified += sum(1 for l in art.links if l.verified_at)
            lines.append(f"- {art.title} (`{art.artifact_id}`)")
            lines.append(_evidence_line(art).replace("  - ", "    "))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n", sections, verified


def draft_prd(
    store: ArtifactStore,
    org_id: str,
    *,
    product: str = "",
    llm_client: LLMClient | None = None,
) -> PRDDraft:
    """Draft PRD markdown from the org's artifact graph.

    Deterministic by default. When ``llm_client`` is provided its output
    replaces only the executive summary — section content is always the
    deterministic evidence-cited rendering.
    """
    artifacts = store.list_artifacts(org_id, product=product or None)
    markdown, sections, verified = _deterministic_markdown(product, artifacts)
    method: PRDMethod = "deterministic"

    if llm_client is not None and artifacts:
        try:
            summary = llm_client.generate(
                system=_SYSTEM_PROMPT,
                prompt=_facts_block(artifacts),
                max_tokens=300,
            ).strip()
            if summary:
                lines = markdown.split("\n")
                # Insert the AI summary after the header block (line 4).
                lines[3:3] = ["## Executive summary", "", summary, ""]
                markdown = "\n".join(lines)
                method = "claude"
        except Exception as exc:  # noqa: BLE001 — LLM failure must never break the draft
            logger.debug("LLM PRD summary failed: %s", exc)
            method = "deterministic"

    return PRDDraft(
        method=method,
        product=product,
        markdown=markdown,
        artifact_count=len(artifacts),
        verified_link_count=verified,
        sections=sections,
    )
