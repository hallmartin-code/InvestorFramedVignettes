"""Render an :class:`Analysis` as the investor-framed vignettes memo (.docx).

The layout follows the TEN Capital reference document: a bold title, then five
vignette blocks, each a marker, an evocative title, an epigraph, and six
labelled parts - two of which are tables rather than prose.

Two rendering choices are deliberate and carry meaning:

* **Evidence is tabulated.** A two-column ELEMENT / EVIDENCE FROM DECK table
  forces every claim to be attached to a named element, which is what keeps
  unsourced detail from drifting into the prose around it.
* **The red flag is a bordered callout.** A single-cell shaded table is
  impossible to skim past, which is the point - it is the one part of a
  vignette a reader should not be able to skip.

Unlike a fixed one-page PDF, a Word document flows, so there is no fitting
routine here. What replaces it is keeping each vignette off a page break, so a
frame is never split across two pages.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from app.config import ASSETS_DIR
from app.models.analysis import Analysis, Vignette
from app.output import document_structure as ds
from app.utils.logging import get_logger

log = get_logger("docx")

# Palette, matching the one-pager and the brand.
INK = RGBColor(0x11, 0x18, 0x20)
MUTED = RGBColor(0x5C, 0x66, 0x73)
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
FLAG = RGBColor(0x9B, 0x2C, 0x2C)

FONT_STACK = ("Open Sans", "Arial", "Helvetica", "Calibri")

CALLOUT_FILL = "FBF0EF"  # a pale red wash behind the Red Flag box
TABLE_HEADER_FILL = "EEF2F6"
RULE = "C9D1DA"


class RenderError(RuntimeError):
    """Raised when the document cannot be produced."""


# ----------------------------------------------------------------------
# Low-level helpers
# ----------------------------------------------------------------------
def _resolve_font() -> str:
    """Pick a font the host is likely to have, in the contract's order."""
    try:
        from app.output.layout import register_fonts

        registered = register_fonts()[0]
        for name in FONT_STACK:
            if name.replace(" ", "").lower() == registered.replace(" ", "").lower():
                return name
    except Exception as exc:  # noqa: BLE001 - font discovery must never be fatal
        log.debug("font probe failed: %s", exc)
    return "Arial"


def _shade(cell, fill: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:fill"), fill)
    cell._tc.get_or_add_tcPr().append(shading)


def _borders(table, colour: str = RULE, size: int = 4) -> None:
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(size))
        element.set(qn("w:color"), colour)
        borders.append(element)
    table._tbl.tblPr.append(borders)


def _keep_together(paragraph) -> None:
    """Bind this paragraph to the next, so a vignette never splits a heading."""
    paragraph.paragraph_format.keep_with_next = True


def _para(
    doc,
    text: str,
    *,
    font: str,
    size: float,
    bold: bool = False,
    colour: RGBColor = INK,
    italic: bool = False,
    space_before: float = 0.0,
    space_after: float = 4.0,
    keep: bool = False,
):
    paragraph = doc.add_paragraph()
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(space_before)
    fmt.space_after = Pt(space_after)
    if keep:
        fmt.keep_with_next = True
    run = paragraph.add_run(text)
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = colour
    # Word needs the east-asian name set too, or it silently substitutes.
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    return paragraph


# ----------------------------------------------------------------------
# Regions
# ----------------------------------------------------------------------
def _title(doc, analysis: Analysis, font: str) -> None:
    title = ds.DOCUMENT_TITLE_PATTERN.format(company=analysis.display_name())
    _para(
        doc,
        title,
        font=font,
        size=ds.TYPOGRAPHY["document_title_pt"],
        bold=True,
        space_after=2.0,
    )
    description = analysis.description()
    if description:
        _para(
            doc,
            description,
            font=font,
            size=ds.TYPOGRAPHY["body_pt"] - 1,
            colour=MUTED,
            space_after=10.0,
        )


def _evidence_table(doc, vignette: Vignette, font: str) -> None:
    columns = ds.evidence_columns() or ("ELEMENT", "EVIDENCE FROM DECK")
    rows = vignette.deck_cited_evidence or []

    table = doc.add_table(rows=1 + len(rows), cols=len(columns))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    _borders(table)

    widths = (Inches(1.7), Inches(4.8))
    for index, heading in enumerate(columns):
        cell = table.rows[0].cells[index]
        cell.width = widths[index]
        _shade(cell, TABLE_HEADER_FILL)
        paragraph = cell.paragraphs[0]
        paragraph.paragraph_format.space_before = Pt(2)
        paragraph.paragraph_format.space_after = Pt(2)
        run = paragraph.add_run(heading)
        run.font.name = font
        run.font.size = Pt(ds.TYPOGRAPHY["table_header_pt"])
        run.font.bold = True
        run.font.color.rgb = MUTED

    for offset, row in enumerate(rows, start=1):
        slides = ", ".join(str(s) for s in sorted(set(row.slides)))
        detail = row.evidence.strip()
        if slides and f"lide {slides}" not in detail:
            detail = f"{detail} (Slide{'s' if ',' in slides else ''} {slides})"
        for index, text in enumerate((row.element.strip(), detail)):
            cell = table.rows[offset].cells[index]
            cell.width = widths[index]
            paragraph = cell.paragraphs[0]
            paragraph.paragraph_format.space_before = Pt(2)
            paragraph.paragraph_format.space_after = Pt(2)
            run = paragraph.add_run(text)
            run.font.name = font
            run.font.size = Pt(ds.TYPOGRAPHY["table_body_pt"])
            run.font.bold = index == 0
            run.font.color.rgb = INK


