from __future__ import annotations

import json
from pathlib import Path

import pytest

from attestline.cli import main

_SECRET_ENV_VARS = (
    "ATTESTLINE_API_TOKEN",
    "ATTESTLINE_WEBHOOK_SECRET",
    "ATTESTLINE_LINEAR_WEBHOOK_SECRET",
    "ATTESTLINE_JIRA_WEBHOOK_SECRET",
    "ATTESTLINE_GITHUB_OAUTH_CLIENT_ID",
    "ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET",
    "ATTESTLINE_AUDIT_LOG",
)


def test_doctor_json_valid_repo(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for var in _SECRET_ENV_VARS:
        monkeypatch.delenv(var, raising=False)

    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0

    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload["python_version"], str)
    assert payload["python_version"]
    assert isinstance(payload["server_extra_available"], bool)
    assert payload["plugin_valid"] is True
    assert payload["api_token_configured"] is False
    assert payload["github_webhook_secret_configured"] is False
    assert payload["linear_webhook_secret_configured"] is False
    assert payload["jira_webhook_secret_configured"] is False
    assert payload["sso_configured"] is False
    assert payload["audit_log_configured"] is False


def test_doctor_reports_audit_log_configured(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("ATTESTLINE_AUDIT_LOG", str(tmp_path / "audit.jsonl"))

    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["audit_log_configured"] is True


def test_doctor_reports_sso_configured(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_ID", "client-id-123")
    monkeypatch.setenv("ATTESTLINE_GITHUB_OAUTH_CLIENT_SECRET", "oauth-secret-value-456")

    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["sso_configured"] is True
    assert "oauth-secret-value-456" not in captured.out
    assert "oauth-secret-value-456" not in captured.err


def test_doctor_human_readable_never_leaks_secrets(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret_values = {
        "ATTESTLINE_API_TOKEN": "tok-super-secret-value-123",
        "ATTESTLINE_WEBHOOK_SECRET": "gh-super-secret-value-456",
        "ATTESTLINE_LINEAR_WEBHOOK_SECRET": "lin-super-secret-value-789",
        "ATTESTLINE_JIRA_WEBHOOK_SECRET": "jira-super-secret-value-000",
    }
    for key, val in secret_values.items():
        monkeypatch.setenv(key, val)

    exit_code = main(["doctor", "--repo", "."])
    assert exit_code == 0

    captured = capsys.readouterr()
    assert "Attestline Doctor" in captured.out
    assert "api_token_configured" in captured.out
    assert "configured" in captured.out
    for val in secret_values.values():
        assert val not in captured.out
        assert val not in captured.err


def test_doctor_json_never_leaks_secrets(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secret_values = {
        "ATTESTLINE_API_TOKEN": "tok-json-secret-111",
        "ATTESTLINE_WEBHOOK_SECRET": "gh-json-secret-222",
        "ATTESTLINE_LINEAR_WEBHOOK_SECRET": "lin-json-secret-333",
        "ATTESTLINE_JIRA_WEBHOOK_SECRET": "jira-json-secret-444",
    }
    for key, val in secret_values.items():
        monkeypatch.setenv(key, val)

    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["api_token_configured"] is True
    assert payload["github_webhook_secret_configured"] is True
    assert payload["linear_webhook_secret_configured"] is True
    assert payload["jira_webhook_secret_configured"] is True
    for val in secret_values.values():
        assert val not in captured.out
        assert val not in captured.err


def test_doctor_missing_repo_returns_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "does-not-exist"
    exit_code = main(["doctor", "--repo", str(missing)])
    assert exit_code == 2
    assert "does not exist" in capsys.readouterr().err


def test_doctor_invalid_plugin_returns_1(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    exit_code = main(["doctor", "--repo", str(tmp_path), "--json"])
    assert exit_code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_valid"] is False


def test_doctor_reports_org_store_health(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    store = tmp_path / "orgs.json"
    monkeypatch.setenv("ATTESTLINE_ORG_STORE", str(store))
    monkeypatch.setenv("ATTESTLINE_ORG_BACKEND", "file")

    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["org_store_configured"] is True
    assert payload["org_store_healthy"] is True

    store.write_text("{corrupt", encoding="utf-8")
    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["org_store_healthy"] is False


def test_doctor_reports_bench_agents(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    monkeypatch.setattr(
        cli_mod,
        "check_bench_agents",
        lambda **_kw: [
            {
                "agent": "codex",
                "label": "Codex CLI",
                "installed": True,
                "status": "ready",
                "detail": "Logged in using ChatGPT",
                "probed": False,
            },
            {
                "agent": "claude",
                "label": "Claude Code",
                "installed": True,
                "status": "needs-auth",
                "detail": "OAuth session expired",
                "probed": False,
            },
        ],
    )
    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["bench_agent_codex"] == "ready"
    assert payload["bench_agent_claude"] == "needs-auth"


def test_doctor_bench_agents_human_readable(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    monkeypatch.setattr(
        cli_mod,
        "check_bench_agents",
        lambda **_kw: [
            {
                "agent": "codex",
                "label": "Codex CLI",
                "installed": True,
                "status": "ready",
                "detail": "Logged in using ChatGPT",
                "probed": False,
            },
        ],
    )
    exit_code = main(["doctor", "--repo", "."])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "bench_agent_codex" in out
    assert "ready" in out
    assert "Logged in using ChatGPT" in out


def test_doctor_bench_check_crash_does_not_break_doctor(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import attestline.cli as cli_mod

    def _boom(**_kw: object) -> list[dict[str, object]]:
        raise RuntimeError("adapter table corrupt")

    monkeypatch.setattr(cli_mod, "check_bench_agents", _boom)
    exit_code = main(["doctor", "--repo", ".", "--json"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_valid"] is True
    assert not any(k.startswith("bench_agent_") for k in payload)
