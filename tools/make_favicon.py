#!/usr/bin/env python3
"""Generate the favicon set from the TEN Capital mark.

The mark is three arcs forming a broken ring - coral upper-left, amber right,
teal bottom - each with rounded ends, with three filled dots inside. Geometry
lives here rather than in a binary so the icon can be regenerated at any size
and the brand colours stay tied to the same tokens the page uses.

    python tools/make_favicon.py

Writes into web/static/: favicon.svg, favicon.png (and the 16/32/192/512
PNG sizes), favicon.ico and apple-touch-icon.png.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw

STATIC = Path(__file__).resolve().parents[1] / "web" / "static"

# Brand tokens, identical to the CSS custom properties in web/pages.py.
CORAL = "#EE5A4E"
AMBER = "#F3A22A"
TEAL = "#35BEBB"

# Geometry on a 100x100 viewBox, centred at (50, 50).
CENTRE = 50.0
RING_RADIUS = 37.0
RING_WIDTH = 11.0
DOT_RADIUS = 9.5
DOT_ORBIT = 16.5
# Ring inner edge sits at 31.5 and the dots reach 26.0, so they read as three
# separate marks inside the ring rather than fusing with it at small sizes.

# Angles are degrees clockwise from 12 o'clock.
# (start, end, colour) - each arc sweeps clockwise from start to end.
ARCS: Tuple[Tuple[float, float, str], ...] = (
    (255.0, 5.0, CORAL),  # left and over the top
    (20.0, 130.0, AMBER),  # upper-right down the right side
    (145.0, 245.0, TEAL),  # across the bottom
)

# (angle, colour) for the three inner dots.
DOTS: Tuple[Tuple[float, str], ...] = (
    (320.0, CORAL),
    (85.0, AMBER),
    (205.0, TEAL),
)


def point(angle_deg: float, radius: float) -> Tuple[float, float]:
    """Cartesian point for an angle measured clockwise from north."""
    rad = math.radians(angle_deg)
    return (CENTRE + radius * math.sin(rad), CENTRE - radius * math.cos(rad))


def sweep(start: float, end: float) -> float:
    """Clockwise sweep in degrees, handling the wrap through 0."""
    return (end - start) % 360.0


# ----------------------------------------------------------------------
# SVG - the primary favicon: crisp at every size, and tiny.
# ----------------------------------------------------------------------
def build_svg() -> str:
    paths: List[str] = []
    for start, end, colour in ARCS:
        x0, y0 = point(start, RING_RADIUS)
        x1, y1 = point(end, RING_RADIUS)
        large = 1 if sweep(start, end) > 180 else 0
        paths.append(
            f'  <path d="M {x0:.2f} {y0:.2f} '
            f'A {RING_RADIUS:.0f} {RING_RADIUS:.0f} 0 {large} 1 {x1:.2f} {y1:.2f}" '
            f'stroke="{colour}" stroke-width="{RING_WIDTH:.0f}" '
            f'stroke-linecap="round" fill="none"/>'
        )
    for angle, colour in DOTS:
        cx, cy = point(angle, DOT_ORBIT)
        paths.append(
            f'  <circle cx="{cx:.2f}" cy="{cy:.2f}" r="{DOT_RADIUS:.0f}" fill="{colour}"/>'
        )
    body = "\n".join(paths)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" '
        'role="img" aria-label="TEN Capital Network">\n'
        f"{body}\n"
        "</svg>\n"
    )


# ----------------------------------------------------------------------
# Raster - for the .ico and the Apple touch icon.
# ----------------------------------------------------------------------
def render(size: int, supersample: int = 8, background: str | None = None) -> Image.Image:
    """Draw the mark at ``size`` px, supersampled then reduced for clean edges."""
    scale = size * supersample / 100.0
    canvas = size * supersample
    mode = "RGB" if background else "RGBA"
    image = Image.new(mode, (canvas, canvas), background or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    width = RING_WIDTH * scale
    box = [
        (CENTRE - RING_RADIUS) * scale,
        (CENTRE - RING_RADIUS) * scale,
        (CENTRE + RING_RADIUS) * scale,
        (CENTRE + RING_RADIUS) * scale,
    ]

    for start, end, colour in ARCS:
        # Pillow measures from 3 o'clock; our angles are from 12 o'clock.
        draw.arc(box, start - 90, end - 90, fill=colour, width=int(round(width)))
        # Pillow has no round line cap, so cap each end with a disc.
        for angle in (start, end):
            cx, cy = point(angle, RING_RADIUS)
            r = width / 2
            draw.ellipse(
                [cx * scale - r, cy * scale - r, cx * scale + r, cy * scale + r], fill=colour
            )

    for angle, colour in DOTS:
        cx, cy = point(angle, DOT_ORBIT)
        r = DOT_RADIUS * scale
        draw.ellipse(
            [cx * scale - r, cy * scale - r, cx * scale + r, cy * scale + r], fill=colour
        )

    return image.resize((size, size), Image.LANCZOS)


# PNG sizes worth shipping. 16 and 32 are what desktop browsers actually draw
# in a tab; 192 and 512 are what Android uses for a home-screen shortcut.
PNG_SIZES: Tuple[int, ...] = (16, 32, 192, 512)


def main() -> None:
    STATIC.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []

    svg = STATIC / "favicon.svg"
    svg.write_text(build_svg(), encoding="utf-8")
    written.append(svg)

    # Transparent PNGs: a tab strip may be light or dark, and the mark reads on
    # both. Only the iOS icon gets a baked background.
    for size in PNG_SIZES:
        path = STATIC / f"favicon-{size}x{size}.png"
        render(size).save(path, format="PNG", optimize=True)
        written.append(path)

    # The plain name, for anything that expects exactly /favicon.png.
    plain = STATIC / "favicon.png"
    render(32).save(plain, format="PNG", optimize=True)
    written.append(plain)

    # Multi-resolution .ico for older browsers and pinned tabs.
    ico = STATIC / "favicon.ico"
    render(64).save(ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    written.append(ico)

    # iOS home-screen icons are composited on black if left transparent.
    apple = STATIC / "apple-touch-icon.png"
    render(180, background="#0B1526").save(apple, format="PNG", optimize=True)
    written.append(apple)

    for path in written:
        print(f"wrote {path.relative_to(STATIC.parents[1])} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
