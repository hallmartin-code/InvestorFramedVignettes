"""The document structure contract must stay company-neutral and self-consistent."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analysis.archetype_library import DIMENSIONS
from app.output import document_structure as ds

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "DOCUMENT_STRUCTURE.md"


def test_template_is_in_sync_with_the_module():
    """The checked-in template must match what the module renders today."""
    assert TEMPLATE.exists(), "run: python -m app.output.document_structure"
    assert TEMPLATE.read_text(encoding="utf-8") == ds.render_markdown()


def test_the_document_asks_for_exactly_five_vignettes():
    assert ds.VIGNETTE_COUNT == 5
    assert "5" in ds.render_markdown()


def test_every_field_declares_a_valid_kind():
    for field in ds.all_fields():
        assert field.kind in ds.KINDS, f"{field.id} has unknown kind {field.kind}"


def test_field_ids_are_unique_within_a_section():
    for section in ds.SECTIONS:
        ids = [f.id for f in section.fields]
        assert len(ids) == len(set(ids)), section.id


def test_the_six_parts_of_a_vignette_are_all_present():
    """The brief fixes these; losing one silently would gut the document."""
    required = {
        "archetype",
        "investor_frame",
        "why_it_fits",
        "evidence",
        "investment_logic",
        "key_question",
    }
    assert required <= {f.id for f in ds.vignette_fields()}


def test_every_prose_part_is_word_budgeted():
    """Five vignettes only fit one page because each part has a ceiling."""
    budget = ds.word_budget()
    for field_id in ("investor_frame", "why_it_fits", "investment_logic", "key_question"):
        low, high = budget[field_id]
        assert low and high and low < high


def test_word_budgets_sum_to_a_one_page_document():
    """90-130 words per vignette, five of them - the brief's target."""
    budget = ds.word_budget()
    prose = ("investor_frame", "why_it_fits", "investment_logic", "key_question")
    low = sum(budget[f][0] for f in prose)
    high = sum(budget[f][1] for f in prose)
    evidence_high = 3 * budget["evidence"][1]
    assert 60 <= low
    assert high + evidence_high <= 200, "a vignette this long will not fit five to a page"


def test_placeholders_describe_the_slot_rather_than_giving_an_example():
    chrome = {"document_subtitle", "source_line", "disclaimer", "confidence_caveat"}
    for field in ds.all_fields():
        if field.id in chrome:
            continue
        assert field.placeholder.lstrip().startswith("["), (
            f"{field.id} placeholder looks like real content, not a slot description"
        )


def test_object_lists_declare_an_item_shape():
    for field in ds.all_fields():
        if field.kind == "list_object":
            assert field.item_fields, f"{field.id} is a list_object with no item_fields"


def test_enum_fields_declare_their_vocabulary():
    for field in ds.all_fields():
        if field.kind == "enum":
            assert field.allowed_values, f"{field.id} is an enum with no allowed values"


def test_the_dimension_vocabulary_matches_the_library():
    dimension = next(f for f in ds.vignette_fields() if f.id == "dimension")
    assert tuple(dimension.allowed_values) == tuple(DIMENSIONS)


def test_scoring_components_sum_to_one_hundred():
    assert sum(weight for _, weight, _ in ds.SCORING) == 100


def test_selection_covers_every_dimension():
    assert set(ds.SELECTION["dimensions"]) == set(DIMENSIONS)


def test_sections_cover_every_region():
    regions = {s.region for s in ds.SECTIONS}
    assert regions == {"header", "vignette", "footer"}


# ----------------------------------------------------------------------
# Grounding is part of the contract, not an implementation detail
# ----------------------------------------------------------------------
def test_grounding_rules_forbid_invention():
    joined = " ".join(ds.GROUNDING_RULES).lower()
    assert "never fabricate" in joined
    assert "traceable" in joined
    assert "assumption" in joined


def test_the_four_classifications_are_defined():
    names = {name for name, _ in ds.CLASSIFICATION}
    assert names == {"FACT", "CALCULATION", "INTERPRETATION", "UNKNOWN"}


def test_hedging_language_is_supplied():
    assert any("deck" in phrase.lower() for phrase in ds.HEDGE_PHRASES)
    assert any("validated" in phrase.lower() for phrase in ds.HEDGE_PHRASES)


def test_promotional_vocabulary_is_barred():
    for term in ("revolutionary", "game-changing", "guaranteed", "dominant"):
        assert term in ds.BANNED_LANGUAGE


@pytest.mark.parametrize(
    "term",
    [
        # Terms from the specimen deck used during development. If any reappear,
        # company data has leaked into the contract.
        "accubreath",
        "madsen",
        "ventilator",
        "bag-valve",
        "keiretsu",
        "12,239,785",
        "zoll",
        "northwind",
    ],
)
def test_template_contains_no_company_specific_content(term):
    assert term not in ds.render_markdown().lower()
    assert term not in TEMPLATE.read_text(encoding="utf-8").lower()
