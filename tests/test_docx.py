"""Rendering: the memo must match the shape of the reference document.

The reference is a five-vignette Word memo with a fixed paragraph sequence and
two tables per vignette. These tests assert that shape, because it is the part
a reader recognises - not the prose, which changes with every deck.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from docx import Document as DocxDocument

from app.analysis.analyzer import analyze
from app.models.analysis import (
    Analysis,
    CompanyProfile,
    EvidenceRow,
    Provenance,
    Vignette,
)
from app.models.deck import Deck
from app.output import document_structure as ds
from app.output.docx_generator import RenderError, generate_docx
from tests.conftest import FakeLLM

LABELS = [
    "Investment Thesis",
    "Deck-Cited Evidence",
    "Return Model",
    "Gating Milestone",
    "Red Flag",
    "Closing IC Question",
]


def _vignette(number: int, rows: int = 3) -> Vignette:
    return Vignette(
        number=number,
        archetype_title=f"The Named Frame {number}",
        archetype="Recurring Revenue Compounder",
        epigraph="Sell the sensor at cost; the monthly fee is the business.",
        investment_thesis="The deck describes a subscription shape. " * 6,
        deck_cited_evidence=[
            EvidenceRow(
                element=f"Element {i}",
                evidence=f"A deck fact with a figure, number {i}",
                slides=[i + 1],
            )
            for i in range(rows)
        ],
        return_model="Revenue recurs per container rather than per unit. " * 3,
        gating_milestone="Conversion of the signed pilots into paying contracts.",
        red_flag="Revenue is entirely prospective and no churn history is given.",
        closing_ic_question="What is renewal behaviour on the earliest pilot contract?",
        confidence="high",
        dimension="business_model",
        supporting_slides=[1, 2, 3],
        score=80.0,
    )


def _analysis(count: int = 5, rows: int = 3) -> Analysis:
    analysis = Analysis(
        profile=CompanyProfile(
            company_name="Testco",
            one_sentence_description="Cold chain telemetry for perishable freight.",
        ),
        vignettes=[_vignette(i + 1, rows) for i in range(count)],
    )
    analysis.provenance = Provenance(
        source_filename="Testco_deck.pdf", source_page_count=12, model="fake"
    )
    return analysis


def _paragraphs(path: Path):
    doc = DocxDocument(str(path))
    out = []
    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        bold = any(r.bold for r in p.runs if r.bold)
        size = next(iter({r.font.size.pt for r in p.runs if r.font.size}), None)
        out.append((size, bold, text))
    return out, doc


# ----------------------------------------------------------------------
def test_writes_a_readable_docx(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    assert path.exists()
    doc = DocxDocument(str(path))
    assert "Testco" in doc.core_properties.title


def test_title_line_matches_the_contract_pattern(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    expected = ds.DOCUMENT_TITLE_PATTERN.format(company="Testco")
    assert rows[0][2] == expected
    assert rows[0][0] == ds.TYPOGRAPHY["document_title_pt"]
    assert rows[0][1] is True


def test_each_vignette_is_marked_titled_and_epigraphed(tmp_path: Path):
    analysis = _analysis()
    path = generate_docx(analysis, tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    text = [r[2] for r in rows]

    for vignette in analysis.vignettes:
        assert f"VIGNETTE {vignette.number}" in text
        assert vignette.title in text
        # The renderer supplies the quotation marks.
        assert any(t.startswith('"') and vignette.epigraph in t for t in text)


def test_the_six_labels_appear_in_order_for_every_vignette(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    text = [r[2] for r in rows]

    seen = [t for t in text if t in LABELS]
    assert seen == LABELS * ds.VIGNETTE_COUNT


def test_two_tables_per_vignette(tmp_path: Path):
    """One evidence table and one red-flag callout, exactly as the reference."""
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    doc = DocxDocument(str(path))
    assert len(doc.tables) == ds.VIGNETTE_COUNT * 2


def test_the_evidence_table_has_the_contract_header_and_rows(tmp_path: Path):
    path = generate_docx(_analysis(rows=3), tmp_path / "memo.docx")
    doc = DocxDocument(str(path))
    table = doc.tables[0]
    assert [c.text.strip() for c in table.rows[0].cells] == list(ds.evidence_columns())
    assert len(table.rows) == 1 + 3


def test_slide_numbers_are_appended_to_evidence(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    doc = DocxDocument(str(path))
    body = " ".join(c.text for r in doc.tables[0].rows for c in r.cells)
    assert "Slide" in body


def test_the_red_flag_is_a_single_cell_callout(tmp_path: Path):
    analysis = _analysis()
    path = generate_docx(analysis, tmp_path / "memo.docx")
    doc = DocxDocument(str(path))
    callout = doc.tables[1]
    assert len(callout.rows) == 1 and len(callout.columns) == 1
    assert analysis.vignettes[0].red_flag in callout.rows[0].cells[0].text


def test_body_type_is_a_single_size(tmp_path: Path):
    """The reference distinguishes labels by weight, not size - keep that."""
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    body = ds.TYPOGRAPHY["body_pt"]
    for size, _, text in rows:
        if text in LABELS or text.startswith("VIGNETTE"):
            continue
        if size and size > 11.5:  # the document title
            continue
        assert size in (body, 8.0, 10.0), f"{text[:40]} is {size}pt"


def test_page_setup_matches_the_reference(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    section = DocxDocument(str(path)).sections[0]
    assert round(section.page_width.inches, 2) == ds.PAGE["width_in"]
    assert round(section.left_margin.inches, 2) == ds.PAGE["margin_left_in"]
    assert round(section.top_margin.inches, 2) == ds.PAGE["margin_top_in"]


def test_the_footer_carries_the_house_line(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    footer = DocxDocument(str(path)).sections[0].footer.paragraphs[0].text
    assert "TEN Capital Network" in footer
    assert "Compiled on" in footer


def test_low_confidence_raises_a_closing_caveat(tmp_path: Path):
    analysis = _analysis()
    analysis.vignettes[0].confidence = "low"
    path = generate_docx(analysis, tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    assert any("rest on limited deck evidence" in t for _, _, t in rows)


def test_no_caveat_when_every_frame_is_well_evidenced(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    assert not any("rest on limited deck evidence" in t for _, _, t in rows)


def test_the_source_note_names_the_deck(tmp_path: Path):
    path = generate_docx(_analysis(), tmp_path / "memo.docx")
    rows, _ = _paragraphs(path)
    joined = " ".join(t for _, _, t in rows)
    assert "Testco_deck.pdf" in joined
    assert "Analysis based solely on information supplied" in joined


def test_an_empty_analysis_is_refused(tmp_path: Path):
    with pytest.raises(RenderError, match="no vignettes"):
        generate_docx(_analysis(count=0), tmp_path / "empty.docx")


def test_a_vignette_with_no_evidence_still_renders(tmp_path: Path):
    analysis = _analysis(rows=0)
    path = generate_docx(analysis, tmp_path / "sparse.docx")
    doc = DocxDocument(str(path))
    # Header row only, and the document still holds together.
    assert len(doc.tables[0].rows) == 1
    assert len(doc.tables) == ds.VIGNETTE_COUNT * 2


def test_a_full_pipeline_analysis_renders(deck: Deck, fake_llm: FakeLLM, tmp_path: Path):
    """End to end with the fake model, so renderer and analyzer stay compatible."""
    analysis = analyze(deck, fake_llm)
    path = generate_docx(analysis, tmp_path / "pipeline.docx")
    doc = DocxDocument(str(path))
    assert len(doc.tables) == ds.VIGNETTE_COUNT * 2
    assert "Testco" in doc.paragraphs[0].text
