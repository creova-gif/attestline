"""Tests for the deterministic eval suite."""

from __future__ import annotations

from attestline.eval_runner import run_eval_suite
from attestline.models import EvalSuiteResult


def test_eval_suite_all_cases_pass() -> None:
    suite = run_eval_suite()
    assert isinstance(suite, EvalSuiteResult)
    assert suite.passed is True
    assert suite.cases_total == 13
    assert suite.cases_passed == 13


def test_eval_suite_covers_moat_capabilities() -> None:
    names = {c.name for c in run_eval_suite().cases}
    assert names == {
        "drift_recall",
        "semantic_audit",
        "progress_verification",
        "execution_graph",
        "risk_prediction",
        "schedule_cpm",
        "comms_ingestion",
        "benchmark_privacy",
        "workflow_release_check",
        "workflow_spec_review",
        "workflow_determinism",
        "workflow_failure_isolation",
        "agent_bench",
    }


def test_eval_suite_cases_are_deterministic() -> None:
    first = run_eval_suite()
    second = run_eval_suite()
    assert [c.passed for c in first.cases] == [c.passed for c in second.cases]
    assert [c.name for c in first.cases] == [c.name for c in second.cases]
