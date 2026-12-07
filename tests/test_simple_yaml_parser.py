"""Tests for the dependency-free `_parse_simple_yaml` fallback used for
OpenAPI `.yaml` specs when the document is not JSON."""

from __future__ import annotations

from pathlib import Path

from attestline._multistack_indexer import (
    _extract_openapi_contracts,
    _parse_simple_yaml,
)


def test_parse_simple_yaml_flush_left_block_sequence() -> None:
    doc = "required:\n- id\n- amount\ntype: object\n"
    parsed = _parse_simple_yaml(doc)
    assert parsed == {"required": ["id", "amount"], "type": "object"}


def test_parse_simple_yaml_indented_block_sequence() -> None:
    doc = "required:\n  - id\n  - amount\n"
    parsed = _parse_simple_yaml(doc)
    assert parsed == {"required": ["id", "amount"]}


def test_parse_simple_yaml_nested_maps_and_comments() -> None:
    doc = (
        "components:  # inline comment\n"
        "  schemas:\n"
        "    Widget:  # trailing comment\n"
        "      type: 'object'  # quoted scalar\n"
        '      title: "A # not a comment"\n'
    )
    parsed = _parse_simple_yaml(doc)
    assert parsed["components"]["schemas"]["Widget"]["type"] == "object"
    assert parsed["components"]["schemas"]["Widget"]["title"] == "A # not a comment"


def test_parse_simple_yaml_flow_sequence_and_document_markers() -> None:
    doc = "---\nrequired: [id, 'amount']\nempty: []\n...\n"
    parsed = _parse_simple_yaml(doc)
    assert parsed == {"required": ["id", "amount"], "empty": []}


def test_parse_simple_yaml_sibling_key_after_sequence() -> None:
    doc = "list:\n- a\n- b\nnext: value\n"
    parsed = _parse_simple_yaml(doc)
    assert parsed == {"list": ["a", "b"], "next": "value"}


def test_openapi_yaml_flush_left_required_fields(tmp_path: Path) -> None:
    spec_path = tmp_path / "openapi.yaml"
    spec_path.write_text(
        "openapi: 3.1.0\n"
        "components:\n"
        "  schemas:\n"
        "    BillingRecord:\n"
        "      type: object\n"
        "      required:\n"
        "      - id\n"
        "      - amount\n"
        "      properties:\n"
        "        id:\n"
        "          type: string\n"
        "        amount:\n"
        "          type: number\n"
        "        memo:\n"
        "          type: string\n",
        encoding="utf-8",
    )
    models, _routes = _extract_openapi_contracts(spec_path, "openapi.yaml")
    assert len(models) == 1
    required_by_field = {f.name: f.required for f in models[0].fields}
    assert required_by_field == {"id": True, "amount": True, "memo": False}
