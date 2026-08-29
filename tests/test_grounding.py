"""Grounding: the deck's silences and its slide numbers must survive the pipeline.

The vignettes are interpretation by design. What must not drift is the evidence
under them - the slide citations, the archetype the selector chose, and the
refusal to present a thin frame as a confident one.
"""

from __future__ import annotations

import pytest

from app.analysis.analyzer import analyze
from app.analysis.archetype_library import DIMENSIONS, dimension_for
from app.analysis.archetype_selector import select
from app.analysis.llm_client import LLMError
from app.analysis.schemas import (
    archetypes_schema,
    facts_schema,
    union_count,
    vignettes_schema,
)
from app.models.analysis import ArchetypeCandidate
from app.models.deck import Deck
from app.output import document_structure as ds
from tests.conftest import (
    FakeLLM,
    archetypes_reply,
    facts_reply,
    vignettes_reply,
)


# ----------------------------------------------------------------------
# Schema shape - the API's grammar limits are load-bearing, not incidental
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "builder", [facts_schema, archetypes_schema, vignettes_schema], ids=lambda f: f.__name__
)
def test_schemas_use_no_union_types(builder):
    """The grammar allows at most 16; nullable fields would blow straight past it."""
    assert union_count(builder()) == 0


@pytest.mark.parametrize(
    "builder", [facts_schema, archetypes_schema, vignettes_schema], ids=lambda f: f.__name__
)
def test_schemas_omit_constraints_the_api_rejects(builder):
    import json

    text = json.dumps(builder())
    for key in ("minimum", "maximum", "maxItems", "minItems"):
        assert f'"{key}"' not in text, f"{key} is not supported by the schema grammar"


@pytest.mark.parametrize(
    "builder", [facts_schema, archetypes_schema, vignettes_schema], ids=lambda f: f.__name__
)
def test_schemas_stay_small_enough_to_compile(builder):
    import json

    assert len(json.dumps(builder())) < 12_000


# ----------------------------------------------------------------------
# Pass ordering
# ----------------------------------------------------------------------
def test_the_three_passes_run_in_order(deck: Deck, fake_llm: FakeLLM):
    """Facts before framing, framing before writing - the whole point of the split."""
    analyze(deck, fake_llm)
    assert fake_llm.labels == [
        "fact extraction",
        "archetype analysis",
        "vignette generation",
    ]


def test_only_the_facts_pass_attaches_the_pdf(deck: Deck, fake_llm: FakeLLM, tmp_path):
    """Re-attaching a large deck twice more would double the cost for nothing."""
    pdf = tmp_path / "Testco_deck.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    deck.source_path = str(pdf)
    analyze(deck, fake_llm, attach_source=True)
    assert len(fake_llm.attachments[0]) == 1
    assert fake_llm.attachments[1] == []
    assert fake_llm.attachments[2] == []


