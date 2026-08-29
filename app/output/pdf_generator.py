"""Render a :class:`Document` as the one-page investor summary.

The page is a fixed grid: identity header, deal strip, two body columns, a
three-column assessment band and a footer - exactly the regions declared in
``document_structure.py``.

Fitting works by measuring, not by hoping. Every region can report the height
it would consume before it draws, so :func:`generate_pdf` measures the whole
page at the preferred scale, and only if it overflows does it step down through
a bounded ladder of scales. Body text never drops below 7.5pt; if the content
still does not fit at the floor, the *content* is trimmed rather than the type,
and the trim is recorded. A two-page result is impossible by construction.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from app.models.document import Document, Field, TeamMember, TractionMetric
from app.output import layout as L
from app.output.layout import Theme
from app.utils.logging import get_logger

log = get_logger("pdf")

PAGE_W, PAGE_H = 612.0, 792.0
MARGIN_X = 36.0
MARGIN_TOP = 34.0
MARGIN_BOTTOM = 34.0
GUTTER = 22.0

CONTENT_W = PAGE_W - 2 * MARGIN_X
LEFT_W = 297.0
RIGHT_W = CONTENT_W - LEFT_W - GUTTER
RIGHT_X = MARGIN_X + LEFT_W + GUTTER

NOT_STATED = "Not stated"

# The fitting ladder: (type scale, spacing scale). Tried in order.
_LADDER: Tuple[Tuple[float, float], ...] = (
    (1.00, 1.00),
    (0.97, 0.92),
    (0.94, 0.84),
    (0.90, 0.76),
    (0.86, 0.68),
    (0.82, 0.60),
)


class LayoutOverflowError(RuntimeError):
    """Raised only if content cannot be fitted even after trimming."""


# ----------------------------------------------------------------------
# Value formatting
# ----------------------------------------------------------------------
def money(value: Optional[float]) -> str:
    if value is None:
        return NOT_STATED
    amount = float(value)
    for scale, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(amount) >= scale:
            trimmed = amount / scale
            text = f"{trimmed:.1f}".rstrip("0").rstrip(".")
            return f"${text}{suffix}"
    return f"${amount:,.0f}"


def text_of(field: Field, fallback: str = NOT_STATED) -> str:
    return (field.value or "").strip() if field.known else fallback


def _muted_if_absent(field: Field, theme: Theme) -> str:
    return theme.ink if field.known else theme.muted


# ----------------------------------------------------------------------
# Region renderers
#
# Each takes (canvas, document, theme, x, y, width) and returns the height it
# consumed. Passing canvas=None measures without drawing.
# ----------------------------------------------------------------------
def _prose_section(
    canvas: Optional[Canvas],
    label: str,
    field: Field,
    theme: Theme,
    x: float,
    y: float,
    width: float,
) -> float:
    body = text_of(field)
    colour = _muted_if_absent(field, theme)

    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, label, x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    if canvas is not None:
        used += L.draw_text(
            canvas, body, x, y - used, width, theme.regular, theme.body, theme.leading, colour
        )
    else:
        used += L.text_height(body, theme.regular, theme.body, width, theme.leading)
    return used + theme.section_gap


def _bullet_section(
    canvas: Optional[Canvas],
    label: str,
    items: Sequence[str],
    theme: Theme,
    x: float,
    y: float,
    width: float,
    empty_text: str = NOT_STATED,
) -> float:
    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, label, x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    if not items:
        if canvas is not None:
            used += L.draw_text(
                canvas,
                empty_text,
                x,
                y - used,
                width,
                theme.regular,
                theme.listing,
                theme.leading,
                theme.muted,
            )
        else:
            used += theme.listing * theme.leading
        return used + theme.section_gap

    indent = 7.0
    for item in items:
        if canvas is not None:
            L.draw_line_of(
                canvas, "•", x, y - used - theme.listing, theme.regular, theme.listing, theme.accent
            )
            height = L.draw_text(
                canvas,
                item,
                x + indent,
                y - used,
                width - indent,
                theme.regular,
                theme.listing,
                theme.leading,
                theme.ink,
            )
        else:
            height = L.text_height(item, theme.regular, theme.listing, width - indent, theme.leading)
        used += height + theme.para_gap * 0.5
    return used + theme.section_gap


def _identity(
    canvas: Optional[Canvas], doc: Document, theme: Theme, y: float
) -> float:
    """Company name, stage badge, and the tagline / website / sector line."""
    name = doc.display_name()
    stage = text_of(doc.stage, "")

    if canvas is not None:
        L.draw_line_of(canvas, name, MARGIN_X, y - theme.company, theme.bold, theme.company, theme.ink)
        if stage:
            badge_font = theme.section_label
            text_w = L.pdfmetrics.stringWidth(stage.upper(), theme.bold, badge_font)
            pad = 5.0
            box_w = text_w + pad * 2
            box_h = badge_font + 6.0
            box_x = PAGE_W - MARGIN_X - box_w
            box_y = y - theme.company + 1.0
            canvas.setFillColor(HexColor(theme.accent))
            canvas.rect(box_x, box_y, box_w, box_h, stroke=0, fill=1)
            canvas.setFont(theme.bold, badge_font)
            canvas.setFillColor(HexColor("#FFFFFF"))
            canvas.drawString(box_x + pad, box_y + 4.0, stage.upper())

    used = theme.company + 4.0

    parts = [
        text_of(doc.tagline, ""),
        text_of(doc.website, ""),
        text_of(doc.sector, ""),
    ]
    subtitle = "   ·   ".join(p for p in parts if p)
    if subtitle:
        if canvas is not None:
            used += L.draw_text(
                canvas,
                subtitle,
                MARGIN_X,
                y - used,
                CONTENT_W,
                theme.regular,
                theme.tagline,
                theme.leading,
                theme.muted,
            )
        else:
            used += L.text_height(subtitle, theme.regular, theme.tagline, CONTENT_W, theme.leading)

    used += 6.0
    if canvas is not None:
        L.draw_rule(canvas, MARGIN_X, y - used, CONTENT_W, theme.rule, 0.7)
    return used + 4.0


def _deal_strip(canvas: Optional[Canvas], doc: Document, theme: Theme, y: float) -> float:
    cells: List[Tuple[str, str, Field]] = [
        ("RAISE", money(doc.raise_amount_usd.value), doc.raise_amount_usd),
        ("PRE-MONEY", money(doc.pre_money_valuation_usd.value), doc.pre_money_valuation_usd),
        ("INSTRUMENT", text_of(doc.instrument), doc.instrument),
        ("COMMITTED", money(doc.amount_committed_usd.value), doc.amount_committed_usd),
        ("CLOSE", text_of(doc.close_date), doc.close_date),
    ]
    cell_w = CONTENT_W / len(cells)
    inner_w = cell_w - 8.0

    label_h = theme.metric_label + 4.0
    tallest = 0.0
    for _, value, field in cells:
        # A short value prints large; a long one wraps at body size.
        size = theme.metric_value if len(value) <= 12 else theme.body
        tallest = max(tallest, L.text_height(value, theme.bold, size, inner_w, 1.12))

    if canvas is not None:
        for index, (label, value, field) in enumerate(cells):
            x = MARGIN_X + index * cell_w
            L.draw_line_of(
                canvas, label, x, y - theme.metric_label, theme.bold, theme.metric_label, theme.muted
            )
            size = theme.metric_value if len(value) <= 12 else theme.body
            colour = theme.ink if field.known else theme.muted
            L.draw_text(
                canvas, value, x, y - label_h, inner_w, theme.bold, size, 1.12, colour
            )
            if index:
                canvas.setStrokeColor(HexColor(theme.rule))
                canvas.setLineWidth(0.4)
                canvas.line(x - 6.0, y - label_h - tallest, x - 6.0, y - 1.0)

    used = label_h + tallest + 6.0
    if canvas is not None:
        L.draw_rule(canvas, MARGIN_X, y - used, CONTENT_W, theme.rule, 0.7)
    return used + theme.section_gap


def _traction(
    canvas: Optional[Canvas], doc: Document, theme: Theme, x: float, y: float, width: float
) -> float:
    metrics: List[TractionMetric] = list(doc.traction_metrics.value or [])
    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, "TRACTION", x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    if not metrics:
        if canvas is not None:
            used += L.draw_text(
                canvas, NOT_STATED, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.muted,
            )
        else:
            used += theme.listing * theme.leading
        return used + theme.section_gap

    col_w = (width - 10.0) / 2
    row_top = used
    for index in range(0, len(metrics), 2):
        pair = metrics[index : index + 2]
        row_h = 0.0
        for offset, metric in enumerate(pair):
            cell_x = x + offset * (col_w + 10.0)
            value = (metric.value or "").strip() or NOT_STATED
            caption_bits = [b for b in ((metric.label or "").strip(), (metric.period or "").strip()) if b]
            caption = " · ".join(caption_bits)

            if canvas is not None:
                h = L.draw_text(
                    canvas, value, cell_x, y - row_top, col_w,
                    theme.regular, theme.listing, theme.leading, theme.ink,
                )
                if caption:
                    h += L.draw_text(
                        canvas, caption, cell_x, y - row_top - h, col_w,
                        theme.regular, theme.metric_label, theme.leading, theme.muted,
                    )
            else:
                h = L.text_height(value, theme.regular, theme.listing, col_w, theme.leading)
                if caption:
                    h += L.text_height(caption, theme.regular, theme.metric_label, col_w, theme.leading)
            row_h = max(row_h, h)
        row_top += row_h + theme.para_gap
    return row_top + theme.section_gap


def _market(
    canvas: Optional[Canvas], doc: Document, theme: Theme, x: float, y: float, width: float
) -> float:
    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, "MARKET", x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    trio = (("TAM", doc.tam_usd), ("SAM", doc.sam_usd), ("SOM", doc.som_usd))
    cell_w = width / 3
    if canvas is not None:
        for index, (label, field) in enumerate(trio):
            cx = x + index * cell_w
            L.draw_line_of(
                canvas, label, cx, y - used - theme.metric_label, theme.bold,
                theme.metric_label, theme.muted,
            )
            value = money(field.value)
            L.draw_line_of(
                canvas, value, cx, y - used - theme.metric_label - theme.metric_value - 2.0,
                theme.bold, theme.metric_value if field.known else theme.body,
                theme.ink if field.known else theme.muted,
            )
    used += theme.metric_label + theme.metric_value + 6.0

    note = text_of(doc.market_note, "")
    if note:
        if canvas is not None:
            used += L.draw_text(
                canvas, note, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.muted,
            )
        else:
            used += L.text_height(note, theme.regular, theme.listing, width, theme.leading)
    return used + theme.section_gap


def _team(
    canvas: Optional[Canvas], doc: Document, theme: Theme, x: float, y: float, width: float
) -> float:
    members: List[TeamMember] = list(doc.team.value or [])
    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, "TEAM", x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    if not members:
        if canvas is not None:
            used += L.draw_text(
                canvas, NOT_STATED, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.muted,
            )
        else:
            used += theme.listing * theme.leading
        return used + theme.section_gap

    for member in members:
        head = " ".join(p for p in ((member.name or "").strip(), (member.role or "").strip()) if p)
        background = (member.background or "").strip()
        line = f"{head} — {background}" if background else head
        if canvas is not None:
            used += L.draw_text(
                canvas, line, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.ink,
            )
        else:
            used += L.text_height(line, theme.regular, theme.listing, width, theme.leading)
        used += theme.para_gap * 0.5
    return used + theme.section_gap


def _competition(
    canvas: Optional[Canvas], doc: Document, theme: Theme, x: float, y: float, width: float
) -> float:
    used = 0.0
    if canvas is not None:
        used += L.section_label(canvas, "COMPETITION", x, y, width, theme)
    else:
        used += theme.section_label + 6.0

    names = " · ".join(doc.competitors.value or [])
    if names:
        if canvas is not None:
            used += L.draw_text(
                canvas, names, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.ink,
            )
        else:
            used += L.text_height(names, theme.regular, theme.listing, width, theme.leading)
        used += theme.para_gap

    diff = text_of(doc.differentiation, "" if names else NOT_STATED)
    if diff:
        if canvas is not None:
            used += L.draw_text(
                canvas, diff, x, y - used, width, theme.regular,
                theme.listing, theme.leading, theme.muted,
            )
        else:
            used += L.text_height(diff, theme.regular, theme.listing, width, theme.leading)
    return used + theme.section_gap


def _assessment(
    canvas: Optional[Canvas], doc: Document, theme: Theme, y: float
) -> float:
    """The three-column analysis band. Returns the height it consumes."""
    columns = (
        ("STRENGTHS", doc.key_strengths.value or []),
        ("RISKS", doc.key_risks.value or []),
        ("REQUEST FROM FOUNDER", doc.missing_information.value or []),
    )
    col_w = (CONTENT_W - 2 * 14.0) / 3

    banner_h = theme.section_label + 8.0
    if canvas is not None:
        L.draw_rule(canvas, MARGIN_X, y, CONTENT_W, theme.rule, 0.7)
        L.draw_line_of(
            canvas,
            "TEN CAPITAL ANALYSIS · AI-GENERATED",
            MARGIN_X,
            y - theme.section_label - 3.0,
            theme.bold,
            theme.section_label,
            theme.accent,
        )

    tallest = 0.0
    for index, (label, items) in enumerate(columns):
        cx = MARGIN_X + index * (col_w + 14.0)
        top = y - banner_h
        used = 0.0
        if canvas is not None:
            L.draw_line_of(
                canvas, label, cx, top - theme.metric_label, theme.bold,
                theme.metric_label, theme.muted,
            )
        used += theme.metric_label + 4.0

        if not items:
            if canvas is not None:
                used += L.draw_text(
                    canvas, NOT_STATED, cx, top - used, col_w, theme.regular,
                    theme.listing, theme.leading, theme.muted,
                )
            else:
                used += theme.listing * theme.leading

        for item in items:
            if canvas is not None:
                L.draw_line_of(
                    canvas, "•", cx, top - used - theme.listing,
                    theme.regular, theme.listing, theme.accent,
                )
                h = L.draw_text(
                    canvas, item, cx + 7.0, top - used, col_w - 7.0,
                    theme.regular, theme.listing, theme.leading, theme.ink,
                )
            else:
                h = L.text_height(item, theme.regular, theme.listing, col_w - 7.0, theme.leading)
            used += h + theme.para_gap * 0.6
        tallest = max(tallest, used)

    return banner_h + tallest


def _footer(canvas: Optional[Canvas], doc: Document, theme: Theme) -> float:
    generated = datetime.now(timezone.utc).strftime("%d %b %Y")
    source = doc.provenance.source_filename or "source deck"
    line = f"Generated by TEN Capital  ·  {source}  ·  {generated}  ·  Internal use only"

    flagged = doc.flagged_fields()
    caveat = (
        f"{len(flagged)} field(s) · below 60% confidence · verify before relying on it"
        if flagged
        else ""
    )

    if canvas is not None:
        L.draw_centred(canvas, line, PAGE_W / 2, MARGIN_BOTTOM + 8.0, theme.regular, theme.footer, theme.muted)
        if caveat:
            L.draw_centred(
                canvas, caveat, PAGE_W / 2, MARGIN_BOTTOM, theme.regular, theme.footer, theme.flag
            )
    return theme.footer * 2 + 10.0


# ----------------------------------------------------------------------
# Page assembly
# ----------------------------------------------------------------------
def _left_column(
    canvas: Optional[Canvas], doc: Document, theme: Theme, y: float
) -> float:
    used = 0.0
    used += _prose_section(canvas, "PROBLEM", doc.problem, theme, MARGIN_X, y - used, LEFT_W)
    used += _prose_section(canvas, "SOLUTION", doc.solution, theme, MARGIN_X, y - used, LEFT_W)
    used += _prose_section(
        canvas, "BUSINESS MODEL", doc.business_model, theme, MARGIN_X, y - used, LEFT_W
    )
    used += _prose_section(
        canvas, "GO-TO-MARKET", doc.go_to_market, theme, MARGIN_X, y - used, LEFT_W
    )
    used += _bullet_section(
        canvas, "USE OF FUNDS", doc.use_of_funds.value or [], theme, MARGIN_X, y - used, LEFT_W
    )
    return used


def _right_column(
    canvas: Optional[Canvas], doc: Document, theme: Theme, y: float
) -> float:
    used = 0.0
    used += _traction(canvas, doc, theme, RIGHT_X, y - used, RIGHT_W)
    used += _market(canvas, doc, theme, RIGHT_X, y - used, RIGHT_W)
    used += _team(canvas, doc, theme, RIGHT_X, y - used, RIGHT_W)
    used += _competition(canvas, doc, theme, RIGHT_X, y - used, RIGHT_W)
    return used


def _measure(doc: Document, theme: Theme) -> Tuple[float, float]:
    """Return (body_height_needed, available_height) at this theme."""
    top = PAGE_H - MARGIN_TOP
    header = _identity(None, doc, theme, top)
    header += _deal_strip(None, doc, theme, top - header)

    body_top = top - header
    body = max(_left_column(None, doc, theme, body_top), _right_column(None, doc, theme, body_top))

    assessment = _assessment(None, doc, theme, 0.0)
    footer = _footer(None, doc, theme)

    available = body_top - (MARGIN_BOTTOM + footer + assessment + 8.0)
    return body, available


def _trim(doc: Document) -> bool:
    """Drop the lowest-value content one step at a time. True if something went.

    Order is deliberate: optional evidence detail goes before anything in the
    assessment band, because the band is what a partner reads first.
    """
    metrics = list(doc.traction_metrics.value or [])
    if len(metrics) > 4:
        doc.traction_metrics.value = metrics[:4]
        return True

    team = list(doc.team.value or [])
    if len(team) > 3:
        doc.team.value = team[:3]
        return True

    funds = list(doc.use_of_funds.value or [])
    if len(funds) > 3:
        doc.use_of_funds.value = funds[:3]
        return True

    if doc.market_note.known and len(doc.market_note.value.split()) > 22:
        doc.market_note.value = " ".join(doc.market_note.value.split()[:22]) + "..."
        return True

    if doc.differentiation.known and len(doc.differentiation.value.split()) > 22:
        doc.differentiation.value = " ".join(doc.differentiation.value.split()[:22]) + "..."
        return True

    for field in (doc.problem, doc.solution, doc.business_model, doc.go_to_market):
        if field.known and len(field.value.split()) > 28:
            field.value = " ".join(field.value.split()[:28]) + "..."
            return True

    if len(metrics) > 2:
        doc.traction_metrics.value = metrics[:2]
        return True

    return False


def _fit(doc: Document) -> Tuple[Theme, List[str]]:
    """Find the largest theme at which the content fits. Trim only at the floor."""
    base = L.default_theme()
    notes: List[str] = []

    for _ in range(12):  # bounded: each pass either fits or trims something
        for scale, gap in _LADDER:
            theme = base.scaled(scale, gap)
            needed, available = _measure(doc, theme)
            if needed <= available:
                if scale < 1.0:
                    notes.append(f"Type scaled to {scale:.0%} to fit one page.")
                return theme, notes
        if not _trim(doc):
            break
        notes.append("Lowest-priority content condensed to fit one page.")

    # Everything was tried. Use the smallest theme and report it honestly.
    theme = base.scaled(*_LADDER[-1])
    needed, available = _measure(doc, theme)
    raise LayoutOverflowError(
        f"Content needs {needed:.0f}pt but only {available:.0f}pt is available at the "
        "minimum readable type size. The deck produced more content than one page holds."
    )


def generate_pdf(doc: Document, output_path: str | Path) -> Path:
    """Render the one-pager. Returns the path written."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    theme, notes = _fit(doc)
    for note in notes:
        log.info("%s", note)
        if note not in doc.provenance.truncations:
            doc.provenance.truncations.append(note)

    canvas = Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
    canvas.setTitle(f"{doc.display_name()} - Investor Deal Summary")
    canvas.setAuthor("TEN Capital")
    canvas.setSubject("One-page investor deal summary")

    top = PAGE_H - MARGIN_TOP
    used = _identity(canvas, doc, theme, top)
    used += _deal_strip(canvas, doc, theme, top - used)

    body_top = top - used
    _left_column(canvas, doc, theme, body_top)
    _right_column(canvas, doc, theme, body_top)

    footer_h = _footer(canvas, doc, theme)
    assessment_h = _assessment(None, doc, theme, 0.0)

    # The band is anchored above the footer so it lands in the same place on
    # every company's page. The fitter has already reserved this height, so the
    # body above it can never collide with it.
    _assessment(canvas, doc, theme, MARGIN_BOTTOM + footer_h + assessment_h)

    canvas.showPage()
    canvas.save()

    log.info("wrote %s", path)
    return path
