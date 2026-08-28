"""PowerPoint ingestion.

python-pptx reads the modern XML format (.pptx) only. Legacy binary .ppt is
converted first via LibreOffice when it is on PATH; without it the user gets a
clear instruction rather than a parse error.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from app.ingestion.errors import CorruptDeckError, UnsupportedFormatError
from app.models.deck import Deck, Slide, Table
from app.utils.logging import get_logger
from app.utils.text import looks_like_bullet, squash, strip_bullet_prefix

log = get_logger("pptx")

CONVERT_TIMEOUT = 180


def read_pptx(path: Path) -> Deck:
    source = path
    converted: Optional[Path] = None
    if path.suffix.lower() == ".ppt":
        converted = _convert_legacy_ppt(path)
        source = converted

    try:
        from pptx import Presentation
        from pptx.exc import PackageNotFoundError
    except ImportError as exc:  # pragma: no cover
        raise CorruptDeckError("python-pptx is not installed. Run: pip install python-pptx") from exc

    try:
        presentation = Presentation(str(source))
    except PackageNotFoundError as exc:
        raise CorruptDeckError(
            f"'{path.name}' is not a readable PowerPoint package. It may be corrupted, "
            "password-protected, or actually a different file type."
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise CorruptDeckError(f"Could not open '{path.name}': {exc}") from exc

    slides = [_read_slide(slide, index + 1) for index, slide in enumerate(presentation.slides)]

    if converted is not None:
        shutil.rmtree(converted.parent, ignore_errors=True)

    core = presentation.core_properties
    metadata = {
        key: value
        for key, value in (("title", core.title), ("author", core.author), ("subject", core.subject))
        if value
    }

    deck = Deck(
        source_path=str(path),
        source_format=path.suffix.lower().lstrip("."),
        slides=slides,
        metadata=metadata,
    )
    log.debug("pptx: %s slides, %s with text", deck.slide_count, deck.text_slide_count)
    return deck


def _convert_legacy_ppt(path: Path) -> Path:
    """Convert .ppt to .pptx with LibreOffice, or explain why we cannot."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise UnsupportedFormatError(
            f"'{path.name}' is the legacy binary PowerPoint format (.ppt), which cannot be "
            "read directly. Save it as .pptx or .pdf and try again. (Installing LibreOffice "
            "would also let this tool convert it automatically.)"
        )

    workdir = Path(tempfile.mkdtemp(prefix="vignettes_ppt_"))
    try:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pptx", "--outdir", str(workdir), str(path)],
            check=True,
            capture_output=True,
            timeout=CONVERT_TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        raise CorruptDeckError(f"Converting '{path.name}' timed out after {CONVERT_TIMEOUT}s.") from exc
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(workdir, ignore_errors=True)
        detail = (exc.stderr or b"").decode("utf-8", "replace").strip()
        raise CorruptDeckError(f"LibreOffice could not convert '{path.name}'. {detail}") from exc

    produced = next(iter(workdir.glob("*.pptx")), None)
    if produced is None:
        shutil.rmtree(workdir, ignore_errors=True)
        raise CorruptDeckError(f"LibreOffice produced no output for '{path.name}'.")
    log.debug("converted %s -> %s", path.name, produced.name)
    return produced


def _read_slide(slide, number: int) -> Slide:
    title, body_lines, bullets, tables, chart_labels = "", [], [], [], []

    for shape in _iter_shapes(slide.shapes):
        if shape.has_table:
            rows = [
                [squash(cell.text) for cell in row.cells] for row in shape.table.rows
            ]
            rows = [r for r in rows if any(r)]
            if rows:
                tables.append(Table(rows=rows))
            continue

        if getattr(shape, "has_chart", False):
            chart_labels.extend(_chart_labels(shape))
            continue

        if not shape.has_text_frame:
            continue

        text = squash(shape.text_frame.text)
        if not text:
            continue

        if not title and _is_title_placeholder(shape):
            title = text
            continue

        for paragraph in shape.text_frame.paragraphs:
            line = squash(paragraph.text)
            if not line:
                continue
            # A pptx bullet is a list level, not a glyph, so check both.
            if paragraph.level > 0 or looks_like_bullet(line):
                bullets.append(strip_bullet_prefix(line))
            else:
                body_lines.append(line)

    if not title and body_lines:
        title = body_lines.pop(0)

    return Slide(
        slide_number=number,
        title=title,
        body_text="\n".join(body_lines),
        bullets=[b for b in bullets if b],
        tables=tables,
        notes=_notes(slide),
        chart_labels=chart_labels[:20],
    )


def _iter_shapes(shapes):
    """Yield shapes, descending into groups."""
    for shape in shapes:
        if shape.shape_type is not None and getattr(shape, "shapes", None) is not None:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _is_title_placeholder(shape) -> bool:
    try:
        if not shape.is_placeholder:
            return False
        # 0 = TITLE, 13 = CENTER_TITLE
        return shape.placeholder_format.idx == 0 or shape.placeholder_format.type in (13, 0)
    except (AttributeError, ValueError):
        return False


def _chart_labels(shape) -> List[str]:
    labels: List[str] = []
    try:
        chart = shape.chart
        plot = next(iter(chart.plots), None)
        if plot is not None:
            labels.extend(squash(str(c)) for c in list(plot.categories)[:12])
        for series in list(chart.series)[:6]:
            name = squash(getattr(series, "name", "") or "")
            if name:
                labels.append(name)
    except Exception as exc:  # noqa: BLE001 - chart parts are frequently malformed
        log.debug("chart labels unavailable: %s", exc)
    return [lbl for lbl in labels if lbl]


def _notes(slide) -> str:
    try:
        if slide.has_notes_slide:
            return squash(slide.notes_slide.notes_text_frame.text)
    except Exception as exc:  # noqa: BLE001
        log.debug("notes unavailable: %s", exc)
    return ""
