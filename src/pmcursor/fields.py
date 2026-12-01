"""Custom field definitions for product artifacts (M58, P5).

PM tools treat custom fields as first-class: typed, declarative, and
enforced. ``attrs`` on artifacts stays free-form JSON — field
definitions add a *typed contract* on top: an org (optionally scoped to
a ``product``) declares ``key``/``label``/``type``/``options``/``required``
and artifact writes validate declared keys against it.

Undeclared attrs keys pass through untouched — custom fields constrain
the keys they name, they do not wall off the attrs dict.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from .tenancy import _utcnow

FieldType = Literal["string", "number", "boolean", "select"]

_FIELD_KEY_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")


class FieldDefinitionError(ValueError):
    """Raised when a field definition or attr value fails validation."""


class FieldDefinition(BaseModel):
    """A declared custom field, unique per (org, product, key)."""

    org_id: str
    product: str = ""
    key: str
    label: str = ""
    field_type: FieldType = "string"
    options: list[str] = Field(default_factory=list)
    required: bool = False
    description: str = ""
    created_at: str = ""
    updated_at: str = ""

    def stamp(self) -> FieldDefinition:
        now = _utcnow()
        return self.model_copy(
            update={
                "created_at": self.created_at or now,
                "updated_at": now,
            }
        )


def validate_field_definition(field: FieldDefinition) -> FieldDefinition:
    """Validate a definition's shape; returns it stamped."""
    if not _FIELD_KEY_RE.fullmatch(field.key):
        raise FieldDefinitionError(
            f"invalid field key {field.key!r}: must match "
            f"^{_FIELD_KEY_RE.pattern}$"
        )
    if field.field_type == "select" and not field.options:
        raise FieldDefinitionError(
            f"select field {field.key!r} requires at least one option"
        )
    if field.field_type != "select" and field.options:
        raise FieldDefinitionError(
            f"options are only valid on select fields ({field.key!r})"
        )
    if len(set(field.options)) != len(field.options):
        raise FieldDefinitionError(
            f"duplicate options on select field {field.key!r}"
        )
    return field.stamp()


def effective_fields(
    defs: list[FieldDefinition], product: str
) -> list[FieldDefinition]:
    """Field defs applicable to ``product``: org-wide (``""``) defaults
    overridden by product-specific defs with the same key."""
    merged = {f.key: f for f in defs if f.product == ""}
    for f in defs:
        if f.product == product:
            merged[f.key] = f
    return list(merged.values())


def validate_field_value(field: FieldDefinition, value: Any) -> None:
    """Check one attr value against its field definition.

    Raises :class:`FieldDefinitionError` on type/option mismatch.
    """
    if field.field_type == "string":
        if not isinstance(value, str):
            raise FieldDefinitionError(
                f"field {field.key!r} expects a string, got "
                f"{type(value).__name__}"
            )
    elif field.field_type == "number":
        # bool is an int subclass — reject it explicitly.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise FieldDefinitionError(
                f"field {field.key!r} expects a number, got "
                f"{type(value).__name__}"
            )
    elif field.field_type == "boolean":
        if not isinstance(value, bool):
            raise FieldDefinitionError(
                f"field {field.key!r} expects a boolean, got "
                f"{type(value).__name__}"
            )
    elif (
        field.field_type == "select"
        and (not isinstance(value, str) or value not in field.options)
    ):
        raise FieldDefinitionError(
            f"field {field.key!r} must be one of {field.options}, "
            f"got {value!r}"
        )


def validate_attrs_against_fields(
    fields: list[FieldDefinition],
    attrs: dict[str, Any],
    *,
    enforce_required: bool = False,
) -> None:
    """Validate ``attrs`` against declared field definitions.

    Only declared keys are checked; everything else in ``attrs`` passes.
    ``enforce_required`` additionally demands every ``required`` field be
    present — used on artifact *create* (updates may legitimately leave a
    required key unset only if it was never set; presence is still
    validated when provided).
    """
    by_key = {f.key: f for f in fields}
    for key, value in attrs.items():
        field = by_key.get(key)
        if field is not None:
            validate_field_value(field, value)
    if enforce_required:
        missing = [
            f.key for f in fields if f.required and f.key not in attrs
        ]
        if missing:
            raise FieldDefinitionError(
                f"missing required field(s): {', '.join(sorted(missing))}"
            )


def _coerce_scalar(field: FieldDefinition, value: str) -> Any:
    """Best-effort string → declared-type coercion for CLI attr input."""
    if field.field_type == "boolean":
        lowered = value.strip().lower()
        if lowered in ("true", "false"):
            return lowered == "true"
        return value
    if field.field_type == "number":
        try:
            return int(value)
        except ValueError:
            pass
        try:
            return float(value)
        except ValueError:
            return value
    return value


def coerce_attrs_for_fields(
    fields: list[FieldDefinition],
    product: str,
    attrs: dict[str, Any],
) -> dict[str, Any]:
    """Coerce string attr values to their declared field types.

    CLIs accept ``--attr key=value`` as strings; declared ``number`` and
    ``boolean`` fields need real types or validation rejects them. Only
    declared keys with string values are touched — undeclared attrs and
    already-typed values pass through unchanged, and unparseable strings
    are left as-is so validation reports the honest mismatch.
    """
    by_key = {f.key: f for f in effective_fields(fields, product)}
    out = dict(attrs)
    for key, field in by_key.items():
        value = out.get(key)
        if isinstance(value, str):
            out[key] = _coerce_scalar(field, value)
    return out
