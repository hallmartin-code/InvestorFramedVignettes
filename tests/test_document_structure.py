"""The document structure contract must stay company-neutral and self-consistent."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.output import document_structure as ds

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "DOCUMENT_STRUCTURE.md"


def test_template_is_in_sync_with_the_module():
    """The checked-in template must match what the module renders today."""
    assert TEMPLATE.exists(), "run: python -m app.output.document_structure"
    assert TEMPLATE.read_text(encoding="utf-8") == ds.render_markdown()


def test_json_skeleton_parses():
    block = ds.render_markdown().split("```json", 1)[1].split("```", 1)[0]
    payload = json.loads(block)
    assert "provenance" in payload
    for field_id in ds.extraction_field_ids():
        assert field_id in payload, f"{field_id} missing from the JSON skeleton"
        assert set(payload[field_id]) == {"value", "confidence", "source_slides", "note"}


def test_every_field_declares_a_valid_kind():
    for f in ds.all_fields():
        assert f.kind in ds.KINDS, f"{f.id} has unknown kind {f.kind}"


def test_every_extraction_field_has_a_placeholder():
    chrome = {"footer_line", "confidence_caveat"}
    for f in ds.all_fields():
        if f.id in chrome:
            continue
        assert f.placeholder.strip(), f"{f.id} has no placeholder"


def test_placeholders_are_bracketed_not_examples():
    """A placeholder describes the slot; it must never be a specimen value."""
    chrome = {"footer_line", "confidence_caveat"}
    for f in ds.all_fields():
        if f.id in chrome:
            continue
        assert f.placeholder.lstrip().startswith("["), (
            f"{f.id} placeholder looks like real content, not a slot description"
        )


def test_list_fields_are_bounded():
    for f in ds.all_fields():
        if f.kind.startswith("list"):
            assert f.max_items, f"{f.id} is a list with no item cap"


def test_object_lists_declare_an_item_shape():
    for f in ds.all_fields():
        if f.kind == "list_object":
            assert f.item_fields, f"{f.id} is a list_object with no item_fields"


def test_field_ids_are_unique():
    ids = [f.id for f in ds.all_fields()]
    assert len(ids) == len(set(ids))


def test_sections_cover_every_region():
    for region in ("header", "body_left", "body_right", "assessment", "footer"):
        assert ds.sections_in(region), f"no sections in region {region}"


@pytest.mark.parametrize(
    "term",
    [
        # Terms from the specimen the structure was derived from. If any of these
        # reappear, company data has leaked back into the template.
        "accubreath",
        "madsen",
        "fogarty",
        "sakata",
        "ventilator",
        "bag-valve",
        "keiretsu",
        "henry schein",
        "12,239,785",
        "zoll",
    ],
)
def test_template_contains_no_company_specific_content(term):
    assert term not in ds.render_markdown().lower()
    assert term not in TEMPLATE.read_text(encoding="utf-8").lower()


def test_grounding_rules_forbid_substitution():
    joined = " ".join(ds.GROUNDING_RULES).lower()
    assert "never fabricate" in joined
    assert "not stated" in joined
