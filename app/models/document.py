"""The filled one-pager: every slot from the structure contract, with provenance.

Each field carries the evidence envelope defined in
``app/output/document_structure.py`` - value, confidence, source slides and an
optional note - so the renderer can distinguish "the deck said X" from "the
deck did not say", and print the latter as *Not stated* rather than guessing.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel, Field as PydanticField

T = TypeVar("T")


class TractionMetric(BaseModel):
    label: str = ""
    value: str = ""
    period: str = ""
    source_slide: Optional[int] = None


class TeamMember(BaseModel):
    name: str = ""
    role: str = ""
    background: str = ""


class Field(BaseModel, Generic[T]):
    """One extracted slot and everything known about where it came from."""

    value: Optional[T] = None
    confidence: float = 0.0
    source_slides: List[int] = PydanticField(default_factory=list)
    note: Optional[str] = None

    @property
    def known(self) -> bool:
        if self.value is None:
            return False
        if isinstance(self.value, (list, str)) and len(self.value) == 0:
            return False
        return True

    @property
    def flagged(self) -> bool:
        """Below the confidence threshold the footer caveat counts."""
        return self.known and self.confidence < 0.60

    def slide_citation(self) -> str:
        if not self.source_slides:
            return ""
        slides = sorted(set(self.source_slides))
        return f"Slide{'s' if len(slides) > 1 else ''} {', '.join(str(s) for s in slides)}"


def _empty() -> Field:
    return Field()


class Provenance(BaseModel):
    source_filename: str = ""
    source_page_count: int = 0
    extracted_at: str = PydanticField(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    cached: bool = False
    ingest_warnings: List[str] = PydanticField(default_factory=list)
    truncations: List[str] = PydanticField(default_factory=list)


class Document(BaseModel):
    """The complete one-pager data record."""

    # -- identity
    company_name: Field[str] = PydanticField(default_factory=_empty)
    tagline: Field[str] = PydanticField(default_factory=_empty)
    website: Field[str] = PydanticField(default_factory=_empty)
    stage: Field[str] = PydanticField(default_factory=_empty)
    sector: Field[str] = PydanticField(default_factory=_empty)
    sub_sector: Field[str] = PydanticField(default_factory=_empty)
    hq_location: Field[str] = PydanticField(default_factory=_empty)
    founded_year: Field[int] = PydanticField(default_factory=_empty)

    # -- deal strip
    raise_amount_usd: Field[float] = PydanticField(default_factory=_empty)
    pre_money_valuation_usd: Field[float] = PydanticField(default_factory=_empty)
    instrument: Field[str] = PydanticField(default_factory=_empty)
    amount_committed_usd: Field[float] = PydanticField(default_factory=_empty)
    close_date: Field[str] = PydanticField(default_factory=_empty)
    min_check_usd: Field[float] = PydanticField(default_factory=_empty)

    # -- narrative (left column)
    problem: Field[str] = PydanticField(default_factory=_empty)
    solution: Field[str] = PydanticField(default_factory=_empty)
    business_model: Field[str] = PydanticField(default_factory=_empty)
    go_to_market: Field[str] = PydanticField(default_factory=_empty)
    use_of_funds: Field[List[str]] = PydanticField(default_factory=_empty)

    # -- evidence (right column)
    traction_metrics: Field[List[TractionMetric]] = PydanticField(default_factory=_empty)
    tam_usd: Field[float] = PydanticField(default_factory=_empty)
    sam_usd: Field[float] = PydanticField(default_factory=_empty)
    som_usd: Field[float] = PydanticField(default_factory=_empty)
    market_note: Field[str] = PydanticField(default_factory=_empty)
    team: Field[List[TeamMember]] = PydanticField(default_factory=_empty)
    competitors: Field[List[str]] = PydanticField(default_factory=_empty)
    differentiation: Field[str] = PydanticField(default_factory=_empty)

    # -- assessment band
    key_strengths: Field[List[str]] = PydanticField(default_factory=_empty)
    key_risks: Field[List[str]] = PydanticField(default_factory=_empty)
    missing_information: Field[List[str]] = PydanticField(default_factory=_empty)

    provenance: Provenance = PydanticField(default_factory=Provenance)

    # ------------------------------------------------------------------
    def field(self, field_id: str) -> Field:
        value = getattr(self, field_id, None)
        return value if isinstance(value, Field) else Field()

    def fields(self) -> Dict[str, Field]:
        return {
            name: value
            for name, value in ((n, getattr(self, n)) for n in self.__class__.model_fields)
            if isinstance(value, Field)
        }

    def flagged_fields(self) -> List[str]:
        """Known values whose confidence fell below the flag threshold."""
        return [name for name, f in self.fields().items() if f.flagged]

    def known_count(self) -> int:
        return sum(1 for f in self.fields().values() if f.known)

    def display_name(self) -> str:
        return (self.company_name.value or "").strip() or "Unnamed company"

    def all_source_slides(self) -> List[int]:
        slides: set = set()
        for f in self.fields().values():
            slides.update(f.source_slides)
        return sorted(slides)


# ----------------------------------------------------------------------
def coerce_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normalise a model reply into the shape :class:`Document` validates.

    Two things the model does inconsistently and cheaply: it sometimes returns
    a bare value instead of the envelope, and it sometimes sends a currency as
    a formatted string. Both are repaired here rather than being rejected.
    """
    out: Dict[str, Any] = {}
    numeric = {
        "raise_amount_usd",
        "pre_money_valuation_usd",
        "amount_committed_usd",
        "min_check_usd",
        "tam_usd",
        "sam_usd",
        "som_usd",
        "founded_year",
    }

    for key, raw in (payload or {}).items():
        if key == "provenance":
            out[key] = raw
            continue
        envelope = raw if isinstance(raw, dict) and "value" in raw else {"value": raw}
        value = envelope.get("value")

        # The schema cannot express nullability, so absence arrives as "".
        if isinstance(value, str) and not value.strip():
            value = None

        if key in numeric and isinstance(value, str):
            value = _parse_money(value)

        if isinstance(value, list):
            value = [_clean_item(item) for item in value]
            value = [item for item in value if item not in (None, "", {})]

        slides = envelope.get("source_slides") or []
        if isinstance(slides, int):
            slides = [slides]

        note = envelope.get("note")
        if isinstance(note, str) and not note.strip():
            note = None

        out[key] = {
            "value": value,
            "confidence": _clamp(envelope.get("confidence", 0.0)),
            "source_slides": [s for s in slides if isinstance(s, int) and s > 0],
            "note": note,
        }
    return out


def _clean_item(item: Any) -> Any:
    """Blank out the empty-string placeholders inside list items."""
    if isinstance(item, str):
        return item.strip() or None
    if isinstance(item, dict):
        # Item sub-fields stay as strings - "" is their absent form.
        cleaned = {k: v.strip() if isinstance(v, str) else v for k, v in item.items()}
        # source_slide 0 is the "unknown" sentinel from the schema.
        if cleaned.get("source_slide") in (0, ""):
            cleaned["source_slide"] = None
        # An item with no substantive content is dropped by the caller.
        if not any(v for k, v in cleaned.items() if k != "source_slide"):
            return {}
        return cleaned
    return item


def _clamp(raw: Any) -> float:
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, value))


def _parse_money(text: str) -> Optional[float]:
    """'$4.5M' -> 4500000.0. Returns None when there is no number to read."""
    import re

    cleaned = (text or "").replace(",", "").strip()
    match = re.search(r"(\d+(?:\.\d+)?)\s*([kmb])?", cleaned, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    scale = {"k": 1e3, "m": 1e6, "b": 1e9}.get((match.group(2) or "").lower(), 1.0)
    return amount * scale
