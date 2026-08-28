"""Text helpers shared by ingestion, validation and rendering."""

from __future__ import annotations

import re
from typing import Iterable, List, Optional

# Numbers as they appear in decks: 1,200 / $4.5M / 87% / 3.2x / 2027
NUMBER_RE = re.compile(
    r"(?<![\w.])"
    r"(?:\$|usd\s*|€|£)?"
    r"\d+(?:,\d{3})*(?:\.\d+)?"
    r"\s*(?:%|percent|bn|billion|mm|m\b|k\b|x\b|hrs?|months?|years?)?",
    re.IGNORECASE,
)

BULLET_PREFIX_RE = re.compile(r"^\s*(?:[\u2022\u25AA\u25CF\u2043\u2013\u2014\-\*\u00B7o]|\d+[.)])\s+")

# Section 21: promotional vocabulary an investment professional would not write.
PROMOTIONAL_TERMS = (
    "revolutionary",
    "game-changing",
    "game changing",
    "world-class",
    "world class",
    "unprecedented",
    "guaranteed",
    "dominant",
    "massive opportunity",
    "best-in-class",
    "cutting-edge",
    "disruptive innovation",
    "no competition",
    "sure thing",
)

HEDGE_PHRASES = (
    "the deck suggests",
    "the deck indicates",
    "the deck states",
    "the deck does not",
    "this could resemble",
    "could resemble",
    "based on the stated",
    "if validated",
    "appears to",
    "resembles",
    "may ",
    "could ",
    "would ",
    "the company reports",
    "per the deck",
)


def squash(text: str) -> str:
    """Collapse all runs of whitespace into single spaces."""
    return re.sub(r"\s+", " ", text or "").strip()


def normalise(text: str) -> str:
    return squash(text).lower()


def strip_bullet_prefix(line: str) -> str:
    return BULLET_PREFIX_RE.sub("", line or "").strip()


def split_lines(text: str) -> List[str]:
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


def looks_like_bullet(line: str) -> bool:
    return bool(BULLET_PREFIX_RE.match(line or ""))


def extract_numbers(text: str) -> List[str]:
    """Every numeric token in the text, normalised for comparison."""
    out: List[str] = []
    for match in NUMBER_RE.finditer(text or ""):
        token = squash(match.group(0))
        if re.search(r"\d", token):
            out.append(token)
    return out


def digits_only(token: str) -> str:
    """The bare digit sequence of a numeric token, e.g. '$4.5M' -> '4.5'."""
    match = re.search(r"\d[\d,]*(?:\.\d+)?", token or "")
    if not match:
        return ""
    return match.group(0).replace(",", "")


def sentence_split(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", squash(text))
    return [p for p in parts if p]


def word_count(text: str) -> int:
    return len(squash(text).split())


def truncate_words(text: str, limit: int) -> str:
    """Trim to ``limit`` words at a sentence boundary where one is close."""
    words = squash(text).split()
    if len(words) <= limit:
        return squash(text)
    clipped = " ".join(words[:limit])
    # Prefer ending on a complete sentence if we lose little by doing so.
    last_stop = max(clipped.rfind("."), clipped.rfind("?"), clipped.rfind("!"))
    if last_stop > 0 and last_stop >= len(clipped) * 0.6:
        return clipped[: last_stop + 1]
    return clipped.rstrip(",;: ") + "."


def contains_any(haystack: str, needles: Iterable[str]) -> Optional[str]:
    low = normalise(haystack)
    for needle in needles:
        if needle in low:
            return needle
    return None


def has_hedge(text: str) -> bool:
    return contains_any(text, HEDGE_PHRASES) is not None


def find_promotional(text: str) -> Optional[str]:
    return contains_any(text, PROMOTIONAL_TERMS)


def title_case_label(text: str) -> str:
    """Archetype labels render in small caps; keep acronyms intact."""
    return squash(text)
