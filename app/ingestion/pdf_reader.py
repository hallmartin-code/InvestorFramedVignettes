"""PDF ingestion.

PyMuPDF does the page text and the drawing/annotation labels; pdfplumber is
used only for table extraction, which it does noticeably better. A page that
PyMuPDF reads as empty is left empty rather than guessed at - an image-only
deck is a fact the pipeline needs to know, not a problem to paper over.
"""

from __future__ import annotations

from pathlib import Path
from typing import List

from app.ingestion.errors import CorruptDeckError, EncryptedDeckError
from app.models.deck import Deck, Slide, Table
from app.utils.logging import get_logger
from app.utils.text import looks_like_bullet, split_lines, squash, strip_bullet_prefix

log = get_logger("pdf")

# Text shorter than this on a page is treated as decoration, not content.
MIN_TITLE_CHARS = 2
MAX_TITLE_CHARS = 120


def read_pdf(path: Path) -> Deck:
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - dependency missing
        raise CorruptDeckError("PyMuPDF is not installed. Run: pip install PyMuPDF") from exc

    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - PyMuPDF raises many types
        raise CorruptDeckError(f"Could not open '{path.name}' as a PDF: {exc}") from exc

    with doc:
        if doc.needs_pass:
            raise EncryptedDeckError(
                f"'{path.name}' is password-protected. Supply an unlocked copy of the deck."
            )
        pages = [_read_page(doc, index) for index in range(doc.page_count)]
        metadata = dict(doc.metadata or {})

    tables_by_page = _read_tables(path, len(pages))
    for slide in pages:
        slide.tables = tables_by_page.get(slide.slide_number, [])

    deck = Deck(
        source_path=str(path),
        source_format="pdf",
        slides=pages,
        metadata={k: v for k, v in metadata.items() if v},
    )
    log.debug("pdf: %s pages, %s with text", deck.slide_count, deck.text_slide_count)
    return deck


def _read_page(doc, index: int) -> Slide:
    page = doc[index]
    try:
        raw = page.get_text("text") or ""
    except Exception as exc:  # noqa: BLE001
        log.warning("page %s text extraction failed: %s", index + 1, exc)
        raw = ""

    lines = split_lines(raw)
    title = _guess_title(doc, page, lines)
    bullets = [strip_bullet_prefix(ln) for ln in lines if looks_like_bullet(ln)]
    body_lines = [ln for ln in lines if not looks_like_bullet(ln) and ln != title]

    return Slide(
        slide_number=index + 1,
        title=title,
        body_text="\n".join(body_lines),
        bullets=[b for b in bullets if b],
        chart_labels=_chart_labels(page, lines),
    )


def _guess_title(doc, page, lines: List[str]) -> str:
    """The largest-font line in the top third of the page, else the first line."""
    try:
        blocks = page.get_text("dict").get("blocks", [])
    except Exception:  # noqa: BLE001 # pragma: no cover
        blocks = []

    best_text, best_size = "", 0.0
    cutoff = page.rect.height / 3 if page.rect.height else 0
    for block in blocks:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = squash(span.get("text", ""))
                size = float(span.get("size", 0))
                top = span.get("bbox", [0, 0, 0, 0])[1]
                if not text or len(text) < MIN_TITLE_CHARS or len(text) > MAX_TITLE_CHARS:
                    continue
                if cutoff and top > cutoff:
                    continue
                if size > best_size:
                    best_text, best_size = text, size
    if best_text:
        return best_text
    return lines[0][:MAX_TITLE_CHARS] if lines else ""


def _chart_labels(page, lines: List[str]) -> List[str]:
    """Short standalone strings near drawings - axis ticks, legend entries.

    These are the only chart signal a text layer offers. They are kept
    separately so the model can see them without mistaking them for prose.
    """
    try:
        drawings = page.get_drawings()
    except Exception:  # noqa: BLE001 # pragma: no cover
        return []
    if len(drawings) < 8:  # a page with almost no vector art has no chart
        return []
    labels = [ln for ln in lines if 0 < len(ln) <= 24 and any(c.isalnum() for c in ln)]
    # De-duplicate while preserving order.
    seen, out = set(), []
    for label in labels:
        if label.lower() not in seen:
            seen.add(label.lower())
            out.append(label)
    return out[:20]


def _read_tables(path: Path, page_count: int) -> dict:
    """Tables per page. Failures here are non-fatal - text still carries most decks."""
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover
        return {}

    out: dict = {}
    try:
        with pdfplumber.open(path) as pdf:
            for index, page in enumerate(pdf.pages):
                if index >= page_count:
                    break
                try:
                    found = page.extract_tables() or []
                except Exception as exc:  # noqa: BLE001
                    log.debug("table extraction failed on page %s: %s", index + 1, exc)
                    continue
                tables = []
                for raw in found:
                    rows = [[squash(cell or "") for cell in row] for row in raw if row]
                    rows = [r for r in rows if any(r)]
                    if len(rows) >= 2:
                        tables.append(Table(rows=rows))
                if tables:
                    out[index + 1] = tables
    except Exception as exc:  # noqa: BLE001
        log.debug("pdfplumber could not read tables: %s", exc)
    return out
