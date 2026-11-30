"""Feedback ingest — parse customer/research feedback files into artifact
items.

Supported formats (chosen by file extension or explicit ``format``):

- ``markdown`` / ``text`` — each non-empty, non-heading line or bullet is
  one feedback item; headings supply a shared ``section`` attr.
- ``json`` — a list of strings, or a list of objects with ``title`` /
  ``body`` / ``attrs`` (``{"feedback": [...]}`` also accepted).
- ``csv`` — rows; ``title`` column required, optional ``body`` column.

Items become ``source`` artifacts — the raw edge of the traceability
chain (Source → Insight → …). Nothing here invents content: every item's
title and body come verbatim from the file.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Literal

IngestFormat = Literal["markdown", "text", "json", "csv"]

_FORMAT_BY_EXT = {
    ".md": "markdown",
    ".markdown": "markdown",
    ".txt": "text",
    ".json": "json",
    ".csv": "csv",
}

_MAX_ITEMS = 1000
_MAX_TITLE = 500
_MAX_BODY = 200_000


class IngestError(ValueError):
    """Raised when a feedback file cannot be parsed into items."""


def format_for_filename(name: str) -> IngestFormat | None:
    """Infer the ingest format from a filename's extension."""
    dot = name.rfind(".")
    if dot < 0:
        return None
    return _FORMAT_BY_EXT.get(name[dot:].lower())  # type: ignore[return-value]


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _item(title: str, body: str = "", attrs: dict[str, Any] | None = None) -> dict[str, Any]:
    title = _clip(title.strip(), _MAX_TITLE)
    if not title:
        raise IngestError("feedback item has an empty title")
    return {"title": title, "body": _clip(body.strip(), _MAX_BODY), "attrs": attrs or {}}


def _parse_lines(content: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    section = ""
    for raw in content.splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = line.lstrip("#").strip()
        if line.startswith("#") and heading:
            section = heading
            continue
        for marker in ("- ", "* ", "+ "):
            if line.startswith(marker):
                line = line[len(marker):].strip()
                break
        else:
            digits = line.split(".", 1)
            if (
                len(digits) == 2
                and digits[0].isdigit()
                and digits[1].strip()
            ):
                line = digits[1].strip()
        attrs = {"section": section} if section else {}
        items.append(_item(line, "", attrs))
    return items


def _parse_json(content: str) -> list[dict[str, Any]]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise IngestError(f"invalid JSON feedback file: {exc}") from exc
    if isinstance(data, dict):
        data = data.get("feedback")
    if not isinstance(data, list):
        raise IngestError(
            "JSON feedback must be a list of strings/objects or "
            '{"feedback": [...]}'
        )
    items: list[dict[str, Any]] = []
    for i, entry in enumerate(data):
        if isinstance(entry, str):
            items.append(_item(entry))
        elif isinstance(entry, dict):
            title = entry.get("title") or entry.get("text") or ""
            body = entry.get("body") or ""
            attrs = entry.get("attrs")
            if not isinstance(attrs, dict):
                attrs = {
                    k: v
                    for k, v in entry.items()
                    if k not in {"title", "text", "body"}
                }
            try:
                items.append(_item(str(title), str(body), attrs))
            except IngestError as exc:
                raise IngestError(f"JSON item {i}: {exc}") from exc
        else:
            raise IngestError(f"JSON item {i}: expected string or object")
    return items


def _parse_csv(content: str) -> list[dict[str, Any]]:
    try:
        reader = csv.DictReader(io.StringIO(content))
        rows = list(reader)
    except csv.Error as exc:
        raise IngestError(f"invalid CSV feedback file: {exc}") from exc
    if not rows:
        raise IngestError("CSV feedback file has no rows")
    fieldnames = {f.lower(): f for f in (reader.fieldnames or []) if f}
    title_col = fieldnames.get("title") or fieldnames.get("feedback")
    if title_col is None:
        raise IngestError(
            "CSV feedback needs a 'title' (or 'feedback') column; "
            f"found: {sorted(fieldnames)}"
        )
    body_col = fieldnames.get("body") or fieldnames.get("detail")
    items: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        attrs = {
            k: v
            for k, v in row.items()
            if k and k not in {title_col, body_col} and v
        }
        try:
            items.append(
                _item(
                    row.get(title_col) or "",
                    row.get(body_col) or "" if body_col else "",
                    attrs,
                )
            )
        except IngestError as exc:
            raise IngestError(f"CSV row {i + 2}: {exc}") from exc
    return items


def parse_feedback(
    content: str, fmt: IngestFormat
) -> list[dict[str, Any]]:
    """Parse feedback file content into ``{title, body, attrs}`` items."""
    if fmt in ("markdown", "text"):
        items = _parse_lines(content)
    elif fmt == "json":
        items = _parse_json(content)
    elif fmt == "csv":
        items = _parse_csv(content)
    else:  # pragma: no cover - Literal guards this
        raise IngestError(f"unknown ingest format {fmt!r}")
    if not items:
        raise IngestError("no feedback items found in file")
    if len(items) > _MAX_ITEMS:
        raise IngestError(
            f"feedback file has {len(items)} items; max {_MAX_ITEMS} per ingest"
        )
    return items