def test_the_selected_archetypes_reach_the_writing_pass(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    written_prompt = fake_llm.prompts[2]
    for vignette in analysis.vignettes:
        assert vignette.archetype in written_prompt


# ----------------------------------------------------------------------
# Citations
# ----------------------------------------------------------------------
def test_evidence_citing_a_missing_slide_is_dropped(deck: Deck, fake_llm: FakeLLM):
    """The canned facts reply cites slide 99; the deck has four slides."""
    analysis = analyze(deck, fake_llm)
    for item in analysis.profile.evidence:
        assert deck.slide(item.source_slide) is not None
    assert all(e.claim != "Phantom claim" for e in analysis.profile.evidence)


def test_every_printed_citation_points_at_a_real_slide(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    for vignette in analysis.vignettes:
        for slide in vignette.supporting_slides:
            assert deck.slide(slide) is not None
        for row in vignette.deck_cited_evidence:
            for slide in row.slides:
                assert deck.slide(slide) is not None


def test_a_vignette_with_no_citation_is_marked_low_confidence(deck: Deck):
    reply = vignettes_reply()
    for vignette in reply["vignettes"]:
        vignette["supporting_slides"] = []
        vignette["deck_cited_evidence"] = []
        vignette["confidence"] = "high"
    analysis = analyze(deck, FakeLLM(vignettes=reply))
    # The candidate's own slides are the fallback; where it also has none, low.
    for vignette in analysis.vignettes:
        if not vignette.supporting_slides:
            assert vignette.confidence == "low"


# ----------------------------------------------------------------------
# Selection
# ----------------------------------------------------------------------
def test_exactly_five_vignettes_are_produced(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    assert len(analysis.vignettes) == ds.VIGNETTE_COUNT


def test_the_five_are_materially_different(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    labels = [v.archetype.lower() for v in analysis.vignettes]
    assert len(set(labels)) == len(labels)
    assert len(set(analysis.dimensions_covered())) >= 3


def test_selection_prefers_coverage_over_raw_score():
    """Two business-model frames must not both win while a dimension goes unused."""
    def mk(name, dimension, evidence, slides):
        return ArchetypeCandidate(
            archetype=name,
            dimension=dimension,
            evidence_strength=evidence,
            investor_relevance=15,
            distinctiveness=10,
            business_model_fit=10,
            traction_validation_fit=6,
            strategic_insight=6,
            supporting_slides=slides,
        )

    chosen, _ = select(
        [
            mk("Razor-and-Blade Model", "business_model", 28, [8]),
            mk("Hardware Plus Recurring", "business_model", 27, [9]),
            mk("Regulatory-Moat Opportunity", "defensibility", 20, [14]),
            mk("Beachhead Expansion", "market", 18, [6]),
            mk("Distribution Advantage", "growth", 16, [20]),
            mk("Strategic Acquisition Candidate", "strategic", 14, [19]),
        ]
    )
    assert len(set(c.dimension for c in chosen)) == 5


def test_duplicate_frames_are_dropped():
    def mk(name, slides):
        return ArchetypeCandidate(
            archetype=name, dimension="business_model", evidence_strength=20,
            supporting_slides=slides,
        )

    chosen, notes = select([mk("Razor-and-Blade Model", [8]), mk("Razor and Blade MedTech", [8])])
    assert len(chosen) == 1
    assert any("duplicate" in n.lower() for n in notes)


def test_scores_are_clamped_to_their_weights(deck: Deck, fake_llm: FakeLLM):
    """The canned reply returns evidence_strength 44 against a weight of 30."""
    analysis = analyze(deck, fake_llm)
    for candidate in analysis.candidates:
        for name, weight, _ in ds.SCORING:
            assert getattr(candidate, name) <= weight


def test_candidate_slides_outside_the_deck_are_dropped(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    for candidate in analysis.candidates:
        for slide in candidate.supporting_slides:
            assert deck.slide(slide) is not None


def test_no_candidates_is_a_clear_error(deck: Deck):
    empty = FakeLLM(archetypes={"candidates": [], "coverage_note": ""})
    with pytest.raises(LLMError, match="No archetype was supportable"):
        analyze(deck, empty)


# ----------------------------------------------------------------------
# The writer may not overrule the selector
# ----------------------------------------------------------------------
def test_the_underlying_archetype_is_always_the_selected_one(deck: Deck):
    """The writer names the frame evocatively; it may not swap the frame itself."""
    reply = vignettes_reply()
    reply["vignettes"][0]["archetype_title"] = "A Vivid Title Of Its Own Choosing"
    analysis = analyze(deck, FakeLLM(vignettes=reply))

    selected = {c.archetype for c in analysis.candidates if c.selected}
    for vignette in analysis.vignettes:
        assert vignette.archetype in selected
    # The evocative title is what prints, and it survives.
    assert analysis.vignettes[0].title == "A Vivid Title Of Its Own Choosing"


def test_a_missing_title_falls_back_to_the_archetype(deck: Deck):
    reply = vignettes_reply()
    for vignette in reply["vignettes"]:
        vignette["archetype_title"] = ""
    analysis = analyze(deck, FakeLLM(vignettes=reply))
    for vignette in analysis.vignettes:
        assert vignette.title == vignette.archetype
        assert vignette.title


def test_a_missing_vignette_still_yields_a_card(deck: Deck):
    reply = vignettes_reply()
    reply["vignettes"] = reply["vignettes"][:2]
    analysis = analyze(deck, FakeLLM(vignettes=reply))
    assert len(analysis.vignettes) == ds.VIGNETTE_COUNT
    assert analysis.vignettes[4].title  # the label survives even with no prose


def test_promotional_language_is_flagged(deck: Deck):
    reply = vignettes_reply()
    reply["vignettes"][0]["investment_thesis"] = "A revolutionary and dominant position."
    analysis = analyze(deck, FakeLLM(vignettes=reply))
    assert any("promotional" in note for note in analysis.validation_notes)


# ----------------------------------------------------------------------
# Dimension classification
# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "label,expected",
    [
        ("Razor-and-Blade Model", "business_model"),
        ("Regulatory-Moat Opportunity", "defensibility"),
        ("Razor-and-Blade MedTech", "business_model"),  # coined, keyword-classified
        ("Reimbursement Catalyst", "strategic"),
    ],
)
def test_dimension_resolution(label, expected):
    assert dimension_for(label) == expected


def test_declared_dimension_is_honoured_for_a_coined_label():
    assert dimension_for("Some Novel Frame", "growth") == "growth"
    assert dimension_for("Some Novel Frame", "nonsense") == "other"


def test_every_library_dimension_is_valid():
    from app.analysis.archetype_library import LIBRARY

    for archetype in LIBRARY:
        assert archetype.dimension in DIMENSIONS


# ----------------------------------------------------------------------
# Provenance
# ----------------------------------------------------------------------
def test_provenance_sums_all_three_passes(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    assert analysis.provenance.input_tokens == 3000  # 3 passes x 1000
    assert analysis.provenance.output_tokens == 600
    assert analysis.provenance.estimated_cost_usd > 0
    assert analysis.provenance.source_page_count == 4


def test_the_profile_keeps_the_decks_silences(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    # The canned facts leave these empty; they must not be filled in.
    assert analysis.profile.regulatory == []
    assert analysis.profile.ip == []
    assert analysis.profile.technology == ""
    assert "regulatory" in analysis.profile.for_prompt()["_absent_from_deck"]


# ----------------------------------------------------------------------
# The eight parts
# ----------------------------------------------------------------------
def test_every_vignette_has_all_eight_parts(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    for vignette in analysis.vignettes:
        assert vignette.title
        assert vignette.epigraph
        assert vignette.investment_thesis
        assert vignette.deck_cited_evidence
        assert vignette.return_model
        assert vignette.gating_milestone
        assert vignette.red_flag
        assert vignette.closing_ic_question


def test_the_evidence_table_rows_carry_element_and_evidence(deck: Deck, fake_llm: FakeLLM):
    analysis = analyze(deck, fake_llm)
    for vignette in analysis.vignettes:
        for row in vignette.deck_cited_evidence:
            assert row.element.strip()
            assert row.evidence.strip()
