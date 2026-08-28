"""Front door for ingestion: dispatch by format, enrich, then sanity-check.

Enrichment is deliberately shallow - pulling out numeric tokens per slide and
guessing the company name. Everything interpretive happens later, with the
model, against evidence.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from app.config import SUPPORTED_SUFFIXES
from app.ingestion.errors import (
    CorruptDeckError,
    EmptyDeckError,
    IngestionError,
    UnsupportedFormatError,
)
from app.ingestion.pdf_reader import read_pdf
from app.ingestion.pptx_reader import read_pptx
from app.models.deck import Deck, Slide
from app.utils.logging import get_logger
from app.utils.text import extract_numbers, squash

log = get_logger("parser")

# Below this, the deck is image-only and text analysis alone is not defensible.
MIN_USEFUL_CHARS = 400
MIN_TEXT_SLIDES = 3

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(inc|llc|ltd|corp|corporation|co|plc|gmbh|ab|bv|sa|pbc|limited)\b\.?$", re.IGNORECASE
)
# Generic titles that carry no company identity. The placeholders matter as
# much as the section names: exporters routinely stamp "untitled" or the
# template name into the document metadata.
_NOISE_TITLES = {
    "pitch deck",
    "confidential",
    "investor presentation",
    "company overview",
    "executive summary",
    "disclaimer",
    "agenda",
    "overview",
    "untitled",
    "untitled document",
    "untitled presentation",
    "presentation",
    "powerpoint presentation",
    "document",
    "slide",
    "microsoft word",
    "microsoft powerpoint",
    "no title",
    "none",
    "unspecified",
    "anonymous",
    "unknown",
    "n/a",
}


def load_deck(path: str | Path) -> Deck:
    """Read a deck from disk into the normalised representation."""
    path = Path(path)

    if not path.exists():
        raise IngestionError(f"File not found: {path}")
    if path.is_dir():
        raise IngestionError(f"'{path}' is a directory, not a pitch deck file.")
    if path.stat().st_size == 0:
        raise CorruptDeckError(f"'{path.name}' is empty (0 bytes).")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise UnsupportedFormatError(
            f"Unsupported file type '{suffix or path.name}'. "
            f"Supported formats: {', '.join(SUPPORTED_SUFFIXES)}."
        )

    deck = read_pdf(path) if suffix == ".pdf" else read_pptx(path)

    _enrich(deck)
    deck.company = _guess_company(deck, path)
    _check_usable(deck, path)
    return deck


# ----------------------------------------------------------------------
# Enrichment
# ----------------------------------------------------------------------
def _enrich(deck: Deck) -> None:
    for slide in deck.slides:
        slide.metrics = _slide_metrics(slide)


def _slide_metrics(slide: Slide) -> List[str]:
    """Numeric tokens on the slide, de-duplicated, order preserved."""
    haystack = " ".join(
        [slide.title, slide.body_text, " ".join(slide.bullets), " ".join(slide.chart_labels)]
        + [t.to_text() for t in slide.tables]
    )
    seen, out = set(), []
    for token in extract_numbers(haystack):
        key = token.lower()
        if key not in seen:
            seen.add(key)
            out.append(token)
    return out[:40]


# ----------------------------------------------------------------------
# Company name
# ----------------------------------------------------------------------
def _guess_company(deck: Deck, path: Path) -> str:
    """Best-effort name from document metadata, the cover slide, then filename.

    A wrong guess here is cheap: the LLM extraction pass re-derives the name
    from the deck body and overrides this.
    """
    for key in ("title", "subject"):
        candidate = _clean_name(deck.metadata.get(key, ""))
        if candidate:
            return candidate

    for slide in deck.slides[:2]:
        candidate = _clean_name(slide.title)
        if candidate:
            return candidate
        first_line = next(iter(slide.body_text.splitlines()), "")
        candidate = _clean_name(first_line)
        if candidate:
            return candidate

    return _clean_name(path.stem) or path.stem


def _clean_name(raw: str) -> Optional[str]:
    text = squash(raw)
    if not text:
        return None
    # A colon or a comma list is a tagline ("Faster, Safer, Better"), not a name.
    if ":" in text or "," in text:
        return None
    # Strip common deck-filename noise: versions, dates, "deck", "final".
    text = re.sub(
        r"\b(pitch\s*)?deck\b|\bv?\d+(\.\d+)*\b|\bfinal\b|\bcopy\b|\(\d+\)|_+|\s-\s.*$"
        r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = squash(text.replace("|", " ").strip(" -–—:,"))
    if not text or len(text) > 60:
        return None
    if text.lower().strip(". ") in _NOISE_TITLES:
        return None
    if not re.search(r"[A-Za-z]", text):
        return None
    words = text.split()
    if len(words) > 5:
        return None
    if _LEGAL_SUFFIX_RE.search(text):
        return text
    return text


# ----------------------------------------------------------------------
# Usability gate
# ----------------------------------------------------------------------
def _check_usable(deck: Deck, path: Path) -> None:
    if deck.slide_count == 0:
        raise EmptyDeckError(f"'{path.name}' contains no slides or pages.")

    if deck.text_slide_count == 0:
        raise EmptyDeckError(
            f"No extractable text was found in '{path.name}'. The deck is likely a set of "
            "images or scans. Export a text-based PDF, or supply the .pptx source."
        )

    if deck.total_characters < MIN_USEFUL_CHARS or deck.text_slide_count < MIN_TEXT_SLIDES:
        log.warning(
            "Sparse deck: %s of %s slides carry text (%s characters). Analysis will be "
            "correspondingly limited and the one-pager will say so.",
            deck.text_slide_count,
            deck.slide_count,
            deck.total_characters,
        )
