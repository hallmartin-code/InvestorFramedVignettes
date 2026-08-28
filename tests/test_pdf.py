"""Rendering: one page, inside the margins, readable, and honest about blanks."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from app.analysis.analyzer import analyze
from app.models.deck import Deck
from app.models.document import Document, coerce_payload
from app.output.layout import default_theme, wrap
from app.output.pdf_generator import (
    MARGIN_BOTTOM,
    MARGIN_X,
    NOT_STATED,
    PAGE_H,
    PAGE_W,
    generate_pdf,
    money,
)
from app.analysis.schemas import merge_reply
from tests.conftest import FakeLLM, default_reply


def _render(document: Document, tmp_path: Path, name: str = "out.pdf") -> Path:
    return generate_pdf(document, tmp_path / name)


def _document(reply=None) -> Document:
    return Document.model_validate(coerce_payload(merge_reply(reply or default_reply())))


# ----------------------------------------------------------------------
@pytest.mark.parametrize(
    "value,expected",
    [
        (2_000_000, "$2M"),
        (350_000, "$350K"),
        (3_500_000_000, "$3.5B"),
        (1_750_000_000, "$1.8B"),
        (None, NOT_STATED),
        (900, "$900"),
    ],
)
def test_money_formatting(value, expected):
    assert money(value) == expected


def test_renders_exactly_one_page(tmp_path: Path):
    path = _render(_document(), tmp_path)
    with pymupdf.open(path) as pdf:
        assert pdf.page_count == 1


def test_page_is_us_letter_portrait(tmp_path: Path):
    path = _render(_document(), tmp_path)
    with pymupdf.open(path) as pdf:
        rect = pdf[0].rect
        assert (round(rect.width), round(rect.height)) == (PAGE_W, PAGE_H)


def test_nothing_is_drawn_outside_the_margins(tmp_path: Path):
    path = _render(_document(), tmp_path)
    with pymupdf.open(path) as pdf:
        for block in pdf[0].get_text("blocks"):
            x0, y0, x1, y1 = block[:4]
            assert x0 >= MARGIN_X - 2, block[4][:40]
            assert x1 <= PAGE_W - MARGIN_X + 2, block[4][:40]
            assert y1 <= PAGE_H - 2, block[4][:40]
            assert y0 >= 0


def test_absent_fields_print_not_stated_rather_than_a_guess(tmp_path: Path):
    """A deck that supplies almost nothing must yield a page that says so."""
    document = _document({"fields": {"company_name": "Sparse Co"}, "evidence": []})
    path = _render(document, tmp_path, "sparse.pdf")
    with pymupdf.open(path) as pdf:
        text = pdf[0].get_text()
    assert "Sparse Co" in text
    assert text.count(NOT_STATED) >= 5


def test_the_analysis_band_is_labelled_as_generated(tmp_path: Path):
    path = _render(_document(), tmp_path)
    with pymupdf.open(path) as pdf:
        text = pdf[0].get_text().upper()
    assert "AI-GENERATED" in text
    assert "STRENGTHS" in text and "RISKS" in text


def test_low_confidence_fields_raise_a_footer_caveat(tmp_path: Path, deck: Deck):
    document = analyze(deck, FakeLLM())
    path = _render(document, tmp_path, "caveat.pdf")
    with pymupdf.open(path) as pdf:
        text = pdf[0].get_text()
    assert "below 60% confidence" in text


def test_no_caveat_when_everything_is_well_evidenced(tmp_path: Path):
    reply = default_reply()
    for record in reply["evidence"]:
        record["confidence"] = 0.9
    document = _document(reply)
    path = _render(document, tmp_path, "clean.pdf")
    with pymupdf.open(path) as pdf:
        assert "below 60% confidence" not in pdf[0].get_text()


# ----------------------------------------------------------------------
# The fitting policy
# ----------------------------------------------------------------------
def _overlong_reply():
    reply = default_reply()
    filler = ("The deck states a great deal about this topic in considerable detail. " * 12).strip()
    for key in ("problem", "solution", "business_model", "go_to_market", "market_note",
                "differentiation"):
        reply["fields"][key] = filler
    reply["fields"]["use_of_funds"] = [f"Workstream number {i} with a long description" for i in range(8)]
    reply["fields"]["team"] = [
        {"name": f"Person {i}", "role": "Senior Vice President of Something", "background": "Twenty years of relevant experience"}
        for i in range(6)
    ]
    reply["fields"]["traction_metrics"] = [
        {"label": f"Metric {i}", "value": "A considerably long traction statement with detail", "period": "2026", "source_slide": 2}
        for i in range(8)
    ]
    reply["fields"]["key_strengths"] = ["A rather long strength statement that runs on" for _ in range(3)]
    reply["fields"]["key_risks"] = ["A rather long risk statement that also runs on" for _ in range(3)]
    reply["fields"]["missing_information"] = ["A rather long diligence request that runs on" for _ in range(3)]
    return reply


def test_overlong_content_still_fits_one_page(tmp_path: Path):
    path = _render(_document(_overlong_reply()), tmp_path, "long.pdf")
    with pymupdf.open(path) as pdf:
        assert pdf.page_count == 1
        for block in pdf[0].get_text("blocks"):
            assert block[3] <= PAGE_H - 2


def test_body_text_never_shrinks_below_the_readable_floor(tmp_path: Path):
    """Section 12 of the brief: do not shrink type to force a fit."""
    document = _document(_overlong_reply())
    _render(document, tmp_path, "floor.pdf")
    theme = default_theme().scaled(0.5, 0.5)
    assert theme.body >= 7.5
    assert theme.listing >= 7.5


def test_condensing_is_recorded_not_silent(tmp_path: Path):
    document = _document(_overlong_reply())
    _render(document, tmp_path, "recorded.pdf")
    assert document.provenance.truncations, "a trim or rescale must be reported"


def test_wrapping_breaks_words_that_exceed_the_column(tmp_path: Path):
    theme = default_theme()
    lines = wrap("A" * 400, theme.regular, theme.body, 100)
    assert len(lines) > 1
    assert all(line for line in lines)


def test_pdf_carries_document_metadata(tmp_path: Path):
    path = _render(_document(), tmp_path)
    with pymupdf.open(path) as pdf:
        assert "Testco" in (pdf.metadata.get("title") or "")
