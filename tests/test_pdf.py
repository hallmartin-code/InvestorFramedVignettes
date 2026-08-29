"""Rendering: five vignettes, one page, inside the margins, nothing clipped."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from app.analysis.analyzer import analyze
from app.models.analysis import Analysis, CompanyProfile, EvidenceBullet, Provenance, Vignette
from app.models.deck import Deck
from app.output.layout import default_theme, wrap
from app.output.pdf_generator import (
    MARGIN_X,
    PAGE_H,
    PAGE_W,
    PARTS,
    SUBTITLE,
    LayoutOverflowError,
    _label_metrics,
    generate_pdf,
)
from tests.conftest import FakeLLM


def _vignette(number: int, archetype: str, words: int = 30, bullets: int = 3) -> Vignette:
    filler = "the deck states a measured and specific thing here " * 6
    return Vignette(
        number=number,
        archetype=archetype,
        dimension="business_model",
        investor_frame=" ".join(filler.split()[:20]),
        why_it_fits=" ".join(filler.split()[:words]),
        evidence=[
            EvidenceBullet(statement=f"A concrete deck fact number {i} with a figure", slides=[i + 1])
            for i in range(bullets)
        ],
        investment_logic=" ".join(filler.split()[:22]),
        key_question=" ".join(filler.split()[:14]) + "?",
        confidence="high",
        supporting_slides=[1, 2, 3],
        score=80.0,
    )


def _analysis(count: int = 5, **kwargs) -> Analysis:
    analysis = Analysis(
        profile=CompanyProfile(
            company_name="Testco",
            one_sentence_description="Cold chain telemetry for perishable freight.",
        ),
        vignettes=[
            _vignette(i + 1, f"Archetype Number {i + 1}", **kwargs) for i in range(count)
        ],
    )
    analysis.provenance = Provenance(
        source_filename="Testco_deck.pdf", source_page_count=12, model="fake"
    )
    return analysis


# ----------------------------------------------------------------------
def test_renders_exactly_one_page(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        assert pdf.page_count == 1


def test_page_is_us_letter_portrait(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        rect = pdf[0].rect
        assert (round(rect.width), round(rect.height)) == (PAGE_W, PAGE_H)


def test_nothing_is_drawn_outside_the_margins(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        for block in pdf[0].get_text("blocks"):
            x0, y0, x1, y1 = block[:4]
            assert x0 >= MARGIN_X - 2, block[4][:40]
            assert x1 <= PAGE_W - MARGIN_X + 2, block[4][:40]
            assert y1 <= PAGE_H - 2, block[4][:40]
            assert y0 >= 0


def test_all_five_archetypes_and_labels_appear(tmp_path: Path):
    analysis = _analysis()
    path = generate_pdf(analysis, tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        # Small caps are drawn letter-spaced, so compare with spaces stripped.
        text = pdf[0].get_text().replace(" ", "").upper()
    for vignette in analysis.vignettes:
        assert vignette.archetype.replace(" ", "").upper() in text
    for label, _, _ in PARTS:
        assert label.replace(" ", "").upper() in text


def test_header_and_footer_carry_the_contract_text(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        text = pdf[0].get_text()
    assert "Testco" in text
    assert SUBTITLE in text
    assert "Source: Company Pitch Deck" in text
    assert "Analysis based solely on information supplied" in text


def test_low_confidence_raises_a_footer_caveat(tmp_path: Path):
    analysis = _analysis()
    analysis.vignettes[0].confidence = "low"
    path = generate_pdf(analysis, tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        assert "rest on limited deck evidence" in pdf[0].get_text()


def test_no_caveat_when_every_frame_is_well_evidenced(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        assert "rest on limited deck evidence" not in pdf[0].get_text()


def test_slide_citations_are_printed(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        assert "Source: Slides" in pdf[0].get_text()


# ----------------------------------------------------------------------
# The label column
# ----------------------------------------------------------------------
def test_the_label_column_fits_the_widest_label():
    """A fixed column silently overran 'INVESTMENT LOGIC' into the body text."""
    from app.output.layout import caps_width

    theme = default_theme()
    size, width = _label_metrics(theme)
    for label, _, _ in PARTS:
        assert caps_width(label, theme.bold, size) <= width


def test_labels_never_overlap_the_body_column(tmp_path: Path):
    """The regression: a fixed label column ran 'INVESTMENT LOGIC' into the prose.

    Checked at span level - PyMuPDF groups a label and the body text beside it
    into one *block*, because they share a line, so a block bbox proves nothing.
    """
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    theme = default_theme()
    _, label_w = _label_metrics(theme)
    body_x = MARGIN_X + label_w

    wanted = {label.replace(" ", "").upper() for label, _, _ in PARTS}
    found = 0
    with pymupdf.open(path) as pdf:
        for block in pdf[0].get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span["text"].replace(" ", "").upper()
                    if text in wanted:
                        found += 1
                        assert span["bbox"][2] <= body_x + 1.0, span["text"]
    assert found >= len(PARTS), f"only {found} label spans located"


# ----------------------------------------------------------------------
# The fitting policy
# ----------------------------------------------------------------------
def test_overlong_content_still_fits_one_page(tmp_path: Path):
    analysis = _analysis(words=90, bullets=3)
    path = generate_pdf(analysis, tmp_path / "long.pdf")
    with pymupdf.open(path) as pdf:
        assert pdf.page_count == 1
        for block in pdf[0].get_text("blocks"):
            assert block[3] <= PAGE_H - 2


def test_body_text_never_shrinks_below_the_readable_floor():
    """The contract forbids shrinking type to force a fit."""
    theme = default_theme().scaled(0.4, 0.4)
    assert theme.body >= 7.5
    assert theme.evidence >= 7.5


def test_condensing_is_recorded_not_silent(tmp_path: Path):
    analysis = _analysis(words=110, bullets=3)
    generate_pdf(analysis, tmp_path / "recorded.pdf")
    assert analysis.provenance.truncations, "a trim or rescale must be reported"


def test_trimming_drops_the_third_bullet_before_touching_prose(tmp_path: Path):
    analysis = _analysis(words=120, bullets=3)
    generate_pdf(analysis, tmp_path / "trim.pdf")
    trims = " ".join(analysis.provenance.truncations)
    if "Condensed" in trims:
        assert "evidence bullet" in trims, "prose was cut before the spare bullet"


def test_an_empty_analysis_is_refused(tmp_path: Path):
    with pytest.raises(LayoutOverflowError, match="no vignettes"):
        generate_pdf(_analysis(count=0), tmp_path / "empty.pdf")


def test_wrapping_breaks_words_that_exceed_the_column():
    theme = default_theme()
    lines = wrap("A" * 400, theme.regular, theme.body, 100)
    assert len(lines) > 1
    assert all(line for line in lines)


def test_pdf_carries_document_metadata(tmp_path: Path):
    path = generate_pdf(_analysis(), tmp_path / "out.pdf")
    with pymupdf.open(path) as pdf:
        assert "Testco" in (pdf.metadata.get("title") or "")


def test_a_full_pipeline_analysis_renders(deck: Deck, fake_llm: FakeLLM, tmp_path: Path):
    """End to end with the fake model, so renderer and analyzer stay compatible."""
    analysis = analyze(deck, fake_llm)
    path = generate_pdf(analysis, tmp_path / "pipeline.pdf")
    with pymupdf.open(path) as pdf:
        assert pdf.page_count == 1
        assert "Testco" in pdf[0].get_text()
