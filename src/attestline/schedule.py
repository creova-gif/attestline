"""Dependency analysis and critical-path scheduling (moat phase 5).

Deterministic scheduling over spec requirements: work items are the spec
bullets (``spec_bullets``), dependencies are extracted only from explicit
phrases in the bullet text ("depends on REQ-003", "after auth", "requires
the export pipeline"), and the critical path is the longest path through
the resulting DAG with unit durations.

Honesty constraints baked in:

- No fabricated estimates — every item has duration 1; the plan reports
  *sequence and slack*, not calendar time.
- Dependencies come only from explicit language or strong text matches;
  the response reports how many items have no detected dependencies.
- Cycles are reported, never silently broken.
"""

from __future__ import annotations

import re
from collections import defaultdict, deque

from pydantic import BaseModel, Field

from .verification import SpecBullet, spec_bullets

_DEP_PATTERNS = (
    re.compile(
        r"\b(?:depends?\s+on|dependent\s+on|requires?|blocked\s+by|"
        r"after|following|needs?)\s+(.+)",
        re.IGNORECASE,
    ),
)
_REQ_REF = re.compile(r"\bREQ-\d{3}\b", re.IGNORECASE)
_STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "for",
    "on",
    "with",
    "is",
    "are",
    "be",
    "by",
    "that",
    "this",
    "it",
    "its",
    "as",
    "at",
    "from",
    "into",
    "per",
    "via",
    "etc",
    "e.g",
    "i.e",
}


class ScheduleItem(BaseModel):
    """One requirement's position in the schedule."""

    req_id: str
    section: str
    text: str
    duration: int = 1
    depends_on: list[str] = Field(default_factory=list)
    earliest_start: int = 0
    earliest_finish: int = 0
    latest_start: int = 0
    latest_finish: int = 0
    slack: int = 0
    critical: bool = False


class ScheduleEdge(BaseModel):
    src: str
    dst: str
    via: str  # the matched phrase or REQ id


class SchedulePlan(BaseModel):
    """Critical-path plan for a spec's requirement set."""

    item_count: int
    edge_count: int
    items_with_deps: int
    items_without_deps: int
    project_duration: int
    max_parallel_width: int
    critical_path: list[str]
    items: list[ScheduleItem]
    edges: list[ScheduleEdge]
    cycles: list[list[str]]
    engine: str = "deterministic-schedule-v1"


def _tokens(text: str) -> set[str]:
    return {
        t for t in re.findall(r"[a-z0-9_]+", text.lower()) if len(t) > 2 and t not in _STOPWORDS
    }


def _resolve_dep(
    phrase: str,
    bullets: list[SpecBullet],
    by_id: dict[str, SpecBullet],
    source_id: str,
) -> tuple[str | None, str]:
    """Resolve a dependency phrase to a REQ id, or None."""
    ref = _REQ_REF.search(phrase)
    if ref:
        rid = ref.group(0).upper()
        if rid in by_id:
            return rid, ref.group(0)
        return None, ref.group(0)
    # Section reference: "after Auth" where a section is named Auth.
    phrase_tokens = _tokens(phrase)
    if not phrase_tokens:
        return None, phrase.strip()[:60]
    best: tuple[float, SpecBullet] | None = None
    for b in bullets:
        if b.req_id == source_id:
            continue
        section_tokens = _tokens(b.section)
        overlap = len(phrase_tokens & section_tokens)
        if overlap and (best is None or overlap > best[0]):
            best = (float(overlap), b)
    if best is not None:
        return best[1].req_id, f"section:{best[1].section}"
    # Text fallback — containment: how much of the phrase's content appears
    # in a bullet. Require ≥50% containment and ≥1 overlapping token; single-
    # token phrases must be distinctive (len > 3 already enforced by _tokens).
    best_text: tuple[float, SpecBullet] | None = None
    for b in bullets:
        if b.req_id == source_id:
            continue
        bt = _tokens(b.text)
        if not bt:
            continue
        overlap = len(phrase_tokens & bt)
        if not overlap:
            continue
        containment = overlap / len(phrase_tokens)
        # Penalize bullets that merely share generic words: require the
        # overlap to be a majority of the *smaller* token set too when the
        # phrase is long.
        recall = overlap / min(len(phrase_tokens), len(bt))
        score = min(containment, recall)
        if containment >= 0.5 and score >= 0.4 and (best_text is None or score > best_text[0]):
            best_text = (score, b)
    if best_text is not None:
        return best_text[1].req_id, "text-match"
    return None, phrase.strip()[:60]


