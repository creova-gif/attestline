"""Artifact prioritization — RICE scoring over declared attrs.

RICE = reach x impact x confidence / effort, a standard product
prioritization formula. Every factor comes from the artifact's declared
``attrs`` — missing factors make the score *uncomputable* rather than
silently defaulted, because an invented confidence is indistinguishable
from a considered one. The ``verified_links`` count reports how much of
the artifact's evidence chain is stamped — a signal reviewers can weigh
alongside the score, never folded into it.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

# Impact uses the conventional RICE discrete scale.
_IMPACT_SCALE = {
    "minimal": 0.25,
    "low": 0.5,
    "medium": 1.0,
    "high": 2.0,
    "massive": 3.0,
}


class PriorityScore(BaseModel):
    """One artifact's computed priority.

    ``score`` is None when factors are missing — ``missing`` names them
    so the caller sees exactly what to fill in rather than reading a
    fabricated number.
    """

    artifact_id: str
    score: float | None = None
    factors: dict[str, float] = Field(default_factory=dict)
    missing: list[str] = Field(default_factory=list)
    link_count: int = 0
    verified_links: int = 0


def _num(attrs: dict[str, Any], key: str) -> float | None:
    raw = attrs.get(key)
    if raw is None:
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def _impact(attrs: dict[str, Any]) -> float | None:
    raw = attrs.get("impact")
    if isinstance(raw, str):
        scaled = _IMPACT_SCALE.get(raw.strip().lower())
        if scaled is not None:
            return scaled
    return _num(attrs, "impact")


def score_artifact(
    artifact_id: str,
    attrs: dict[str, Any],
    *,
    link_count: int = 0,
    verified_links: int = 0,
) -> PriorityScore:
    """Compute the RICE score for one artifact.

    Expected attrs (all numeric except ``impact``, which also accepts the
    named scale minimal/low/medium/high/massive):

    - ``reach`` — affected users/accounts per period
    - ``impact`` — 0.25/0.5/1/2/3 or the named scale
    - ``confidence`` — percent (0-100; values ≤1 treated as fractions)
    - ``effort`` — person-weeks (must be > 0)
    """
    factors: dict[str, float] = {}
    missing: list[str] = []

    reach = _num(attrs, "reach")
    impact = _impact(attrs)
    confidence = _num(attrs, "confidence")
    effort = _num(attrs, "effort")

    for name, value in (
        ("reach", reach),
        ("impact", impact),
        ("confidence", confidence),
        ("effort", effort),
    ):
        if value is None:
            missing.append(name)
        else:
            factors[name] = value

    score: float | None = None
    if not missing:
        conf = confidence if confidence and confidence > 1 else (confidence or 0) * 100
        conf = min(conf, 100.0)
        if effort and effort > 0:
            score = round((reach or 0) * (impact or 0) * (conf / 100) / effort, 2)
        else:
            missing.append("effort>0")
    return PriorityScore(
        artifact_id=artifact_id,
        score=score,
        factors=factors,
        missing=missing,
        link_count=link_count,
        verified_links=verified_links,
    )
