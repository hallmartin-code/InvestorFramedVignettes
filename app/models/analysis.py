"""The analysis record: the facts the deck supplies, and the five vignettes built on them.

The two halves are deliberately separate types. :class:`CompanyProfile` is what
the deck *says* - established before any framing, so the vignettes have
something concrete to be checked against. :class:`Vignette` is investor
interpretation, and every one of its evidence bullets carries the slides it
came from.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field as PydanticField

CONFIDENCE_LEVELS = ("high", "medium", "low")


# ----------------------------------------------------------------------
# What the deck says
# ----------------------------------------------------------------------
class Evidence(BaseModel):
    """One traceable claim lifted from the deck."""

    claim: str = ""
    source_slide: Optional[int] = None
    source_text: str = ""
    confidence: str = "medium"


class CompanyProfile(BaseModel):
    """The fact model. Empty fields mean the deck did not say, and stay empty."""

    company_name: str = ""
    one_sentence_description: str = ""
    sector: str = ""
    stage: str = ""
    problem: str = ""
    solution: str = ""
    product: str = ""
    technology: str = ""
    target_customer: str = ""
    business_model: str = ""
    revenue_model: str = ""
    market: List[str] = PydanticField(default_factory=list)
    traction: List[str] = PydanticField(default_factory=list)
    customers: List[str] = PydanticField(default_factory=list)
    unit_economics: List[str] = PydanticField(default_factory=list)
    regulatory: List[str] = PydanticField(default_factory=list)
    ip: List[str] = PydanticField(default_factory=list)
    competition: List[str] = PydanticField(default_factory=list)
    go_to_market: List[str] = PydanticField(default_factory=list)
    team: List[str] = PydanticField(default_factory=list)
    partnerships: List[str] = PydanticField(default_factory=list)
    fundraise: List[str] = PydanticField(default_factory=list)
    milestones: List[str] = PydanticField(default_factory=list)
    risks: List[str] = PydanticField(default_factory=list)
    exit_context: List[str] = PydanticField(default_factory=list)
    evidence: List[Evidence] = PydanticField(default_factory=list)
    missing_information: List[str] = PydanticField(default_factory=list)

    def populated_fields(self) -> List[str]:
        filled = []
        for name in self.__class__.model_fields:
            if name in ("evidence", "missing_information"):
                continue
            if getattr(self, name):
                filled.append(name)
        return filled

    def for_prompt(self) -> Dict[str, Any]:
        """The profile as a dict, with absent fields named explicitly."""
        data = self.model_dump(exclude={"evidence"})
        populated = set(self.populated_fields())
        data["_absent_from_deck"] = [
            name
            for name in self.__class__.model_fields
            if name not in ("evidence", "missing_information") and name not in populated
        ]
        return data


# ----------------------------------------------------------------------
# Investor framing
# ----------------------------------------------------------------------
class ArchetypeCandidate(BaseModel):
    """A candidate frame with the six component scores from the brief."""

    archetype: str = ""
    dimension: str = "other"
    rationale: str = ""
    evidence_strength: float = 0.0  # /30
    investor_relevance: float = 0.0  # /20
    distinctiveness: float = 0.0  # /15
    business_model_fit: float = 0.0  # /15
    traction_validation_fit: float = 0.0  # /10
    strategic_insight: float = 0.0  # /10
    supporting_slides: List[int] = PydanticField(default_factory=list)
    selected: bool = False

    @property
    def total(self) -> float:
        return round(
            self.evidence_strength
            + self.investor_relevance
            + self.distinctiveness
            + self.business_model_fit
            + self.traction_validation_fit
            + self.strategic_insight,
            1,
        )


class EvidenceRow(BaseModel):
    """One row of the ELEMENT / EVIDENCE FROM DECK table."""

    element: str = ""
    evidence: str = ""
    slides: List[int] = PydanticField(default_factory=list)


class Vignette(BaseModel):
    """One investor frame, in the eight printed parts of the document contract."""

    number: int = 0
    # The evocative name that prints, and the standard archetype it maps to.
    archetype_title: str = ""
    archetype: str = ""
    epigraph: str = ""
    investment_thesis: str = ""
    deck_cited_evidence: List[EvidenceRow] = PydanticField(default_factory=list)
    return_model: str = ""
    gating_milestone: str = ""
    red_flag: str = ""
    closing_ic_question: str = ""
    confidence: str = "medium"
    dimension: str = "other"
    supporting_slides: List[int] = PydanticField(default_factory=list)
    score: float = 0.0

    @property
    def title(self) -> str:
        """What the page prints: the evocative name, or the standard label."""
        return (self.archetype_title or self.archetype).strip()

    def prose_parts(self) -> List[str]:
        return [
            self.investment_thesis,
            self.return_model,
            self.gating_milestone,
            self.red_flag,
            self.closing_ic_question,
        ]

    def word_count(self) -> int:
        text = " ".join(
            [self.epigraph] + self.prose_parts()
            + [f"{r.element} {r.evidence}" for r in self.deck_cited_evidence]
        )
        return len(text.split())

    def source_note(self) -> str:
        slides = sorted(set(self.supporting_slides))
        if not slides:
            return ""
        plural = "s" if len(slides) > 1 else ""
        return f"Source: Slide{plural} {', '.join(str(s) for s in slides)}"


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


class Analysis(BaseModel):
    """The complete record: facts, the candidates considered, the five chosen."""

    profile: CompanyProfile = PydanticField(default_factory=CompanyProfile)
    candidates: List[ArchetypeCandidate] = PydanticField(default_factory=list)
    vignettes: List[Vignette] = PydanticField(default_factory=list)
    coverage_note: str = ""
    validation_notes: List[str] = PydanticField(default_factory=list)
    provenance: Provenance = PydanticField(default_factory=Provenance)

    # -- convenience --------------------------------------------------
    def display_name(self) -> str:
        return (self.profile.company_name or "").strip() or "Unnamed company"

    def description(self) -> str:
        return (self.profile.one_sentence_description or "").strip()

    def dimensions_covered(self) -> List[str]:
        seen: List[str] = []
        for v in self.vignettes:
            if v.dimension not in seen:
                seen.append(v.dimension)
        return seen

    def all_source_slides(self) -> List[int]:
        slides: set = set()
        for v in self.vignettes:
            slides.update(v.supporting_slides)
        return sorted(slides)

    def low_confidence(self) -> List[str]:
        return [v.title for v in self.vignettes if v.confidence == "low"]
