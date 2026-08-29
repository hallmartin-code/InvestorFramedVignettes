"""Render an :class:`Analysis` as the one-page investor archetype summary.

The page is a header, five numbered vignette cards, and a footer. Each card
carries the six parts of a vignette with small-caps labels down the left, so a
reader can scan one part across all five frames without reading the prose.

Fitting works by measuring, not by hoping. Every region reports the height it
would consume before it draws, so :func:`generate_pdf` measures the whole page
at the preferred scale and only steps down a bounded ladder if it overflows.
Body text never drops below 7.5pt; if the floor is reached, generated *copy* is
shortened - never the type - and every trim is recorded in the provenance. A
two-page result is impossible by construction.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas

from app.models.analysis import Analysis, Vignette
from app.output import layout as L
from app.output.layout import Theme
from app.utils.logging import get_logger

log = get_logger("pdf")

PAGE_W, PAGE_H = 612.0, 792.0
MARGIN_X = 42.0
MARGIN_TOP = 38.0
MARGIN_BOTTOM = 34.0
CONTENT_W = PAGE_W - 2 * MARGIN_X

# The small-caps label column is measured, not guessed: "INVESTMENT LOGIC"
# letter-spaced is far wider than "WHY IT FITS", and a fixed width silently
# overruns into the body text.
LABEL_W_MAX = 84.0
GUTTER = 8.0

# The fitting ladder: (type scale, spacing scale), tried in order.
_LADDER: Tuple[Tuple[float, float], ...] = (
    (1.00, 1.00),
    (0.98, 0.92),
    (0.96, 0.84),
    (0.93, 0.76),
    (0.90, 0.68),
    (0.87, 0.60),
    (0.84, 0.54),
)

SUBTITLE = "Investor Deal Archetypes"

# Label, attribute, whether the part renders as bullets.
PARTS: Tuple[Tuple[str, str, bool], ...] = (
    ("Investor Frame", "investor_frame", False),
    ("Why It Fits", "why_it_fits", False),
    ("Deck Evidence", "evidence", True),
    ("Investment Logic", "investment_logic", False),
    ("Key Question", "key_question", False),
)

CONFIDENCE_COLOUR = {"high": "#1F7A4D", "medium": "#B0771B", "low": "#9B2C2C"}


def _label_metrics(theme: Theme) -> Tuple[float, float]:
    """Label point size and column width that fit every label without collision.

    Shrinks the label type until the widest letter-spaced label fits the column
    cap, then returns the width actually needed.
    """
    size = theme.label
    while size > 4.6:
        widest = max(
            L.caps_width(label, theme.bold, size) for label, _, _ in PARTS
        )
        if widest <= LABEL_W_MAX - 4.0:
            return size, widest + 4.0
        size -= 0.2
    widest = max(L.caps_width(label, theme.bold, size) for label, _, _ in PARTS)
    return size, min(widest + 4.0, LABEL_W_MAX)


class LayoutOverflowError(RuntimeError):
    """Raised only if content cannot be fitted even after trimming."""


# ----------------------------------------------------------------------
# Region renderers. canvas=None measures without drawing.
# ----------------------------------------------------------------------
def _header(canvas: Optional[Canvas], analysis: Analysis, theme: Theme, y: float) -> float:
    used = 0.0
    if canvas is not None:
        L.draw_line_of(
            canvas, analysis.display_name(), MARGIN_X, y - theme.company,
            theme.bold, theme.company, theme.ink,
        )
    used += theme.company + 3.0

    if canvas is not None:
        L.draw_line_of(
            canvas, SUBTITLE, MARGIN_X, y - used - theme.subtitle,
            theme.regular, theme.subtitle, theme.accent,
        )
    used += theme.subtitle + 4.0

    description = analysis.description()
    if description:
        if canvas is not None:
            used += L.draw_text(
                canvas, description, MARGIN_X, y - used, CONTENT_W,
                theme.regular, theme.description, theme.leading, theme.muted,
            )
        else:
            used += L.text_height(
                description, theme.regular, theme.description, CONTENT_W, theme.leading
            )

    used += 6.0
    if canvas is not None:
        L.draw_rule(canvas, MARGIN_X, y - used, CONTENT_W, theme.rule, 0.8)
    return used + theme.card_gap


def _bullet_height(vignette: Vignette, theme: Theme, body_w: float) -> float:
    total = 0.0
    for bullet in vignette.evidence:
        total += L.text_height(
            f"• {bullet.statement}", theme.regular, theme.evidence, body_w, theme.leading
        )
        total += theme.para_gap * 0.4
    return total


def _vignette_card(
    canvas: Optional[Canvas], vignette: Vignette, theme: Theme, y: float
) -> float:
    """One numbered card. Returns the height consumed."""
    used = 0.0

    # -- heading: number, rule, archetype, confidence dot
    if canvas is not None:
        number = str(vignette.number)
        canvas.setFont(theme.bold, theme.archetype)
        canvas.setFillColor(HexColor(theme.accent))
        canvas.drawString(MARGIN_X, y - theme.archetype, number)
        number_w = L.pdfmetrics.stringWidth(number, theme.bold, theme.archetype)

        canvas.setFillColor(HexColor(theme.rule))
        canvas.drawString(MARGIN_X + number_w + 5.0, y - theme.archetype, "|")
        bar_w = L.pdfmetrics.stringWidth("|", theme.bold, theme.archetype)

        L.draw_line_of(
            canvas, L.spaced_caps(vignette.archetype),
            MARGIN_X + number_w + bar_w + 10.0, y - theme.archetype,
            theme.bold, theme.archetype, theme.ink,
        )
        # Confidence reads as a dot, not a word: it qualifies the frame, it is not a score.
        radius = 2.4
        canvas.setFillColor(
            HexColor(CONFIDENCE_COLOUR.get(vignette.confidence, theme.muted))
        )
        canvas.circle(
            PAGE_W - MARGIN_X - radius, y - theme.archetype + radius, radius, stroke=0, fill=1
        )
    used += theme.archetype + 5.0

    # -- the five parts
    label_size, label_w = _label_metrics(theme)
    body_x = MARGIN_X + label_w + GUTTER
    body_w = CONTENT_W - label_w - GUTTER
    for label, attr, is_bullets in PARTS:
        if is_bullets:
            height = _bullet_height(vignette, theme, body_w)
        else:
            height = L.text_height(
                getattr(vignette, attr, "") or "",
                theme.regular, theme.body, body_w, theme.leading,
            )
        if height <= 0:
            continue

        if canvas is not None:
            L.draw_line_of(
                canvas, L.spaced_caps(label), MARGIN_X, y - used - label_size,
                theme.bold, label_size, theme.muted,
            )

        if is_bullets:
            cursor = used
            for bullet in vignette.evidence:
                text = f"• {bullet.statement}"
                if canvas is not None:
                    cursor += L.draw_text(
                        canvas, text, body_x, y - cursor, body_w,
                        theme.regular, theme.evidence, theme.leading, theme.ink,
                    )
                else:
                    cursor += L.text_height(
                        text, theme.regular, theme.evidence, body_w, theme.leading
                    )
                cursor += theme.para_gap * 0.4
            used = cursor
        else:
            if canvas is not None:
                used += L.draw_text(
                    canvas, getattr(vignette, attr, "") or "", body_x, y - used, body_w,
                    theme.regular, theme.body, theme.leading, theme.ink,
                )
            else:
                used += height
        used += theme.para_gap

    # -- source citation, right-aligned
    source = vignette.source_note()
    if source:
        if canvas is not None:
            L.draw_right(
                canvas, source, PAGE_W - MARGIN_X, y - used - theme.source,
                theme.regular, theme.source, theme.muted,
            )
        used += theme.source + 2.0

    used += theme.card_gap
    if canvas is not None:
        L.draw_rule(
            canvas, MARGIN_X, y - used + theme.card_gap * 0.4, CONTENT_W, theme.rule, 0.4
        )
    return used


def _footer(canvas: Optional[Canvas], analysis: Analysis, theme: Theme) -> float:
    provenance = analysis.provenance
    generated = datetime.now(timezone.utc).strftime("%d %b %Y")
    source = provenance.source_filename or "company pitch deck"

    line_one = (
        f"Source: Company Pitch Deck  ·  {source}  ·  "
        f"{provenance.source_page_count} slides"
    )
    line_two = (
        "Analysis based solely on information supplied in the deck.  ·  "
        f"Generated by TEN Capital  ·  {generated}  ·  Internal use only"
    )
    low = analysis.low_confidence()
    caveat = (
        f"{len(low)} vignette(s) rest on limited deck evidence - verify before relying on them"
        if low
        else ""
    )

    height = theme.footer * (3 if caveat else 2) + 14.0
    if canvas is not None:
        base = MARGIN_BOTTOM
        if caveat:
            L.draw_centred(
                canvas, caveat, PAGE_W / 2, base, theme.regular, theme.footer, theme.flag
            )
            base += theme.footer + 3.0
        L.draw_centred(
            canvas, line_two, PAGE_W / 2, base, theme.regular, theme.footer, theme.muted
        )
        base += theme.footer + 3.0
        L.draw_centred(
            canvas, line_one, PAGE_W / 2, base, theme.regular, theme.footer, theme.muted
        )
        L.draw_rule(canvas, MARGIN_X, base + theme.footer + 5.0, CONTENT_W, theme.rule, 0.5)
    return height


# ----------------------------------------------------------------------
# Fitting
# ----------------------------------------------------------------------
def _measure(analysis: Analysis, theme: Theme) -> Tuple[float, float]:
    top = PAGE_H - MARGIN_TOP
    header = _header(None, analysis, theme, top)
    body = sum(_vignette_card(None, v, theme, 0.0) for v in analysis.vignettes)
    footer = _footer(None, analysis, theme)
    available = (top - header) - (MARGIN_BOTTOM + footer + 6.0)
    return body, available


def _trim(analysis: Analysis) -> Optional[str]:
    """Shorten the least load-bearing copy by one step. Returns what was cut."""
    # 1. A third evidence bullet is the most expendable line on the page.
    for vignette in analysis.vignettes:
        if len(vignette.evidence) > 2:
            vignette.evidence = vignette.evidence[:2]
            return "Trimmed a third evidence bullet to fit one page."

    # 2. Then over-long prose, each down to a floor near its stated minimum.
    for attr, floor in (
        ("why_it_fits", 30),
        ("investment_logic", 20),
        ("investor_frame", 18),
        ("key_question", 14),
    ):
        for vignette in analysis.vignettes:
            words = (getattr(vignette, attr, "") or "").split()
            if len(words) > floor:
                setattr(vignette, attr, " ".join(words[:floor]).rstrip(",;: ") + ".")
                return f"Condensed {attr.replace('_', ' ')} to fit one page."

    # 3. Last resort: two bullets becomes one.
    for vignette in analysis.vignettes:
        if len(vignette.evidence) > 1:
            vignette.evidence = vignette.evidence[:1]
            return "Reduced evidence to a single bullet to fit one page."
    return None


def _fit(analysis: Analysis) -> Tuple[Theme, List[str]]:
    base = L.default_theme()
    notes: List[str] = []

    for _ in range(30):  # bounded: each pass either fits or trims something
        for scale, gap in _LADDER:
            theme = base.scaled(scale, gap)
            needed, available = _measure(analysis, theme)
            if needed <= available:
                if scale < 1.0:
                    notes.append(f"Type scaled to {scale:.0%} to fit one page.")
                return theme, notes
        cut = _trim(analysis)
        if cut is None:
            break
        notes.append(cut)

    theme = base.scaled(*_LADDER[-1])
    needed, available = _measure(analysis, theme)
    raise LayoutOverflowError(
        f"The five vignettes need {needed:.0f}pt but only {available:.0f}pt is available "
        "at the minimum readable type size."
    )


# ----------------------------------------------------------------------
def generate_pdf(analysis: Analysis, output_path: str | Path) -> Path:
    """Render the one-pager. Returns the path written."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if not analysis.vignettes:
        raise LayoutOverflowError("There are no vignettes to render.")

    theme, notes = _fit(analysis)
    for note in notes:
        log.info("%s", note)
        if note not in analysis.provenance.truncations:
            analysis.provenance.truncations.append(note)

    canvas = Canvas(str(path), pagesize=(PAGE_W, PAGE_H))
    canvas.setTitle(f"{analysis.display_name()} - {SUBTITLE}")
    canvas.setAuthor("TEN Capital")
    canvas.setSubject("Investor-framed deal archetype vignettes")

    top = PAGE_H - MARGIN_TOP
    used = _header(canvas, analysis, theme, top)
    for vignette in analysis.vignettes:
        used += _vignette_card(canvas, vignette, theme, top - used)
    _footer(canvas, analysis, theme)

    canvas.showPage()
    canvas.save()
    log.info("wrote %s", path)
    return path
