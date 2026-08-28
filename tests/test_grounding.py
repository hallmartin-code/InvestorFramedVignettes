"""Grounding: the deck's silences must survive the whole pipeline as silences."""

from __future__ import annotations

import pytest

from app.analysis.analyzer import analyze
from app.analysis.schemas import document_schema, extraction_field_ids, merge_reply
from app.models.deck import Deck
from app.models.document import Document, coerce_payload
from tests.conftest import FakeLLM, default_reply


# ----------------------------------------------------------------------
# Schema shape - the API's grammar limits are load-bearing, not incidental.
# ----------------------------------------------------------------------
def _walk(node, predicate, hits=0):
    if isinstance(node, dict):
        if predicate(node):
            hits += 1
        for value in node.values():
            hits = _walk(value, predicate, hits)
    elif isinstance(node, list):
        for value in node:
            hits = _walk(value, predicate, hits)
    return hits


def test_schema_uses_no_union_types():
    """The grammar allows at most 16; nullable slots would blow straight past it."""
    schema = document_schema()
    unions = _walk(schema, lambda n: isinstance(n.get("type"), list) or "anyOf" in n)
    assert unions == 0


def test_schema_omits_constraints_the_api_rejects():
    schema = document_schema()
    for key in ("minimum", "maximum", "maxItems", "minItems"):
        assert _walk(schema, lambda n, k=key: k in n) == 0, f"{key} is not supported"


def test_schema_covers_every_document_field():
    schema = document_schema()
    slots = schema["properties"]["fields"]["properties"]
    assert set(slots) == set(extraction_field_ids())
    assert set(slots) <= set(Document.model_fields)


def test_schema_stays_small_enough_to_compile():
    import json

    assert len(json.dumps(document_schema())) < 15_000


# ----------------------------------------------------------------------
# Absence
# ----------------------------------------------------------------------
def test_empty_string_becomes_absent_not_a_value():
    merged = merge_reply({"fields": {"tam_usd": "", "problem": ""}, "evidence": []})
    doc = Document.model_validate(coerce_payload(merged))
    assert doc.tam_usd.value is None
    assert doc.tam_usd.known is False
    assert doc.problem.known is False


def test_absent_fields_have_no_confidence_and_no_citation():
    doc = Document.model_validate(coerce_payload(merge_reply({"fields": {}, "evidence": []})))
    for name, field in doc.fields().items():
        assert field.known is False
        assert field.confidence == 0.0
        assert field.source_slides == []


def test_currency_strings_are_parsed_to_numbers():
    merged = merge_reply({"fields": {"raise_amount_usd": "2000000"}, "evidence": []})
    doc = Document.model_validate(coerce_payload(merged))
    assert doc.raise_amount_usd.value == 2_000_000


@pytest.mark.parametrize(
    "text,expected",
    [("$4.5M", 4_500_000), ("2000000", 2_000_000), ("$350K", 350_000), ("1.2B", 1_200_000_000)],
)
def test_money_parsing_handles_deck_notation(text, expected):
    merged = merge_reply({"fields": {"raise_amount_usd": text}, "evidence": []})
    doc = Document.model_validate(coerce_payload(merged))
    assert doc.raise_amount_usd.value == expected


def test_blank_list_items_are_dropped():
    merged = merge_reply(
        {
            "fields": {
                "use_of_funds": ["Hardware", "", "  "],
                "team": [{"name": "A", "role": "CEO", "background": ""}, {"name": "", "role": "", "background": ""}],
            },
            "evidence": [],
        }
    )
    doc = Document.model_validate(coerce_payload(merged))
    assert doc.use_of_funds.value == ["Hardware"]
    assert len(doc.team.value) == 1


# ----------------------------------------------------------------------
# Post-validation against the actual deck
# ----------------------------------------------------------------------
def test_citations_outside_the_deck_are_dropped(deck: Deck, fake_llm: FakeLLM):
    """The canned reply cites slide 99; the deck has four slides."""
    document = analyze(deck, fake_llm)
    assert document.tam_usd.source_slides == []
    for field in document.fields().values():
        for slide in field.source_slides:
            assert deck.slide(slide) is not None


def test_an_uncited_value_cannot_be_high_confidence(deck: Deck):
    reply = default_reply()
    reply["evidence"] = [
        {"field": "problem", "confidence": 0.95, "source_slides": [], "note": ""}
    ]
    document = analyze(deck, FakeLLM(reply))
    assert document.problem.confidence < 0.60
    assert document.problem.note


def test_out_of_vocabulary_stage_is_discarded(deck: Deck):
    reply = default_reply()
    reply["fields"]["stage"] = "Pre-Revenue Angel"
    document = analyze(deck, FakeLLM(reply))
    assert document.stage.value is None
    assert "did not map" in (document.stage.note or "")


def test_item_caps_are_enforced_in_code(deck: Deck):
    reply = default_reply()
    reply["fields"]["key_strengths"] = [f"Strength {i}" for i in range(9)]
    document = analyze(deck, FakeLLM(reply))
    assert len(document.key_strengths.value) == 3


def test_company_name_falls_back_to_the_deck(deck: Deck):
    reply = default_reply()
    reply["fields"]["company_name"] = ""
    document = analyze(deck, FakeLLM(reply))
    assert document.company_name.value == "Testco"
    assert document.company_name.confidence < 0.60


def test_low_confidence_values_are_flagged_for_the_footer(deck: Deck, fake_llm: FakeLLM):
    document = analyze(deck, fake_llm)
    assert "stage" in document.flagged_fields()


def test_the_deck_text_and_pdf_both_reach_the_model(deck: Deck, fake_llm: FakeLLM, tmp_path):
    pdf = tmp_path / "Testco_deck.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    deck.source_path = str(pdf)
    analyze(deck, fake_llm, attach_source=True)
    assert "18% of shipments spoil" in fake_llm.prompts[0]
    assert fake_llm.attachments[0][0].path == pdf


def test_provenance_records_the_run(deck: Deck, fake_llm: FakeLLM):
    document = analyze(deck, fake_llm)
    assert document.provenance.source_page_count == 4
    assert document.provenance.input_tokens == 1000
    assert document.provenance.estimated_cost_usd > 0
