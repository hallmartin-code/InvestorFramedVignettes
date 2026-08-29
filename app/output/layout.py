"""Low-level drawing primitives and the fitting policy for the one-pager.

The renderer draws onto a canvas directly rather than using flowables, because
the page is a fixed grid of regions rather than a stream of paragraphs. Every
text-drawing helper returns the height it consumed, so a region can measure
itself before it commits - which is what makes the one-page guarantee testable
rather than hopeful.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.config import ASSETS_DIR
from app.utils.logging import get_logger

log = get_logger("layout")

# Candidate font files, in preference order. Open Sans first per the spec, then
# whatever the host actually has. Helvetica is a PDF base-14 font and always works.
_FONT_CANDIDATES: Tuple[Tuple[str, Sequence[str], Sequence[str]], ...] = (
    (
        "OpenSans",
        ("OpenSans-Regular.ttf", "OpenSans.ttf"),
        ("OpenSans-Bold.ttf", "OpenSans-SemiBold.ttf"),
    ),
    ("Arial", ("arial.ttf", "Arial.ttf"), ("arialbd.ttf", "Arial_Bold.ttf")),
    (
        "DejaVuSans",
        ("DejaVuSans.ttf",),
        ("DejaVuSans-Bold.ttf",),
    ),
)

_SEARCH_DIRS = (
    ASSETS_DIR / "fonts",
    Path("C:/Windows/Fonts"),
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/open-sans"),
    Path("/usr/share/fonts/truetype/msttcorefonts"),
    Path("/usr/share/fonts/TTF"),
    Path("/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
)

_registered: Optional[Tuple[str, str]] = None


def register_fonts() -> Tuple[str, str]:
    """Register the best available family and return ``(regular, bold)`` names.

    Falls back to Helvetica, which needs no file and is present in every PDF
    reader, so a bare container still renders correctly.
    """
    global _registered
    if _registered is not None:
        return _registered

    for family, regular_names, bold_names in _FONT_CANDIDATES:
        regular = _find(regular_names)
        bold = _find(bold_names)
        if not regular:
            continue
        try:
            pdfmetrics.registerFont(TTFont(family, str(regular)))
            bold_name = family
            if bold:
                bold_name = f"{family}-Bold"
                pdfmetrics.registerFont(TTFont(bold_name, str(bold)))
            _registered = (family, bold_name)
            log.debug("using font family %s", family)
            return _registered
        except Exception as exc:  # noqa: BLE001 - a broken font file must not be fatal
            log.debug("could not register %s: %s", family, exc)

    log.debug("no TrueType family found; falling back to Helvetica")
    _registered = ("Helvetica", "Helvetica-Bold")
    return _registered


def _find(names: Sequence[str]) -> Optional[Path]:
    for directory in _SEARCH_DIRS:
        if not directory.is_dir():
            continue
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


# ----------------------------------------------------------------------
@dataclass(frozen=True)
class Theme:
    """Typography and colour. The fitter produces scaled copies of this."""

    regular: str = "Helvetica"
    bold: str = "Helvetica-Bold"

    company: float = 20.0
    tagline: float = 8.5
    section_label: float = 6.6
    metric_label: float = 6.0
    metric_value: float = 12.0
    body: float = 8.4
    listing: float = 8.2
    footer: float = 6.8

    leading: float = 1.20
    section_gap: float = 10.0
    para_gap: float = 4.0

    ink: str = "#111820"
    muted: str = "#5C6673"
    rule: str = "#C9D1DA"
    accent: str = "#1F4E79"
    band: str = "#F4F6F8"
    flag: str = "#9B2C2C"

    def scaled(self, factor: float, gap_factor: float = 1.0) -> "Theme":
        """A copy with type scaled by ``factor`` and spacing by ``gap_factor``.

        Body and list text are floored at 7.5pt: the document contract forbids
        shrinking readable text to force a fit.
        """
        return replace(
            self,
            company=max(13.0, self.company * factor),
            tagline=max(6.5, self.tagline * factor),
            section_label=max(5.6, self.section_label * factor),
            metric_label=max(5.2, self.metric_label * factor),
            metric_value=max(8.5, self.metric_value * factor),
            body=max(7.5, self.body * factor),
            listing=max(7.5, self.listing * factor),
            footer=max(5.8, self.footer * factor),
            leading=max(1.06, self.leading * gap_factor),
            section_gap=max(4.0, self.section_gap * gap_factor),
            para_gap=max(1.6, self.para_gap * gap_factor),
        )

    def at_floor(self) -> bool:
        return self.body <= 7.5 and self.listing <= 7.5


def default_theme() -> Theme:
    regular, bold = register_fonts()
    return Theme(regular=regular, bold=bold)


# ----------------------------------------------------------------------
# Text measurement and drawing
# ----------------------------------------------------------------------
def wrap(text: str, font: str, size: float, width: float) -> List[str]:
    """Greedy word wrap. Over-long single words are broken rather than clipped."""
    words = (text or "").split()
    if not words:
        return []
    lines: List[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if pdfmetrics.stringWidth(trial, font, size) <= width or not current:
            if pdfmetrics.stringWidth(trial, font, size) > width and not current:
                lines.extend(_break_word(word, font, size, width))
                current = ""
                continue
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _break_word(word: str, font: str, size: float, width: float) -> List[str]:
    out, current = [], ""
    for char in word:
        if pdfmetrics.stringWidth(current + char, font, size) <= width or not current:
            current += char
        else:
            out.append(current)
            current = char
    if current:
        out.append(current)
    return out


def text_height(text: str, font: str, size: float, width: float, leading: float) -> float:
    return len(wrap(text, font, size, width)) * size * leading


def draw_text(
    canvas: Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    font: str,
    size: float,
    leading: float,
    colour: str,
) -> float:
    """Draw wrapped text with ``y`` as the top edge. Returns height consumed."""
    lines = wrap(text, font, size, width)
    if not lines:
        return 0.0
    canvas.setFont(font, size)
    canvas.setFillColor(HexColor(colour))
    step = size * leading
    cursor = y - size
    for line in lines:
        canvas.drawString(x, cursor, line)
        cursor -= step
    return len(lines) * step


def draw_line_of(
    canvas: Canvas, text: str, x: float, y: float, font: str, size: float, colour: str
) -> None:
    canvas.setFont(font, size)
    canvas.setFillColor(HexColor(colour))
    canvas.drawString(x, y, text)


def draw_right(
    canvas: Canvas, text: str, x: float, y: float, font: str, size: float, colour: str
) -> None:
    canvas.setFont(font, size)
    canvas.setFillColor(HexColor(colour))
    canvas.drawRightString(x, y, text)


def draw_centred(
    canvas: Canvas, text: str, x: float, y: float, font: str, size: float, colour: str
) -> None:
    canvas.setFont(font, size)
    canvas.setFillColor(HexColor(colour))
    canvas.drawCentredString(x, y, text)


def draw_rule(
    canvas: Canvas, x: float, y: float, width: float, colour: str, thickness: float = 0.5
) -> None:
    canvas.setStrokeColor(HexColor(colour))
    canvas.setLineWidth(thickness)
    canvas.line(x, y, x + width, y)


def draw_band(
    canvas: Canvas, x: float, y: float, width: float, height: float, colour: str
) -> None:
    canvas.setFillColor(HexColor(colour))
    canvas.rect(x, y, width, height, stroke=0, fill=1)


def section_label(
    canvas: Canvas, label: str, x: float, y: float, width: float, theme: Theme
) -> float:
    """A small-caps section heading with a hairline beneath. Returns height used."""
    canvas.setFont(theme.bold, theme.section_label)
    canvas.setFillColor(HexColor(theme.accent))
    canvas.drawString(x, y - theme.section_label, _spaced(label))
    rule_y = y - theme.section_label - 3.0
    draw_rule(canvas, x, rule_y, width, theme.rule, 0.4)
    return theme.section_label + 6.0


def _spaced(label: str) -> str:
    """Letter-spacing for small caps, done by insertion since ReportLab has no tracking."""
    return " ".join(label.upper())


def label_width(label: str, theme: Theme) -> float:
    return pdfmetrics.stringWidth(_spaced(label), theme.bold, theme.section_label)
