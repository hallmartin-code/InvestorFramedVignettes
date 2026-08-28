"""Ingestion: both formats normalise to the same shape, and bad input fails clearly."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.ingestion import load_deck
from app.ingestion.errors import (
    CorruptDeckError,
    EmptyDeckError,
    IngestionError,
    UnsupportedFormatError,
)


def test_reads_a_pdf(sample_pdf: Path):
    deck = load_deck(sample_pdf)
    assert deck.source_format == "pdf"
    assert deck.slide_count == 3
    assert deck.text_slide_count == 3
    assert deck.slides[0].slide_number == 1
    assert "Testco" in deck.slides[0].to_text()


def test_reads_a_pptx(sample_pptx: Path):
    deck = load_deck(sample_pptx)
    assert deck.source_format == "pptx"
    assert deck.slide_count == 2
    assert deck.slides[0].title == "Testco"
    assert "Notes for Testco" in deck.slides[0].notes


def test_pdf_titles_come_from_the_largest_top_of_page_text(sample_pdf: Path):
    deck = load_deck(sample_pdf)
    assert deck.slides[1].title == "Problem"


def test_numeric_tokens_are_indexed_per_slide(sample_pdf: Path):
    deck = load_deck(sample_pdf)
    metrics = " ".join(deck.slides[1].metrics)
    assert "18%" in metrics


def test_slide_lookup_is_one_based(sample_pdf: Path):
    deck = load_deck(sample_pdf)
    assert deck.slide(1) is not None
    assert deck.slide(0) is None
    assert deck.slide(99) is None


def test_missing_file():
    with pytest.raises(IngestionError, match="File not found"):
        load_deck("no_such_deck.pdf")


def test_unsupported_suffix(tmp_path: Path):
    path = tmp_path / "notes.txt"
    path.write_text("hello", encoding="utf-8")
    with pytest.raises(UnsupportedFormatError, match="Unsupported file type"):
        load_deck(path)


def test_empty_file(tmp_path: Path):
    path = tmp_path / "empty.pdf"
    path.write_bytes(b"")
    with pytest.raises(CorruptDeckError, match="empty"):
        load_deck(path)


def test_corrupt_pdf(tmp_path: Path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"%PDF-1.4 this is not actually a pdf")
    with pytest.raises(CorruptDeckError):
        load_deck(path)


def test_corrupt_pptx(tmp_path: Path):
    path = tmp_path / "broken.pptx"
    path.write_bytes(b"not a zip archive")
    with pytest.raises(CorruptDeckError, match="readable PowerPoint"):
        load_deck(path)


def test_image_only_pdf_is_rejected_rather_than_guessed(tmp_path: Path):
    """A deck with no text layer must fail loudly, not silently analyse nothing."""
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path / "images_only.pdf"
    canvas = Canvas(str(path), pagesize=(612, 792))
    canvas.rect(100, 100, 200, 200, fill=1)
    canvas.showPage()
    canvas.save()
    with pytest.raises(EmptyDeckError, match="No extractable text"):
        load_deck(path)


def test_legacy_ppt_without_libreoffice_explains_itself(tmp_path: Path, monkeypatch):
    import app.ingestion.pptx_reader as reader

    monkeypatch.setattr(reader.shutil, "which", lambda _: None)
    path = tmp_path / "old.ppt"
    path.write_bytes(b"\xd0\xcf\x11\xe0legacy")
    with pytest.raises(UnsupportedFormatError, match="Save it as .pptx"):
        load_deck(path)


def test_company_name_guess_ignores_taglines(tmp_path: Path):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path / "Acme Corp Deck V2.1 (3).pdf"
    canvas = Canvas(str(path), pagesize=(612, 792))
    canvas.setFont("Helvetica-Bold", 28)
    canvas.drawString(72, 700, "Faster, Safer, Better: A Tagline")
    canvas.setFont("Helvetica", 12)
    canvas.drawString(72, 660, "Some body text on the cover slide")
    canvas.showPage()
    canvas.save()
    deck = load_deck(path)
    assert ":" not in deck.company
    assert "Acme" in deck.company
