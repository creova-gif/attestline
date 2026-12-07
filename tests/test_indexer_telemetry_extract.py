from __future__ import annotations

from pathlib import Path

from attestline.indexer import index_repository


def _events(repo: Path) -> dict[str, list[str]]:
    repo_map = index_repository(repo)
    return {e.event_name: e.properties for e in repo_map.telemetry}


def test_posthog_capture_arg_shapes(tmp_path: Path) -> None:
    (tmp_path / "events.py").write_text(
        "import posthog\n\n"
        "def track(user_id, distinct):\n"
        "    posthog.capture('plan_viewed', {'org_id': 'x', 'seats': 3})\n"
        "    posthog.capture(distinct, 'checkout_started', {'cart': 1})\n"
        "    posthog.capture('signup_only')\n"
        "    posthog.capture(event='kw_event', properties={'plan': 'pro'})\n"
        "    posthog.capture(123)\n",
    )
    events = _events(tmp_path)
    assert events["plan_viewed"] == ["org_id", "seats"]
    assert events["checkout_started"] == ["cart"]
    assert events["signup_only"] == []
    assert events["kw_event"] == ["plan"]
    assert len(events) == 4  # capture(123) yields no contract


def test_langfuse_call_and_decorator_shapes(tmp_path: Path) -> None:
    (tmp_path / "observed.py").write_text(
        "from langfuse import observe\n"
        "import langfuse_context\n\n"
        "@observe(name='checkout_observed')\n"
        "def checkout():\n"
        "    langfuse_context.score('quality', metadata={'rubric': 'a'})\n\n"
        "@observe\n"
        "def plain():\n"
        "    pass\n",
    )
    events = _events(tmp_path)
    assert events["checkout_observed"] == []
    assert events["quality"] == ["rubric"]
    assert events["plain"] == []


def test_index_repository_skips_unindexable_files(tmp_path: Path) -> None:
    (tmp_path / "broken.py").write_text("def broken(:\n")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "skipped.py").write_text("x = 1\n")
    big = tmp_path / "big.py"
    big.write_text("x = 1\n" * 3_000_000)
    repo_map = index_repository(tmp_path)
    indexed = set(repo_map.indexed_files)
    assert "broken.py" in indexed  # indexed as file, just no contracts
    assert repo_map.models == []
    assert not any("hidden" in f for f in indexed)
    assert "big.py" not in indexed
