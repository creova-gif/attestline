"""Semantic drift audit — verify that code *behavior* matches spec *intent*.

Structural audits (``check_spec_drift``) verify that declared contracts exist:
models, fields, routes, telemetry events. This module audits a different axis:
normative claims in the spec ("payments retry up to 3 times", "refunds above
$500 require manager approval", "sessions must expire after 30 days") are
checked against actual code evidence.

The pipeline is deliberately citation-first:

1. ``extract_semantic_claims`` deterministically finds normative clauses.
2. Evidence retrieval scores indexed files by claim-token overlap (IDF-
   weighted) — or, when an ``Embedder`` is configured, blends keyword score
   with claim/file cosine similarity — and pulls bounded line windows. The
   LLM never searches the repo itself.
3. The LLM renders a verdict per claim citing only the provided evidence.
4. Every citation is verified against the repository (path inside root, file
   exists, line within bounds); rejected citations are reported as
   ``unverified_citations`` so hallucinated evidence is surfaced, not hidden.

With ``llm_client=None`` the audit is fully deterministic: claims and candidate
evidence are still reported, with verdict ``unknown``.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Mapping
from pathlib import Path

from pydantic import BaseModel, Field

from pmcursor.embeddings import Embedder, EmbedUnavailableError, cosine
from pmcursor.llm import LLMClient
from pmcursor.models import (
    EvidenceCitation,
    RepoMap,
    SemanticClaimKind,
    SemanticClaimVerdict,
    SemanticDriftReport,
    SemanticVerdict,
    SpecClaim,
)

logger = logging.getLogger(__name__)

MAX_CLAIMS = 40
MAX_EVIDENCE_FILES_SCANNED = 150
MAX_EVIDENCE_FILE_BYTES = 256 * 1024
MAX_EVIDENCE_BLOCKS = 4
EVIDENCE_WINDOW_LINES = 12
MAX_EVIDENCE_PROMPT_CHARS = 4000
EMBED_FILE_WEIGHT = 6.0
EMBED_MIN_COSINE = 0.20
MAX_EMBED_TEXT_CHARS = 6000
EMBED_WINDOW_STRIDE = 6
MAX_EMBED_WINDOWS = 40
MAX_CLAIM_TOKENS = 12
MIN_CLAIM_LEN = 24
MAX_TOKENS_PER_CLAIM = 900

_PROHIBITION_RE = re.compile(
    r"\b(must not|shall not|never|cannot|do not|don't|mustn't|forbidden|prohibited)\b",
    re.IGNORECASE,
)
_OBLIGATION_RE = re.compile(
    r"\b(must|shall|is required to|required to|always|only)\b", re.IGNORECASE
)
_THRESHOLD_RE = re.compile(
    r"(at least \d+|no more than \d+|up to \d+|within \d+|>=\s?\d+|<=\s?\d+|>\s?\d+"
    r"|<\s?\d+|\$\d+|\b\d+\s?(?:times|retries|attempts|seconds|ms|minutes|hours|days"
    r"|%|percent|mb|gb|kb|requests|items|entries|rows|tokens|characters|users|keys"
    r"|fields|endpoints|workers|concurrent)\b)",
    re.IGNORECASE,
)
_BEHAVIOR_RE = re.compile(
    r"\b(retr(?:y|ies|ied)|redirects?|emits?|sends?|validates?|rejects?|expires?"
    r"|locks?|throttles?|rate[-\s]limits?|rolls?\s?back|archives?|notifies?|publishes?"
    r"|queues?|schedules?|encrypts?|hashes?|revokes?|denies|denied|blocks?|grants?"
    r"|audit[-\s]logs?|webhooks?|signs?|verifies|rotates?|persists?)\b",
    re.IGNORECASE,
)
_BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.*)$")
_FENCE_RE = re.compile(r"^\s*```")
_IDENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{3,}")
_CITATION_RE = re.compile(r"([A-Za-z0-9_./-]+):(\d+)")

_STOPWORDS = frozenset(
    [
        "the", "and", "for", "with", "that", "this", "from", "must", "shall",
        "should", "will", "have", "been", "when", "they", "them", "their",
        "there", "where", "which", "while", "after", "before", "each", "every",
        "only", "into", "over", "under", "about", "more", "than", "less",
        "least", "most", "such", "user", "users", "system",
    ]
)

_SYSTEM_PROMPT = (
    "You verify whether a repository implements a single specification claim. "
    "You may only cite the evidence blocks provided — never invent file paths "
    "or line numbers. Reply with strict JSON only, no prose:\n"
    '{"verdict": "implemented|partial|missing|unknown", "confidence": 0.0-1.0, '
    '"rationale": "<=280 characters", "citations": [{"path": "rel/path", "line": 1}]}\n'
    "Verdict rules: 'implemented' when evidence clearly shows the claimed "
    "behavior; 'partial' when it shows a related but incomplete behavior; "
    "'missing' only when evidence clearly shows the behavior is absent; "
    "'unknown' when the evidence is insufficient to decide."
)


class _EvidenceBlock(BaseModel):
    path: str
    start_line: int = Field(ge=1)
    content: str


class _CitedRef(BaseModel):
    """Raw model-cited pointer — verified status is assigned, never trusted."""

    path: str
    line: int = Field(ge=1)


class _LLMVerdictPayload(BaseModel):
    verdict: SemanticVerdict
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""
    citations: list[_CitedRef] = Field(default_factory=list)


def _claim_tokens(text: str) -> list[str]:
    """Significant search tokens from a claim, ordered by first appearance."""
    tokens: list[str] = []
    seen: set[str] = set()
    for match in _IDENT_RE.finditer(text):
        token = match.group(0).lower()
        if token in _STOPWORDS or token in seen:
            continue
        seen.add(token)
        tokens.append(token)
        if len(tokens) >= MAX_CLAIM_TOKENS:
            break
    return tokens


def extract_semantic_claims(prd_md: str) -> list[SpecClaim]:
    """Extract normative, code-verifiable clauses from spec markdown.

    Bullets and prose lines are classified by normative signals; table rows,
    fenced code, and headings are skipped. ``claim_id`` values (``C01``…) are
    stable for a given document so reports diff cleanly across runs.
    """
    claims: list[SpecClaim] = []
    section = ""
    in_fence = False
    for line_no, raw in enumerate(prd_md.splitlines(), start=1):
        if _FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        heading = _HEADING_RE.match(raw)
        if heading:
            section = heading.group(1).strip()
            continue
        text = _BULLET_RE.sub("", raw).strip()
        if len(text) < MIN_CLAIM_LEN or "|" in text:
            continue
        kind = _classify(text)
        if kind is None:
            continue
        claims.append(
            SpecClaim(
                claim_id=f"C{len(claims) + 1:02d}",
                section=section,
                text=text,
                kind=kind,
                line=line_no,
            )
        )
        if len(claims) >= MAX_CLAIMS:
            break
    return claims


def _classify(text: str) -> SemanticClaimKind | None:
    if _PROHIBITION_RE.search(text):
        return "prohibition"
    if _OBLIGATION_RE.search(text):
        return "obligation"
    if _THRESHOLD_RE.search(text):
        return "threshold"
    if _BEHAVIOR_RE.search(text):
        return "behavior"
    return None


def _contract_paths(repo_map: RepoMap) -> dict[str, int]:
    """Indexed path -> contract-hit weight from known contracts."""
    weights: dict[str, int] = {}
    for contract_list in (
        repo_map.models,
        repo_map.routes,
        repo_map.telemetry,
        repo_map.adrs,
    ):
        for contract in contract_list:
            if contract.file_path:
                weights[contract.file_path] = weights.get(contract.file_path, 0) + 1
    return weights


def _collect_evidence(
    claim: SpecClaim,
    repo_map: RepoMap,
    repo_root: Path,
    embedder: Embedder | None = None,
) -> list[_EvidenceBlock]:
    """Bounded, IDF-weighted line windows from indexed files.

    Tokens are weighted by inverse document frequency so distinctive terms
    outrank corpus-common ones; files score on path hits (3x), contract
    presence (2x), and content hits (1x); the top files contribute the
    window with the densest claim-token coverage.

    When ``embedder`` is configured, cosine similarity between the claim and
    each candidate file adds ``EMBED_FILE_WEIGHT * cos`` to the score and can
    surface files sharing no claim tokens (vocabulary mismatch: "session
    timeout" vs an implementation using "idle expiry"). Embedding failures
    degrade to keyword-only scoring for that claim.
    """
    tokens = _claim_tokens(claim.text)
    if not tokens and embedder is None:
        return []
    root = repo_root.resolve()
    contract_weights = _contract_paths(repo_map)
    texts: dict[str, str] = {}
    matched: dict[str, set[str]] = {}
    doc_freq: dict[str, int] = dict.fromkeys(tokens, 0)
    for rel in repo_map.indexed_files[:MAX_EVIDENCE_FILES_SCANNED]:
        rel_norm = rel.lstrip("./")
        candidate = (root / rel_norm).resolve()
        if not candidate.is_relative_to(root) or not candidate.is_file():
            continue
        try:
            if candidate.stat().st_size > MAX_EVIDENCE_FILE_BYTES:
                continue
            content = candidate.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        texts[rel_norm] = content
        hits = {t for t in tokens if t in content.lower()}
        if hits:
            matched[rel_norm] = hits
            for t in hits:
                doc_freq[t] += 1
    if not texts:
        return []

    # IDF weighting: tokens appearing in few files (e.g. "throttle") carry
    # more signal than corpus-common ones (e.g. "api"); a cap of ~ln(150)
    # keeps a lone distinctive token from dominating path+contract boosts.
    files_scanned = len(repo_map.indexed_files[:MAX_EVIDENCE_FILES_SCANNED])
    token_weight = {
        t: math.log((files_scanned + 1) / (doc_freq[t] + 1)) + 1.0
        for t in tokens
    }

    claim_vec: list[float] | None = None
    file_vecs: dict[str, list[float]] = {}
    if embedder is not None:
        try:
            vectors = embedder.embed(
                [claim.text]
                + [
                    texts[rel][:MAX_EMBED_TEXT_CHARS]
                    for rel in texts
                ]
            )
            claim_vec = vectors[0]
            file_vecs = {
                rel: vec for rel, vec in zip(texts, vectors[1:])
            }
        except (EmbedUnavailableError, IndexError) as exc:
            logger.warning(
                "Embedding retrieval unavailable, using keyword scoring: %s",
                exc,
            )
            embedder = None

    def _score(rel_norm: str, hits: set[str]) -> float:
        score = (
            3 * sum(token_weight[t] for t in hits if t in rel_norm.lower())
            + 2 * contract_weights.get(rel_norm, 0)
            + sum(token_weight[t] for t in hits)
        )
        if claim_vec is not None and rel_norm in file_vecs:
            score += EMBED_FILE_WEIGHT * cosine(claim_vec, file_vecs[rel_norm])
        return score

    ranked: list[tuple[float, str, set[str]]] = []
    for rel_norm in texts:
        hits = matched.get(rel_norm, set())
        if not hits and claim_vec is None:
            continue
        sim = (
            cosine(claim_vec, file_vecs[rel_norm])
            if claim_vec is not None and rel_norm in file_vecs
            else 0.0
        )
        if hits or sim >= EMBED_MIN_COSINE:
            ranked.append((_score(rel_norm, hits), rel_norm, hits))
    ranked.sort(key=lambda item: -item[0])

    blocks: list[_EvidenceBlock] = []
    for _, rel_norm, hits in ranked:
        if len(blocks) >= MAX_EVIDENCE_BLOCKS:
            break
        lines = texts[rel_norm].splitlines()
        if hits:
            window = _best_token_window(lines, tokens)
        elif claim_vec is not None and embedder is not None:
            window = _best_embed_window(lines, claim_vec, embedder)
        else:
            window = None
        if window is None:
            continue
        start, content = window
        blocks.append(
            _EvidenceBlock(
                path=rel_norm, start_line=start + 1, content=content
            )
        )
    return blocks


def _best_token_window(
    lines: list[str], tokens: list[str]
) -> tuple[int, str] | None:
    """Return the window with the densest claim-token coverage.

    Scanning every hit position instead of anchoring on the first match
    keeps a decoy early mention (a stray comment or import) from winning
    over the region where the claim is actually implemented. Ties prefer
    the earliest window.
    """
    hit_positions = [
        i
        for i, line in enumerate(lines)
        if any(t in line.lower() for t in tokens)
    ]
    if not hit_positions:
        return None
    best_start = 0
    best_hits = -1
    for anchor in hit_positions:
        start = max(0, anchor - 2)
        end = start + EVIDENCE_WINDOW_LINES
        hits_in_window = sum(start <= p < end for p in hit_positions)
        if hits_in_window > best_hits:
            best_hits = hits_in_window
            best_start = start
    return best_start, "\n".join(
        lines[best_start : best_start + EVIDENCE_WINDOW_LINES]
    )


def _best_embed_window(
    lines: list[str], claim_vec: list[float], embedder: Embedder
) -> tuple[int, str] | None:
    """Return the window most similar to the claim by embedding.

    Used for semantic-only files (no claim tokens): strided windows are
    embedded lazily — only for files already ranked near the top — and the
    argmax-cosine window wins.
    """
    starts = list(range(0, max(len(lines), 1), EMBED_WINDOW_STRIDE))[
        :MAX_EMBED_WINDOWS
    ]
    windows = [
        "\n".join(lines[i : i + EVIDENCE_WINDOW_LINES]) for i in starts
    ]
    try:
        vecs = embedder.embed(windows)
    except EmbedUnavailableError:
        return None
    best_start = 0
    best_sim = -1.0
    for i, vec in zip(starts, vecs):
        sim = cosine(claim_vec, vec)
        if sim > best_sim:
            best_sim = sim
            best_start = i
    return best_start, "\n".join(
        lines[best_start : best_start + EVIDENCE_WINDOW_LINES]
    )


def _verify_evidence_citation(
    path: str, line: int, repo_root: Path, indexed_files: set[str]
) -> bool:
    """Reject citations that escape the root, miss the file, or overrun it."""
    rel = path.lstrip("./").strip()
    if not rel or rel.startswith("path/to/") or ".." in rel.split("/"):
        return False
    root = repo_root.resolve()
    candidate = (root / rel).resolve()
    if not candidate.is_relative_to(root):
        return False
    if rel not in indexed_files and not candidate.is_file():
        return False
    if candidate.is_file():
        try:
            total = len(candidate.read_text(encoding="utf-8").splitlines())
        except (OSError, UnicodeDecodeError):
            total = 0
        if line > total:
            return False
    return True


def _parse_verdict_payload(raw: str) -> _LLMVerdictPayload | None:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match is None:
        return None
    try:
        return _LLMVerdictPayload.model_validate(json.loads(match.group(0)))
    except (json.JSONDecodeError, ValueError):
        return None


def _judge_claim(
    claim: SpecClaim,
    blocks: list[_EvidenceBlock],
    llm_client: LLMClient,
    repo_root: Path,
    indexed_files: set[str],
) -> SemanticClaimVerdict:
    evidence_prompt = "\n\n".join(
        f"--- {block.path}:L{block.start_line} ---\n{block.content}"
        for block in blocks
    )[:MAX_EVIDENCE_PROMPT_CHARS]
    prompt = (
        f"CLAIM ({claim.kind}, section '{claim.section or 'top'}'):\n"
        f"{claim.text}\n\nEVIDENCE:\n{evidence_prompt or '(no candidate evidence found)'}"
    )
    try:
        raw = llm_client.generate(
            system=_SYSTEM_PROMPT, prompt=prompt, max_tokens=MAX_TOKENS_PER_CLAIM
        )
    except Exception as exc:  # noqa: BLE001 -- LLM failure must not kill the audit
        logger.warning("semantic audit LLM call failed for %s: %s", claim.claim_id, exc)
        return SemanticClaimVerdict(
            claim=claim,
            verdict="unknown",
            confidence=0.0,
            rationale="LLM call failed; candidate evidence is listed below.",
            evidence=_block_citations(blocks),
        )
    payload = _parse_verdict_payload(raw)
    if payload is None:
        return SemanticClaimVerdict(
            claim=claim,
            verdict="unknown",
            confidence=0.0,
            rationale="Unparseable LLM response; candidate evidence is listed below.",
            evidence=_block_citations(blocks),
        )
    verified: list[EvidenceCitation] = []
    rejected: list[str] = []
    for citation in payload.citations:
        if _verify_evidence_citation(
            citation.path, citation.line, repo_root, indexed_files
        ):
            verified.append(
                EvidenceCitation(
                    path=citation.path, line=citation.line, verified=True
                )
            )
        else:
            rejected.append(f"{citation.path}:{citation.line}")
    return SemanticClaimVerdict(
        claim=claim,
        verdict=payload.verdict,
        confidence=payload.confidence,
        rationale=payload.rationale[:500],
        evidence=verified,
        unverified_citations=rejected,
    )


def _block_citations(blocks: list[_EvidenceBlock]) -> list[EvidenceCitation]:
    return [
        EvidenceCitation(path=b.path, line=b.start_line, verified=True)
        for b in blocks
    ]


def audit_semantic_drift(
    prd_md: str,
    repo_map: RepoMap,
    *,
    prd_path: str,
    repo_root: Path | None = None,
    llm_client: LLMClient | None = None,
    embedder: Embedder | None = None,
) -> SemanticDriftReport:
    """Judge each extracted spec claim against bounded code evidence."""
    root = repo_root or Path(repo_map.repo_root)
    indexed_files = set(repo_map.indexed_files)
    claims = extract_semantic_claims(prd_md)
    verdicts: list[SemanticClaimVerdict] = []
    for claim in claims:
        blocks = _collect_evidence(claim, repo_map, root, embedder=embedder)
        if llm_client is None:
            verdicts.append(
                SemanticClaimVerdict(
                    claim=claim,
                    verdict="unknown",
                    confidence=0.0,
                    rationale=(
                        "Deterministic mode — candidate evidence is listed; "
                        "run with an LLM configured for a verdict."
                    ),
                    evidence=_block_citations(blocks),
                )
            )
            continue
        verdicts.append(_judge_claim(claim, blocks, llm_client, root, indexed_files))

    counts: Mapping[SemanticVerdict, int] = {
        verdict: sum(1 for v in verdicts if v.verdict == verdict)
        for verdict in ("implemented", "partial", "missing", "unknown")
    }
    total = len(verdicts)
    coverage = round(100 * counts["implemented"] / total) if total else 100
    return SemanticDriftReport(
        prd_path=prd_path,
        method="claude" if llm_client is not None else "deterministic",
        claims=verdicts,
        implemented_count=counts["implemented"],
        partial_count=counts["partial"],
        missing_count=counts["missing"],
        unknown_count=counts["unknown"],
        rejected_citations_count=sum(
            len(v.unverified_citations) for v in verdicts
        ),
        coverage_score=coverage,
    )


def format_semantic_report_markdown(report: SemanticDriftReport) -> str:
    """Render the semantic audit as a PM-readable Markdown report."""
    lines = [
        f"# Semantic Drift Audit — {report.prd_path}",
        "",
        (
            f"Coverage: **{report.coverage_score}%** implemented "
            f"({report.implemented_count} implemented, {report.partial_count} partial, "
            f"{report.missing_count} missing, {report.unknown_count} unknown) — "
            f"method: {report.method}"
        ),
    ]
    if report.rejected_citations_count:
        lines.append(
            f"\n> {report.rejected_citations_count} model-cited "
            "file:line references failed repository verification and were rejected."
        )
    for verdict in report.claims:
        icon = {
            "implemented": "✅",
            "partial": "🟡",
            "missing": "❌",
            "unknown": "❔",
        }[verdict.verdict]
        claim = verdict.claim
        lines.append(
            f"\n## {icon} {claim.claim_id} — {claim.section or 'top'}\n"
        )
        lines.append(f"> {claim.text}")
        lines.append(
            f"\n**{verdict.verdict}** (confidence {verdict.confidence:.2f}) — "
            f"{verdict.rationale}"
        )
        if verdict.evidence:
            cited = ", ".join(
                f"`{c.path}:{c.line}`" for c in verdict.evidence
            )
            lines.append(f"Evidence: {cited}")
        if verdict.unverified_citations:
            rejected = ", ".join(f"`{c}`" for c in verdict.unverified_citations)
            lines.append(f"Rejected citations: {rejected}")
    return "\n".join(lines) + "\n"
