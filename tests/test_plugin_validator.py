from __future__ import annotations

import json
from pathlib import Path

from pmcursor.plugin_validator import validate_plugin_manifests


def _plugin_repo(
    tmp_path: Path,
    *,
    manifest: dict[str, object] | None = None,
    skills: dict[str, str] | None = None,
) -> Path:
    plugin_dir = tmp_path / ".cursor-plugin"
    plugin_dir.mkdir(parents=True)
    if manifest is not None:
        (plugin_dir / "plugin.json").write_text(json.dumps(manifest))
    for rel, text in (skills or {}).items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return tmp_path


_VALID_SKILL = "---\nname: demo\ndescription: a skill\n---\nbody\n"


def test_missing_cursor_manifest_is_invalid(tmp_path: Path) -> None:
    result = validate_plugin_manifests(tmp_path)
    assert result.valid is False
    assert any("not found" in e for e in result.errors)


def test_malformed_manifest_json_is_invalid(tmp_path: Path) -> None:
    repo = _plugin_repo(tmp_path)
    (repo / ".cursor-plugin" / "plugin.json").write_text("{not json")
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("Failed to parse" in e for e in result.errors)


def test_invalid_name_and_version_reported(tmp_path: Path) -> None:
    repo = _plugin_repo(tmp_path, manifest={"name": "Bad_Name", "version": "1.0"})
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("kebab" in e for e in result.errors)
    assert any("version" in e.lower() for e in result.errors)


def test_claude_manifest_mismatch_reported(tmp_path: Path) -> None:
    repo = _plugin_repo(
        tmp_path,
        manifest={"name": "demo", "version": "1.0.0"},
    )
    claude_dir = repo / ".claude-plugin"
    claude_dir.mkdir()
    (claude_dir / "plugin.json").write_text(
        json.dumps({"name": "other", "version": "2.0.0"})
    )
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("name mismatch" in e for e in result.errors)
    assert any("version mismatch" in e for e in result.errors)


def test_claude_manifest_malformed_reported(tmp_path: Path) -> None:
    repo = _plugin_repo(tmp_path, manifest={"name": "demo", "version": "1.0.0"})
    claude_dir = repo / ".claude-plugin"
    claude_dir.mkdir()
    (claude_dir / "plugin.json").write_text("[broken")
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any(".claude-plugin" in e for e in result.errors)


def test_missing_declared_dir_and_empty_dir_reported(tmp_path: Path) -> None:
    repo = _plugin_repo(
        tmp_path,
        manifest={
            "name": "demo",
            "version": "1.0.0",
            "skills": "./skills/",
            "agents": "./agents/",
        },
    )
    (repo / "agents").mkdir()
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("does not exist" in e for e in result.errors)
    assert any("No agents files" in e for e in result.errors)


def test_frontmatter_failures_reported(tmp_path: Path) -> None:
    repo = _plugin_repo(
        tmp_path,
        manifest={"name": "demo", "version": "1.0.0", "skills": "./skills/"},
        skills={
            "skills/no-front/SKILL.md": "just text\n",
            "skills/no-keys/SKILL.md": "---\ntitle: x\n---\nbody\n",
        },
    )
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("frontmatter" in e for e in result.errors)
    assert any("missing required key" in e for e in result.errors)


def test_absolute_component_path_rejected_without_crash(tmp_path: Path) -> None:
    # Regression: an absolute declared path previously still got scanned and
    # crashed in relative_to when files existed outside the repo.
    repo = _plugin_repo(
        tmp_path,
        manifest={"name": "demo", "version": "1.0.0", "skills": "/tmp"},
    )
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("relative path" in e for e in result.errors)


def test_traversal_component_path_rejected_without_crash(tmp_path: Path) -> None:
    repo = _plugin_repo(
        tmp_path,
        manifest={"name": "demo", "version": "1.0.0", "agents": "../agents"},
    )
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("traverse" in e for e in result.errors)


def test_component_dir_resolving_outside_repo_rejected(tmp_path: Path) -> None:
    outside = tmp_path / "outside" / "skills"
    outside.mkdir(parents=True)
    (outside / "SKILL.md").write_text(_VALID_SKILL)
    repo = _plugin_repo(
        tmp_path / "repo", manifest={"name": "demo", "version": "1.0.0"}
    )
    link = repo / "skills"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        return  # platform without symlink support
    (repo / ".cursor-plugin" / "plugin.json").write_text(
        json.dumps({"name": "demo", "version": "1.0.0", "skills": "./skills"})
    )
    result = validate_plugin_manifests(repo)
    assert result.valid is False
    assert any("outside the repository" in e for e in result.errors)