def _callout(doc, text: str, font: str) -> None:
    """The Red Flag box: one shaded, bordered cell."""
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    _borders(table, colour="E4B7B3", size=6)
    cell = table.rows[0].cells[0]
    cell.width = Inches(6.5)
    _shade(cell, CALLOUT_FILL)
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(3)
    run = paragraph.add_run(text)
    run.font.name = font
    run.font.size = Pt(ds.TYPOGRAPHY["body_pt"])
    run.font.color.rgb = INK


def _vignette(doc, vignette: Vignette, font: str) -> None:
    body = ds.TYPOGRAPHY["body_pt"]

    _para(
        doc,
        f"VIGNETTE {vignette.number}",
        font=font,
        size=ds.TYPOGRAPHY["vignette_marker_pt"],
        bold=True,
        colour=ACCENT,
        space_before=14.0,
        space_after=2.0,
        keep=True,
    )
    _para(
        doc,
        vignette.title,
        font=font,
        size=ds.TYPOGRAPHY["archetype_title_pt"],
        bold=True,
        space_after=2.0,
        keep=True,
    )
    if vignette.epigraph:
        epigraph = vignette.epigraph.strip().strip('"')
        _para(
            doc,
            f'"{epigraph}"',
            font=font,
            size=ds.TYPOGRAPHY["epigraph_pt"],
            italic=True,
            colour=MUTED,
            space_after=8.0,
            keep=True,
        )

    for field in ds.printed_parts():
        if field.id in ("archetype_title", "epigraph"):
            continue

        label_colour = FLAG if field.id == "red_flag" else INK
        _para(
            doc,
            field.label,
            font=font,
            size=body,
            bold=True,
            colour=label_colour,
            space_before=6.0,
            space_after=2.0,
            keep=True,
        )

        if field.kind == "table":
            _evidence_table(doc, vignette, font)
            doc.add_paragraph().paragraph_format.space_after = Pt(0)
        elif field.kind == "callout":
            _callout(doc, vignette.red_flag, font)
            doc.add_paragraph().paragraph_format.space_after = Pt(0)
        else:
            _para(
                doc,
                getattr(vignette, field.id, "") or "",
                font=font,
                size=body,
                space_after=4.0,
            )


def _closing(doc, analysis: Analysis, font: str) -> None:
    provenance = analysis.provenance
    doc.add_paragraph()
    _para(
        doc,
        "Analysis based solely on information supplied in the deck: "
        f"{provenance.source_filename or 'company pitch deck'}, "
        f"{provenance.source_page_count} slides.",
        font=font,
        size=8.0,
        colour=MUTED,
        space_before=10.0,
        space_after=2.0,
    )
    low = analysis.low_confidence()
    if low:
        _para(
            doc,
            f"{len(low)} vignette(s) rest on limited deck evidence - verify before "
            f"relying on them: {', '.join(low)}.",
            font=font,
            size=8.0,
            colour=FLAG,
            space_after=2.0,
        )


def _footer(doc, analysis: Analysis, font: str) -> None:
    """The TEN Capital single-line centred footer, per the house standard."""
    title = ds.DOCUMENT_TITLE_PATTERN.format(company=analysis.display_name())
    compiled = datetime.now(timezone.utc).strftime("%d %B %Y")

    for section in doc.sections:
        paragraph = section.footer.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

        def add(text: str):
            run = paragraph.add_run(text)
            run.font.name = font
            run.font.size = Pt(ds.TYPOGRAPHY["footer_pt"])
            run.font.color.rgb = MUTED
            return run

        add(f"{title}     ")
        _page_number(paragraph, font)
        add(f"     Compiled on {compiled} by TEN Capital Network    ")

        logo = ASSETS_DIR / "TEN_Capital_logo_footer.png"
        if logo.is_file():
            try:
                paragraph.add_run().add_picture(
                    str(logo), width=Inches(0.67), height=Inches(0.25)
                )
            except Exception as exc:  # noqa: BLE001 - a missing logo must not fail the doc
                log.debug("footer logo not embedded: %s", exc)


def _page_number(paragraph, font: str) -> None:
    """A live PAGE field, so the number is right after any edit."""
    run = paragraph.add_run()
    run.font.name = font
    run.font.size = Pt(ds.TYPOGRAPHY["footer_pt"])
    run.font.color.rgb = MUTED

    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instr, end):
        run._r.append(element)


# ----------------------------------------------------------------------
def generate_docx(analysis: Analysis, output_path: str | Path) -> Path:
    """Render the memo. Returns the path written."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if not analysis.vignettes:
        raise RenderError("There are no vignettes to render.")

    font = _resolve_font()
    doc = DocxDocument()

    section = doc.sections[0]
    section.page_width = Inches(ds.PAGE["width_in"])
    section.page_height = Inches(ds.PAGE["height_in"])
    section.left_margin = Inches(ds.PAGE["margin_left_in"])
    section.right_margin = Inches(ds.PAGE["margin_right_in"])
    section.top_margin = Inches(ds.PAGE["margin_top_in"])
    section.bottom_margin = Inches(ds.PAGE["margin_bottom_in"])

    normal = doc.styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(ds.TYPOGRAPHY["body_pt"])

    _title(doc, analysis, font)
    for vignette in analysis.vignettes:
        _vignette(doc, vignette, font)
    _closing(doc, analysis, font)
    _footer(doc, analysis, font)

    doc.core_properties.title = ds.DOCUMENT_TITLE_PATTERN.format(
        company=analysis.display_name()
    )
    doc.core_properties.author = "TEN Capital Network"
    doc.core_properties.subject = "Investor-framed deal archetype vignettes"

    doc.save(str(path))
    log.info("wrote %s", path)
    return path
