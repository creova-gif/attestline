"""Reported-vs-demonstrable progress verification.

Execution-intelligence moat, phase 1 (docs/EXECUTION_INTELLIGENCE.md §6):
distinguish work that is *claimed* done (spec bullets, artifact statuses)
from work that is *demonstrably* done (citations that resolve against the
indexed RepoMap). Deterministic only — no model calls, no fabricated
confidence.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict

from pmcursor.artifacts import Artifact
from pmcursor.models import RepoMap

ClaimSource = Literal["spec", "artifact"]
CiteState = Literal["verified", "no-route", "unverified"]
ProgressVerdict = Literal["demonstrated", "claimed_only", "contradicted"]

_PATH_CITE_RE = re.compile(r"[\w./-]+\.[a-zA-Z]+(?::\d+)?")
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_ROUTE_CITE_RE = re.compile(
    r"\b(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(\/[\w./:{}-]*)", re.IGNORECASE
)
_FILE_LINE_RE = re.compile(r"^([\w./-]+\.[a-zA-Z]+)(?::(\d+))?$")
_PROGRESS_MARKER_RE = re.compile(
    r"(?:^|\W)(?:"
    r"done|shipped|deployed|released|merged|completed?|implemented|"
    r"built|fixed|resolved|verified|launched|delivered|signed[ -]off|"
    r"rolled out|went live|is live|are live"
    r")(?:\W|$)",
    re.IGNORECASE,
)
_DONE_STATUSES = {"done", "complete", "completed", "shipped", "released"}


class CitationCheck(BaseModel):
    """One cited piece of evidence and whether the index confirms it."""

    model_config = ConfigDict(frozen=True)

    cite: str
    state: CiteState
    detail: str = ""


class ProgressClaim(BaseModel):
    """A single 'this is done' assertion and its verification outcome."""

    model_config = ConfigDict(frozen=True)

    claim_id: str
    source: ClaimSource
    ref: str
    section: str = ""
    text: str
    marker: str = ""
    citations: list[CitationCheck] = []
    fabricated_citations: int = 0
    verdict: ProgressVerdict
    reason: str = ""


class ProgressReport(BaseModel):
    """Verification summary for one repo: claimed vs demonstrable progress."""

    model_config = ConfigDict(frozen=True)

    repo_root: str
    prd_path: str = "PRD.md"
    claims_total: int = 0
    demonstrated: int = 0
    claimed_only: int = 0
    contradicted: int = 0
    spec_bullets_scanned: int = 0
    artifact_claims_scanned: int = 0
    claims: list[ProgressClaim] = []
    engine: str = "deterministic-v1"


def _extract_citations(text: str) -> list[str]:
    """Pull evidence citations out of free text (mirrors the UI parser)."""
    cites: list[str] = []
    for match in _BACKTICK_RE.finditer(text):
        inner = match.group(1).strip()
        if _PATH_CITE_RE.fullmatch(inner) or _ROUTE_CITE_RE.fullmatch(inner):
            cites.append(inner)
    for match in _ROUTE_CITE_RE.finditer(text):
        cites.append(f"{match.group(1).upper()} {match.group(2)}")
    for match in _PATH_CITE_RE.finditer(text):
        token = match.group(0)
        # Skip tokens already captured inside backticks or route cites.
        start = match.start()
        if text[max(0, start - 1) : start] == "`":
            continue
        cites.append(token)
    # De-duplicate, preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for c in cites:
        key = c.lower()
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def _check_citation(cite: str, repo_map: RepoMap) -> CitationCheck:
    """Resolve one citation against the index (mirrors the UI citeState)."""
    route = re.match(r"^(GET|POST|PUT|PATCH|DELETE|HEAD)\s+(\S+)$", cite.strip())
    if route:
        method = route.group(1).upper()
        path = route.group(2).rstrip("/") or "/"
        hit = any(
            r.method.upper() == method and (r.path.rstrip("/") or "/") == path
            for r in repo_map.routes
        )
        return CitationCheck(
            cite=cite,
            state="verified" if hit else "no-route",
            detail=(
                f"route {method} {path} found in index"
                if hit
                else f"no indexed route matches {method} {path}"
            ),
        )
    file_part = cite.split(":", 1)[0]
    base = file_part.rsplit("/", 1)[-1]
    hit = any(
        f == file_part or f.endswith((f"/{file_part}", f"/{base}"))
        for f in repo_map.indexed_files
    )
    return CitationCheck(
        cite=cite,
        state="verified" if hit else "unverified",
        detail=(
            f"{file_part} is indexed"
            if hit
            else f"{file_part} is not in the repository index"
        ),
    )


def _claim_verdict(citations: list[CitationCheck]) -> tuple[ProgressVerdict, str]:
    if not citations:
        return (
            "claimed_only",
            "no checkable citation — the claim rests on the author's word",
        )
    fabricated = sum(1 for c in citations if c.state != "verified")
    if fabricated:
        return (
            "contradicted",
            (
                f"{fabricated} of {len(citations)} citations do not resolve "
                "against the index"
            ),
        )
    return (
        "demonstrated",
        f"all {len(citations)} citations resolve against the index",
    )


def _marker_in(text: str) -> str:
    match = _PROGRESS_MARKER_RE.search(text)
    return match.group(0).strip() if match else ""


class SpecBullet(BaseModel):
    """One bullet under a spec heading — the requirement unit."""

    model_config = ConfigDict(frozen=True)

    req_id: str
    section: str
    text: str
    ordinal: int


def spec_bullets(prd_markdown: str) -> list[SpecBullet]:
    """Parse requirement bullets under headings (same rule as the UI)."""
    bullets: list[SpecBullet] = []
    section = "General"
    for line in prd_markdown.splitlines():
        heading = re.match(r"^#{2,6}\s+(.+)", line.strip())
        if heading:
            section = heading.group(1).strip()
            continue
        bullet = re.match(r"^[-*]\s+(.+)", line.strip())
        if not bullet:
            continue
        bullets.append(
            SpecBullet(
                req_id=f"REQ-{len(bullets) + 1:03d}",
                section=section,
                text=bullet.group(1).strip(),
                ordinal=len(bullets) + 1,
            )
        )
    return bullets


def _spec_claims(prd_markdown: str) -> tuple[list[ProgressClaim], int]:
    """Requirement bullets that assert completion, with their citations."""
    claims: list[ProgressClaim] = []
    for bullet in spec_bullets(prd_markdown):
        marker = _marker_in(bullet.text)
        if not marker:
            continue
        claims.append(
            ProgressClaim(
                claim_id=bullet.req_id,
                source="spec",
                ref=f"{bullet.section} · bullet {bullet.ordinal}",
                section=bullet.section,
                text=bullet.text,
                marker=marker,
                citations=[],
                verdict="claimed_only",
                reason="pending",
            )
        )
    return claims, len(spec_bullets(prd_markdown))


def _artifact_claims(artifacts: list[Artifact]) -> list[ProgressClaim]:
    """Artifacts whose status/title/body assert completion."""
    claims: list[ProgressClaim] = []
    for art in artifacts:
        if art.kind not in {"requirement", "roadmap_item"}:
            continue
        status = str(art.attrs.get("status", "")).strip().lower()
        marker = ""
        if status in _DONE_STATUSES:
            marker = status
        else:
            marker = _marker_in(f"{art.title} {art.body}")
        if not marker:
            continue
        link_refs = [
            link.ref for link in art.links if link.kind in {"contract", "telemetry"}
        ]
        claims.append(
            ProgressClaim(
                claim_id=art.artifact_id,
                source="artifact",
                ref=art.artifact_id,
                section=art.kind,
                text=f"{art.title} — {art.body}".strip(" —")[:500],
                marker=marker,
                citations=[
                    CitationCheck(cite=r, state="unverified", detail="pending")
                    for r in link_refs
                ],
                verdict="claimed_only",
                reason="pending",
            )
        )
    return claims


def verify_progress(
    prd_markdown: str,
    repo_map: RepoMap,
    *,
    artifacts: list[Artifact] | None = None,
    repo_root: str = ".",
    prd_path: str = "PRD.md",
) -> ProgressReport:
    """Verify every completion claim in the spec/artifacts against the index."""
    spec_claims, bullets_scanned = _spec_claims(prd_markdown)
    art_claims = _artifact_claims(artifacts or [])

    # Resolve citations now that the RepoMap is available.
    resolved: list[ProgressClaim] = []
    for claim in [*spec_claims, *art_claims]:
        if claim.source == "spec":
            raw = _extract_citations(claim.text)
        else:
            raw = [c.cite for c in claim.citations]
        checks = [_check_citation(c, repo_map) for c in raw]
        fabricated = sum(1 for c in checks if c.state != "verified")
        verdict, reason = _claim_verdict(checks)
        resolved.append(
            claim.model_copy(
                update={
                    "citations": checks,
                    "fabricated_citations": fabricated,
                    "verdict": verdict,
                    "reason": reason,
                }
            )
        )

    demonstrated = sum(1 for c in resolved if c.verdict == "demonstrated")
    claimed_only = sum(1 for c in resolved if c.verdict == "claimed_only")
    contradicted = sum(1 for c in resolved if c.verdict == "contradicted")

    return ProgressReport(
        repo_root=repo_root,
        prd_path=prd_path,
        claims_total=len(resolved),
        demonstrated=demonstrated,
        claimed_only=claimed_only,
        contradicted=contradicted,
        spec_bullets_scanned=bullets_scanned,
        artifact_claims_scanned=len(art_claims),
        claims=resolved,
    )
