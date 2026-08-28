"""Normalised intermediate representation of a pitch deck.

Every downstream stage - fact extraction, archetype scoring, grounding
validation - reads this structure and nothing else, so a PDF deck and a PPTX
deck are indistinguishable once ingested.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Table(BaseModel):
    """A table lifted from a slide, kept as rows of cell strings."""

    rows: List[List[str]] = Field(default_factory=list)

    def to_text(self) -> str:
        return "\n".join(" | ".join(c for c in row if c) for row in self.rows if any(row))


class Slide(BaseModel):
    slide_number: int
    title: str = ""
    body_text: str = ""
    bullets: List[str] = Field(default_factory=list)
    tables: List[Table] = Field(default_factory=list)
    metrics: List[str] = Field(default_factory=list)
    notes: str = ""
    chart_labels: List[str] = Field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return not any(
            (
                self.title.strip(),
                self.body_text.strip(),
                self.bullets,
                self.notes.strip(),
                self.chart_labels,
                [t for t in self.tables if t.rows],
            )
        )

    def to_text(self) -> str:
        """A flat rendering of the slide, used for prompts and grounding checks."""
        parts: List[str] = [f"--- Slide {self.slide_number} ---"]
        if self.title:
            parts.append(f"Title: {self.title}")
        if self.body_text:
            parts.append(self.body_text)
        for bullet in self.bullets:
            parts.append(f"- {bullet}")
        for table in self.tables:
            text = table.to_text()
            if text:
                parts.append(f"[table]\n{text}")
        if self.chart_labels:
            parts.append("[chart labels] " + "; ".join(self.chart_labels))
        if self.notes:
            parts.append(f"[speaker notes] {self.notes}")
        return "\n".join(parts)


class Deck(BaseModel):
    company: str = ""
    source_path: str = ""
    source_format: str = ""
    slides: List[Slide] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @property
    def slide_count(self) -> int:
        return len(self.slides)

    @property
    def text_slide_count(self) -> int:
        return sum(1 for s in self.slides if not s.is_empty)

    @property
    def total_characters(self) -> int:
        return sum(len(s.to_text()) for s in self.slides)

    def slide(self, number: int) -> Optional[Slide]:
        return next((s for s in self.slides if s.slide_number == number), None)

    def to_text(self, max_chars: Optional[int] = None) -> str:
        text = "\n\n".join(s.to_text() for s in self.slides if not s.is_empty)
        if max_chars is not None and len(text) > max_chars:
            text = text[:max_chars] + "\n\n[deck text truncated]"
        return text

    def searchable_text(self) -> str:
        """Lowercased, whitespace-normalised deck text for grounding lookups."""
        return normalise(self.to_text())


def normalise(text: str) -> str:
    """Collapse whitespace and lowercase, so string containment checks are stable."""
    return re.sub(r"\s+", " ", text or "").strip().lower()