def extract_dependencies(
    bullets: list[SpecBullet],
) -> tuple[list[ScheduleEdge], dict[str, list[str]]]:
    """Pull explicit dependency edges from bullet text."""
    by_id = {b.req_id: b for b in bullets}
    deps: dict[str, list[str]] = {b.req_id: [] for b in bullets}
    edges: list[ScheduleEdge] = []
    for b in bullets:
        for pat in _DEP_PATTERNS:
            m = pat.search(b.text)
            if not m:
                continue
            phrase = m.group(1)
            # Trim trailing punctuation/clauses.
            phrase = re.split(r"[,;.]", phrase)[0]
            target, via = _resolve_dep(phrase, bullets, by_id, b.req_id)
            if target and target != b.req_id and target not in deps[b.req_id]:
                deps[b.req_id].append(target)
                edges.append(ScheduleEdge(src=target, dst=b.req_id, via=via))
    return edges, deps


def _topological_order(
    req_ids: list[str], deps: dict[str, list[str]]
) -> tuple[list[str], list[list[str]]]:
    """Kahn's algorithm; returns (order, cycles-as-remaining-groups)."""
    indeg = {r: 0 for r in req_ids}
    children: dict[str, list[str]] = defaultdict(list)
    for r in req_ids:
        for d in deps.get(r, []):
            if d in indeg:
                indeg[r] += 1
                children[d].append(r)
    queue = deque(sorted(r for r in req_ids if indeg[r] == 0))
    order: list[str] = []
    while queue:
        node = queue.popleft()
        order.append(node)
        for c in sorted(children[node]):
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    remaining = [r for r in req_ids if r not in set(order)]
    cycles = [sorted(remaining)] if remaining else []
    return order, cycles


def compute_schedule(prd_markdown: str) -> SchedulePlan:
    """Build the critical-path schedule for a spec."""
    bullets = spec_bullets(prd_markdown)
    edges, deps = extract_dependencies(bullets)
    req_ids = [b.req_id for b in bullets]
    order, cycles = _topological_order(req_ids, deps)

    # Forward pass — earliest times (dependency must finish first).
    es: dict[str, int] = {}
    ef: dict[str, int] = {}
    for rid in order:
        start = max((ef.get(d, 0) for d in deps.get(rid, [])), default=0)
        es[rid] = start
        ef[rid] = start + 1
    project_duration = max(ef.values(), default=0)

    # Backward pass — latest times without extending the project.
    ls: dict[str, int] = {}
    lf: dict[str, int] = {}
    children: dict[str, list[str]] = defaultdict(list)
    for r in req_ids:
        for d in deps.get(r, []):
            children[d].append(r)
    for rid in reversed(order):
        finish = min(
            (ls.get(c, project_duration) for c in children.get(rid, [])),
            default=project_duration,
        )
        lf[rid] = finish
        ls[rid] = finish - 1

    by_id = {b.req_id: b for b in bullets}
    items: list[ScheduleItem] = []
    critical_path: list[str] = []
    for rid in order:
        slack = ls[rid] - es[rid]
        critical = slack == 0
        if critical:
            critical_path.append(rid)
        b = by_id[rid]
        items.append(
            ScheduleItem(
                req_id=rid,
                section=b.section,
                text=b.text,
                depends_on=sorted(deps.get(rid, [])),
                earliest_start=es[rid],
                earliest_finish=ef[rid],
                latest_start=ls[rid],
                latest_finish=lf[rid],
                slack=slack,
                critical=critical,
            )
        )
    # Items stuck in cycles never entered `order` — emit them unscheduled.
    scheduled = {i.req_id for i in items}
    for rid in req_ids:
        if rid in scheduled:
            continue
        b = by_id[rid]
        items.append(
            ScheduleItem(
                req_id=rid,
                section=b.section,
                text=b.text,
                depends_on=sorted(deps.get(rid, [])),
            )
        )

    # Max parallel width: true max overlap of [es, ef) intervals.
    events = sorted(
        [(i.earliest_start, 1) for i in items if i.earliest_finish > i.earliest_start]
        + [(i.earliest_finish, -1) for i in items if i.earliest_finish > i.earliest_start],
        key=lambda p: (p[0], p[1]),
    )
    width = 0
    cur = 0
    for _, delta in events:
        cur += delta
        width = max(width, cur)

    return SchedulePlan(
        item_count=len(bullets),
        edge_count=len(edges),
        items_with_deps=sum(1 for r in req_ids if deps.get(r)),
        items_without_deps=sum(1 for r in req_ids if not deps.get(r)),
        project_duration=project_duration,
        max_parallel_width=width,
        critical_path=critical_path,
        items=items,
        edges=edges,
        cycles=cycles,
    )
