"""The API response schema, generated from the document structure contract.

Nothing here is hand-maintained. Adding a field to
``app/output/document_structure.py`` adds it to the schema Claude is
constrained to, to the template, and to the output JSON, in one edit.

Two properties of the API's schema grammar shape this file:

* Constraints it does not accept - ``minimum``/``maximum``, ``maxItems``, and
  nullable enums - are stated in descriptions and enforced in code instead
  (:func:`app.models.document.coerce_payload` and
  :func:`app.analysis.analyzer._post_validate`).
* Grammar size is bounded. Thirty slots each wrapped in a four-key evidence
  envelope compiles to a grammar the API rejects outright, so the reply is
  shaped as *flat values* plus **one** repeated evidence record. The envelope
  is reassembled by :func:`merge_reply` on arrival, so the document contract
  is unchanged.
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.output import document_structure as ds

# Slots that are rendered chrome, not extracted content.
CHROME = {"footer_line", "confidence_caveat"}

# Absence is an empty string, never null: the grammar permits at most 16
# union-typed parameters, and 30 nullable slots would exceed that many times
# over. coerce_payload maps "" back to None, so a blank slot stays blank.
ABSENT = 'Empty string "" if the deck does not supply this.'

_VALUE_SCHEMA: Dict[str, Dict[str, Any]] = {
    "text": {"type": "string"},
    "prose": {"type": "string"},
    "date_text": {"type": "string"},
    "currency": {"type": "string"},
    "number": {"type": "string"},
}


def _value_schema(field: ds.Field) -> Dict[str, Any]:
    if field.kind == "enum":
        return {"type": "string"}

    if field.kind == "list_text":
        return {"type": "array", "items": {"type": "string"}}

    if field.kind == "list_object":
        properties: Dict[str, Any] = {}
        for key, _ in field.item_fields:
            properties[key] = (
                {"type": "integer"} if key == "source_slide" else {"type": "string"}
            )
        return {
            "type": "array",
            "items": {
                "type": "object",
                "properties": properties,
                "required": [key for key, _ in field.item_fields],
                "additionalProperties": False,
            },
        }

    return _VALUE_SCHEMA.get(field.kind, {"type": "string"})


def _describe(field: ds.Field) -> str:
    """Everything the grammar cannot enforce, said in words instead."""
    parts: List[str] = [field.placeholder.strip("[]").strip()]
    if field.kind == "currency":
        parts.append('Plain integer USD as a string - $2M is "2000000".')
    if field.kind == "enum" and field.allowed_values:
        parts.append("Exactly one of: " + ", ".join(field.allowed_values) + ".")
    if field.max_words:
        parts.append(f"Max {field.max_words} words.")
    if field.max_items:
        parts.append(f"Max {field.max_items} items.")
    if field.item_fields:
        parts.append("Each item: " + "; ".join(f"{k} = {v}" for k, v in field.item_fields))
    if field.notes:
        parts.append(field.notes)
    parts.append(ABSENT)
    return " ".join(p for p in parts if p)


def _fields() -> List[ds.Field]:
    return [f for f in ds.all_fields() if f.id not in CHROME]


def document_schema() -> Dict[str, Any]:
    """The extraction schema for ``output_config.format``."""
    values: Dict[str, Any] = {}
    for field in _fields():
        values[field.id] = {**_value_schema(field), "description": _describe(field)}

    evidence_item = {
        "type": "object",
        "properties": {
            "field": {
                "type": "string",
                "description": "The slot name this record describes, spelled exactly.",
            },
            "confidence": {
                "type": "number",
                "description": (
                    "Between 0.0 and 1.0. >=0.85 stated plainly; 0.60-0.84 partial "
                    "or implied; <0.60 inferred; 0.0 when absent from the deck."
                ),
            },
            "source_slides": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "Slide numbers this value was read from. Empty if absent.",
            },
            "note": {
                "type": "string",
                "description": (
                    "How a figure was derived, which slides disagree, or why confidence "
                    'is low. Empty string "" when the value is stated plainly.'
                ),
            },
        },
        "required": ["field", "confidence", "source_slides", "note"],
        "additionalProperties": False,
    }

    return {
        "type": "object",
        "properties": {
            "fields": {
                "type": "object",
                "description": "The extracted value for every slot.",
                "properties": values,
                "required": list(values),
                "additionalProperties": False,
            },
            "evidence": {
                "type": "array",
                "description": (
                    "One record per slot, giving its confidence, the slides it came "
                    "from, and any qualifying note. Include every slot you filled."
                ),
                "items": evidence_item,
            },
        },
        "required": ["fields", "evidence"],
        "additionalProperties": False,
    }


def merge_reply(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Fold the flat reply back into one evidence envelope per slot."""
    values = payload.get("fields") or {}
    evidence = payload.get("evidence") or []

    by_field: Dict[str, Dict[str, Any]] = {}
    for record in evidence:
        if isinstance(record, dict) and record.get("field"):
            by_field[str(record["field"])] = record

    merged: Dict[str, Any] = {}
    for field in _fields():
        record = by_field.get(field.id, {})
        merged[field.id] = {
            "value": values.get(field.id),
            "confidence": record.get("confidence", 0.0),
            "source_slides": record.get("source_slides", []),
            "note": record.get("note", ""),
        }
    return merged


def extraction_field_ids() -> List[str]:
    return [f.id for f in _fields()]
