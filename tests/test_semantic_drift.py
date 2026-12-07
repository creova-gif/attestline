"""Tests for the semantic drift audit (spec claims vs. code evidence)."""

from __future__ import annotations

from pathlib import Path

import pytest

from attestline.cli import main as cli_main
from attestline.models import RepoMap
from attestline.semantic_drift import (
    audit_semantic_drift,
    extract_semantic_claims,
    format_semantic_report_markdown,
)

PRD = """# Payments Spec

## Checkout

- Users must be able to retry a failed payment up to 3 times.
- The API must not charge a card before order confirmation.
- Refunds above $500 require manager approval.

## Observability

- The checkout service emits a `payment_failed` telemetry event on decline.
- Some prose that makes no normative statement at all whatsoever.

| table | row | skipped |
| --- | --- | --- |

```python
must_not_count_inside_fences = True
```
"""


def _repo_map(root: Path, files: list[str]) -> RepoMap:
    return RepoMap(repo_root=str(root), indexed_files=files)


def _write(root: Path, rel: str, content: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


class ScriptedLLM:
    """Deterministic LLMClient stub returning queued responses."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def generate(self, *, system: str, prompt: str, max_tokens: int) -> str:
        self.calls += 1
        return self._responses[(self.calls - 1) % len(self._responses)]


def test_extract_semantic_claims(tmp_path: Path) -> None:
    claims = extract_semantic_claims(PRD)
    by_id = {c.claim_id: c for c in claims}

    assert by_id["C01"].kind == "obligation"
    assert by_id["C01"].section == "Checkout"
    assert "retry" in by_id["C01"].text
    assert by_id["C02"].kind == "prohibition"
    assert by_id["C03"].kind == "threshold"
    assert by_id["C04"].kind == "behavior"
    assert by_id["C04"].section == "Observability"
    # Non-normative prose, table rows, and fenced code are all skipped.
    assert len(claims) == 4
    assert all(c.line > 0 for c in claims)


def test_offline_audit_reports_unknown_with_evidence(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "src/payments.py",
        "def charge(order):\n    if order.retries > 3:\n        raise PaymentError()\n",
    )
    repo_map = _repo_map(tmp_path, ["src/payments.py"])
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=None
    )

    assert report.method == "deterministic"
    assert len(report.claims) == 4
    assert all(v.verdict == "unknown" for v in report.claims)
    retry_claim = report.claims[0]
    assert retry_claim.evidence
    assert retry_claim.evidence[0].path == "src/payments.py"
    assert retry_claim.evidence[0].verified
    assert report.coverage_score == 0


def test_llm_verdict_verifies_real_citations(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "src/payments.py",
        "MAX_RETRIES = 3\n\ndef charge(order):\n    return retry(order, times=MAX_RETRIES)\n",
    )
    repo_map = _repo_map(tmp_path, ["src/payments.py"])
    llm = ScriptedLLM(
        [
            (
                '{"verdict": "implemented", "confidence": 0.9, '
                '"rationale": "retry capped at 3", '
                '"citations": [{"path": "src/payments.py", "line": 1}]}'
            )
        ]
        * 4
    )
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=llm
    )

    assert report.method == "claude"
    assert report.implemented_count == 4
    assert report.coverage_score == 100
    assert report.claims[0].evidence[0].path == "src/payments.py"
    assert report.claims[0].evidence[0].verified


def test_llm_hallucinated_citations_are_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "src/real.py", "x = 1\n")
    repo_map = _repo_map(tmp_path, ["src/real.py"])
    llm = ScriptedLLM(
        [
            (
                '{"verdict": "implemented", "confidence": 0.8, "rationale": "ok", '
                '"citations": [{"path": "src/imaginary.py", "line": 5}, '
                '{"path": "src/real.py", "line": 9999}, '
                '{"path": "../escape.py", "line": 1}]}'
            )
        ]
        * 4
    )
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=llm
    )

    assert report.rejected_citations_count == 12
    assert all(not v.evidence for v in report.claims)
    rejected = report.claims[0].unverified_citations
    assert "src/imaginary.py:5" in rejected
    assert "src/real.py:9999" in rejected
    assert "../escape.py:1" in rejected


def test_llm_failures_degrade_to_unknown(tmp_path: Path) -> None:
    _write(tmp_path, "src/payments.py", "def retry(): pass\n")
    repo_map = _repo_map(tmp_path, ["src/payments.py"])

    class FailingLLM:
        def generate(self, *, system: str, prompt: str, max_tokens: int) -> str:
            raise RuntimeError("upstream 503")

    report = audit_semantic_drift(
        PRD,
        repo_map,
        prd_path="SPEC.md",
        repo_root=tmp_path,
        llm_client=FailingLLM(),
    )
    assert all(v.verdict == "unknown" for v in report.claims)
    assert "failed" in report.claims[0].rationale.lower()

    gibberish = ScriptedLLM(["I cannot determine this from the evidence."] * 4)
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=gibberish
    )
    assert all(v.verdict == "unknown" for v in report.claims)
    assert "unparseable" in report.claims[0].rationale.lower()


def test_mixed_verdicts_score_coverage(tmp_path: Path) -> None:
    _write(tmp_path, "src/payments.py", "MAX_RETRIES = 3\n")
    repo_map = _repo_map(tmp_path, ["src/payments.py"])
    llm = ScriptedLLM(
        [
            '{"verdict": "implemented", "confidence": 1, "rationale": "a", "citations": []}',
            '{"verdict": "partial", "confidence": 1, "rationale": "b", "citations": []}',
            '{"verdict": "missing", "confidence": 1, "rationale": "c", "citations": []}',
            '{"verdict": "missing", "confidence": 1, "rationale": "d", "citations": []}',
        ]
    )
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=llm
    )
    assert (report.implemented_count, report.partial_count) == (1, 1)
    assert report.missing_count == 2
    assert report.coverage_score == 25


def test_markdown_report_lists_verdicts(tmp_path: Path) -> None:
    repo_map = _repo_map(tmp_path, [])
    report = audit_semantic_drift(
        PRD, repo_map, prd_path="SPEC.md", repo_root=tmp_path, llm_client=None
    )
    md = format_semantic_report_markdown(report)
    assert "Semantic Drift Audit" in md
    assert "C01" in md and "unknown" in md
    assert "retry" in md


def test_cli_semantic_audit_offline_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    prd = tmp_path / "SPEC.md"
    prd.write_text(PRD, encoding="utf-8")
    _write(tmp_path, "src/payments.py", "MAX_RETRIES = 3\n")

    rc = cli_main(
        [
            "semantic-audit",
            "--prd",
            str(prd),
            "--repo",
            str(tmp_path),
            "--offline",
            "--json",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert '"method": "deterministic"' in out
    assert "C01" in out


def test_cli_semantic_audit_missing_prd(tmp_path: Path) -> None:
    rc = cli_main(
        [
            "semantic-audit",
            "--prd",
            str(tmp_path / "nope.md"),
            "--repo",
            str(tmp_path),
        ]
    )
    assert rc == 2


def test_cli_semantic_audit_fail_on_missing(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prd = tmp_path / "SPEC.md"
    prd.write_text(PRD, encoding="utf-8")
    llm = ScriptedLLM(
        [('{"verdict": "missing", "confidence": 0.9, "rationale": "no evidence", "citations": []}')]
        * 4
    )
    from attestline import cli

    monkeypatch.setattr(cli, "default_llm_client", lambda: llm)
    rc = cli_main(
        [
            "semantic-audit",
            "--prd",
            str(prd),
            "--repo",
            str(tmp_path),
            "--json",
            "--fail-on-missing",
        ]
    )
    assert rc == 1
    capsys.readouterr()


def test_evidence_window_prefers_token_dense_region(tmp_path: Path) -> None:
    # A lone early mention must not beat the dense implementation block:
    # the old first-match anchor would return a window starting at line 1.
    decoy = "# See gateway docs for details\n" + "pass\n" * 19
    dense = (
        "def apply_throttle():\n"
        "    throttle(payment)\n"
        "    retries = compute()\n"
        "    return payment\n"
    )
    _write(tmp_path, "handler.py", decoy + dense)
    repo_map = _repo_map(tmp_path, ["handler.py"])
    prd = "# S\n\n- The gateway must throttle payment retries.\n"

    report = audit_semantic_drift(
        prd, repo_map, prd_path="S.md", repo_root=tmp_path, llm_client=None
    )

    assert report.claims[0].evidence[0].path == "handler.py"
    assert report.claims[0].evidence[0].line == 19


def test_evidence_ranking_prefers_distinctive_token(tmp_path: Path) -> None:
    # Equal-weight scoring would rank a 2-common-token file above a lone
    # distinctive-token file; IDF lifts the rare term above the common pair.
    for i in range(10):
        _write(
            tmp_path,
            f"mod_{i}.py",
            "def handle(payment, requests):\n    return requests\n",
        )
    _write(
        tmp_path,
        "limiter.py",
        "def throttle(request):\n    return request\n",
    )
    files = [f"mod_{i}.py" for i in range(10)] + ["limiter.py"]
    repo_map = _repo_map(tmp_path, files)
    prd = "# S\n\n- The gateway must throttle payment requests.\n"

    report = audit_semantic_drift(
        prd, repo_map, prd_path="S.md", repo_root=tmp_path, llm_client=None
    )

    assert report.claims[0].evidence[0].path == "limiter.py"


class FakeEmbedder:
    """Deterministic Embedder stub — markers map texts to vectors."""

    def __init__(self, rules: list[tuple[str, list[float]]]) -> None:
        self._rules = rules
        self.calls = 0

    @property
    def model(self) -> str:
        return "fake-embed"

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * max(len(v) for _, v in self._rules)
            for marker, rule_vec in self._rules:
                if marker in text:
                    vec = [a + b for a, b in zip(vec, rule_vec)]
            out.append(vec)
        return out


class BrokenEmbedder:
    @property
    def model(self) -> str:
        return "broken"

    def embed(self, texts: list[str]) -> list[list[float]]:
        from attestline.embeddings import EmbedUnavailableError

        raise EmbedUnavailableError("endpoint down")


def test_embedding_surfaces_token_free_file(tmp_path: Path) -> None:
    prd = "# Spec\n\n- Sessions must expire after 30 days of inactivity.\n"
    _write(
        tmp_path,
        "src/auth.py",
        "def enforce():\n    # no claim tokens here\n"
        + "    idle_ttl = 2592000\n" * 1
        + "    return kill_session_after(idle_ttl)\n",
    )
    # "idle_ttl" and claim's "expire" share the same axis → cosine 1.0, but
    # the file contains zero claim tokens ("expire", "sessions", "days",
    # "inactivity" — note "session" ≠ "sessions").
    embedder = FakeEmbedder([("expire", [1.0, 0.0]), ("idle_ttl", [1.0, 0.0])])
    report = audit_semantic_drift(
        prd,
        _repo_map(tmp_path, ["src/auth.py"]),
        prd_path="PRD.md",
        repo_root=tmp_path,
        embedder=embedder,
    )
    assert "src/auth.py" in [e.path for e in report.claims[0].evidence]


def test_embedding_failure_falls_back_to_keyword(tmp_path: Path) -> None:
    _write(
        tmp_path,
        "src/payments.py",
        "RETRY_LIMIT = 3\n" + "\n".join(f"line_{i}" for i in range(20)),
    )
    report = audit_semantic_drift(
        PRD,
        _repo_map(tmp_path, ["src/payments.py"]),
        prd_path="PRD.md",
        repo_root=tmp_path,
        embedder=BrokenEmbedder(),
    )
    # Keyword path still delivers token-matched evidence despite the
    # embedder failing.
    assert "src/payments.py" in [e.path for e in report.claims[0].evidence]
