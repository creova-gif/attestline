"""Release consistency tests for package metadata, plugin manifests, and docs."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from attestline.mcp_server import SERVER_VERSION, list_mcp_tool_definitions
from attestline.sarif import TOOL_VERSION

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_NON_EMPTY_FILES = (
    "README.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "Dockerfile",
    ".dockerignore",
    ".github/workflows/release.yml",
    "docs/ROADMAP.md",
)


def _read_plugin_version(manifest_path: Path) -> str:
    data: object = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), f"{manifest_path} must contain a JSON object"
    version: object = data.get("version")
    assert isinstance(version, str) and version.strip(), (
        f"{manifest_path} must define a non-empty string 'version'"
    )
    return version


def test_release_versions_match() -> None:
    pyproject_path = REPO_ROOT / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        pyproject_data: object = tomllib.load(f)

    assert isinstance(pyproject_data, dict), "pyproject.toml must parse to a mapping"
    project_section: object = pyproject_data.get("project")
    assert isinstance(project_section, dict), "pyproject.toml must define [project]"
    pyproject_version: object = project_section.get("version")
    assert isinstance(pyproject_version, str) and pyproject_version.strip(), (
        "pyproject.toml [project].version must be a non-empty string"
    )

    cursor_version = _read_plugin_version(REPO_ROOT / ".cursor-plugin" / "plugin.json")
    claude_version = _read_plugin_version(REPO_ROOT / ".claude-plugin" / "plugin.json")

    assert cursor_version == pyproject_version, (
        f".cursor-plugin/plugin.json version ({cursor_version!r}) != "
        f"pyproject.toml version ({pyproject_version!r})"
    )
    assert claude_version == pyproject_version, (
        f".claude-plugin/plugin.json version ({claude_version!r}) != "
        f"pyproject.toml version ({pyproject_version!r})"
    )

    assert SERVER_VERSION == pyproject_version, (
        f"mcp_server.SERVER_VERSION ({SERVER_VERSION!r}) != "
        f"pyproject.toml version ({pyproject_version!r})"
    )
    assert TOOL_VERSION == pyproject_version, (
        f"sarif.TOOL_VERSION ({TOOL_VERSION!r}) != pyproject.toml version ({pyproject_version!r})"
    )


def test_required_release_files_exist_and_non_empty() -> None:
    for rel_path in REQUIRED_NON_EMPTY_FILES:
        file_path = REPO_ROOT / rel_path
        assert file_path.is_file(), f"Required release file is missing: {rel_path}"
        content = file_path.read_text(encoding="utf-8").strip()
        assert content, f"Required release file is empty: {rel_path}"


def test_cli_docs_cover_all_subcommands() -> None:
    """The /docs/cli reference table documents every CLI subcommand.

    The page claims full coverage verified against --help; the argparse
    parser is the source of truth for the subcommand set — new commands
    must land in the docs table or this fails."""
    from attestline._cli_parser import build_parser

    parser = build_parser()
    sub_action = next(a for a in parser._actions if type(a).__name__ == "_SubParsersAction")
    real = set(sub_action.choices or {})
    page = (REPO_ROOT / "ui" / "app" / "docs" / "cli" / "page.tsx").read_text(encoding="utf-8")
    documented = set(re.findall(r'name:\s*"([a-z][a-z0-9-]+)"', page))
    assert real <= documented, f"Subcommands missing from /docs/cli: {sorted(real - documented)}"
    phantom = documented - real
    assert not phantom, f"/docs/cli lists nonexistent commands: {sorted(phantom)}"


def test_docs_mcp_tools_match_server() -> None:
    """The /docs page lists exactly the MCP tools the server exposes.

    mcp_server._TOOL_DEFINITIONS is the source of truth — a renamed or
    added tool must land on the docs page, and the page must not claim
    tools that do not exist."""
    real = {t["name"] for t in list_mcp_tool_definitions()}
    page = (REPO_ROOT / "ui" / "app" / "docs" / "page.tsx").read_text(encoding="utf-8")
    documented = set(re.findall(r'"(attestline_[a-z_]+)"', page))
    assert real == documented, (
        f"MCP tool drift — missing from /docs: {sorted(real - documented)}; "
        f"phantom on /docs: {sorted(documented - real)}"
    )


def test_changelog_structure() -> None:
    """CHANGELOG follows Keep-a-Changelog: an [Unreleased] section first,
    then unique semver version headings (a retitled Unreleased or duplicate
    version section corrupts the release history)."""

    content = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## \[(.+?)\]", content, re.MULTILINE)
    assert headings, "CHANGELOG has no section headings"
    assert headings[0] == "Unreleased", (
        f"First CHANGELOG section must be [Unreleased], got [{headings[0]}]"
    )
    versions = headings[1:]
    assert len(versions) == len(set(versions)), f"Duplicate CHANGELOG version sections: {versions}"
    for version in versions:
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), (
            f"CHANGELOG section [{version}] is not a semver heading"
        )
