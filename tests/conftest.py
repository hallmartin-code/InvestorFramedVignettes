"""Shared fixtures: synthetic decks and a fake LLM, so tests never hit the API.

The fake serves a different canned payload per pass, keyed off the schema it is
handed - which also asserts, implicitly, that the analyzer calls the three
passes in the expected order with the expected schemas.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from app.analysis.llm_client import Attachment, LLMClient, LLMResult
from app.models.deck import Deck, Slide, Table


@pytest.fixture
def deck() -> Deck:
    return Deck(
        company="Testco",
        source_path="Testco_deck.pdf",
        source_format="pdf",
        slides=[
            Slide(slide_number=1, title="Testco", body_text="Cold chain telemetry"),
            Slide(
                slide_number=2,
                title="Problem",
                bullets=["18% of shipments spoil", "$2.4B annual write-off"],
            ),
            Slide(
                slide_number=3,
                title="Model",
                body_text="Sensors sold at cost; $40 per container per month.",
                tables=[Table(rows=[["Tier", "Price"], ["Base", "$40"]])],
            ),
            Slide(slide_number=4, title="Team", body_text="Two co-founders."),
        ],
    )


@pytest.fixture
def sample_pdf(tmp_path: Path) -> Path:
    """A tiny but genuine multi-page PDF with real text."""
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path / "sample_deck.pdf"
    canvas = Canvas(str(path), pagesize=(612, 792))
    for title, body in [
        ("Testco", "Cold chain telemetry for perishable freight"),
        ("Problem", "18% of shipments spoil, a $2.4B annual write-off"),
        ("Business Model", "Sensors at cost plus $40 per container per month"),
    ]:
        canvas.setFont("Helvetica-Bold", 24)
        canvas.drawString(72, 700, title)
        canvas.setFont("Helvetica", 12)
        canvas.drawString(72, 660, body)
        canvas.showPage()
    canvas.save()
    return path


@pytest.fixture
def sample_pptx(tmp_path: Path) -> Path:
    from pptx import Presentation

    path = tmp_path / "sample_deck.pptx"
    presentation = Presentation()
    for title, body in [
        ("Testco", "Cold chain telemetry"),
        ("Problem", "18% of shipments spoil"),
    ]:
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = body
        slide.notes_slide.notes_text_frame.text = f"Notes for {title}"
    presentation.save(str(path))
    return path


# ----------------------------------------------------------------------
# Canned replies, in the real wire shape
# ----------------------------------------------------------------------
def facts_reply() -> Dict[str, Any]:
    return {
        "company_name": "Testco",
        "one_sentence_description": "Cold chain telemetry for perishable freight.",
        "sector": "Logistics",
        "stage": "Seed",
        "problem": "18% of shipments spoil, a $2.4B annual write-off.",
        "solution": "Sensors reporting container temperature continuously.",
        "product": "A battery sensor and a monitoring dashboard.",
        "technology": "",
        "target_customer": "Freight forwarders",
        "business_model": "Sensors at cost plus $40 per container per month.",
        "revenue_model": "$40 per container per month",
        "market": ["TAM $4B"],
        "traction": ["Two pilots signed"],
        "customers": [],
        "unit_economics": ["$40 per container per month"],
        "regulatory": [],
        "ip": [],
        "competition": ["Incumbent Co"],
        "go_to_market": ["Direct sales"],
        "team": ["A. Founder, CEO"],
        "partnerships": [],
        "fundraise": ["$2M"],
        "milestones": [],
        "risks": [],
        "exit_context": [],
        "missing_information": ["Cap table", "Burn rate"],
        "evidence": [
            {
                "claim": "18% of shipments spoil",
                "source_slide": 2,
                "source_text": "18% of shipments spoil",
                "confidence": "high",
            },
            {
                "claim": "$40 per container per month",
                "source_slide": 3,
                "source_text": "$40 per container per month",
                "confidence": "high",
            },
            {
                # Deliberately cites a slide the deck does not have.
                "claim": "Phantom claim",
                "source_slide": 99,
                "source_text": "not on any slide",
                "confidence": "low",
            },
        ],
    }


def _candidate(name: str, dimension: str, evidence: float, slides: List[int]):
    return {
        "archetype": name,
        "dimension": dimension,
        "rationale": f"{name} fits because of the stated model.",
        "evidence_strength": evidence,
        "investor_relevance": 16,
        "distinctiveness": 11,
        "business_model_fit": 11,
        "traction_validation_fit": 6,
        "strategic_insight": 6,
        "supporting_slides": slides,
    }


def archetypes_reply() -> Dict[str, Any]:
    return {
        "candidates": [
            _candidate("Recurring Revenue Compounder", "business_model", 27, [3]),
            _candidate("Consumables Revenue Model", "business_model", 25, [3]),
            _candidate("Legacy Industry Digitization", "market", 23, [2]),
            _candidate("Data-Moat Business", "defensibility", 21, [1]),
            _candidate("Land-and-Expand SaaS", "growth", 19, [3]),
            _candidate("Strategic Acquisition Candidate", "strategic", 17, [4]),
            # Out-of-range citation, and a score above its weight.
            _candidate("Productivity Multiplier", "growth", 44, [99]),
        ],
        "coverage_note": "The deck supports business model and market; defensibility is thin.",
    }


def vignettes_reply(archetypes: Optional[List[str]] = None) -> Dict[str, Any]:
    names = archetypes or [
        "Recurring Revenue Compounder",
        "Legacy Industry Digitization",
        "Data-Moat Business",
        "Land-and-Expand SaaS",
        "Strategic Acquisition Candidate",
    ]
    return {
        "vignettes": [
            {
                "archetype_title": f"The {name.split()[0]} Angle",
                "epigraph": (
                    "Sell the sensor at cost; the monthly fee is where the business lives."
                ),
                "investment_thesis": (
                    "The deck describes sensors supplied at cost with revenue earned "
                    "through a $40 per-container monthly fee, which is a subscription "
                    "shape rather than a hardware sale. The analogy is a metered utility "
                    "installed inside someone else's freight: the hardware is the "
                    "connection charge and the monthly line is the business."
                ),
                "deck_cited_evidence": [
                    {
                        "element": "Unit pricing",
                        "evidence": "$40 per container per month, sensors supplied at cost",
                        "slides": [3],
                    },
                    {
                        "element": "Problem scale",
                        "evidence": "18% of shipments spoil, a $2.4B annual write-off",
                        "slides": [2],
                    },
                    {
                        "element": "Early traction",
                        "evidence": "Two pilots signed with freight forwarders",
                        "slides": [2],
                    },
                ],
                "return_model": (
                    "Revenue is recurring per container rather than per unit shipped, so "
                    "contracted revenue compounds with the installed base while hardware "
                    "cost stays flat. All figures are forward-looking."
                ),
                "gating_milestone": (
                    "Conversion of the two signed pilots into paying multi-container "
                    "contracts, which the deck does not date."
                ),
                "red_flag": (
                    "Revenue is entirely prospective: the deck shows two pilots and no "
                    "recognised revenue, and gives no renewal or churn history to support "
                    "the compounding assumption."
                ),
                "closing_ic_question": (
                    "What is renewal behaviour on the earliest pilot, and at what "
                    "container count does an account become profitable?"
                ),
                "confidence": "medium",
                "supporting_slides": [2, 3],
            }
            for name in names
        ]
    }


class FakeLLM(LLMClient):
    """Serves a canned reply per pass, recording what it was sent."""

    def __init__(
        self,
        facts: Optional[Dict[str, Any]] = None,
        archetypes: Optional[Dict[str, Any]] = None,
        vignettes: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._facts = facts if facts is not None else facts_reply()
        self._archetypes = archetypes if archetypes is not None else archetypes_reply()
        self._vignettes = vignettes
        self.prompts: List[str] = []
        self.labels: List[str] = []
        self.attachments: List[List[Attachment]] = []
        self.systems: List[str] = []

    def generate_structured(
        self,
        prompt: str,
        schema: Dict[str, Any],
        *,
        system: str = "",
        attachments: Optional[List[Attachment]] = None,
        label: str = "request",
    ) -> LLMResult:
        self.prompts.append(prompt)
        self.labels.append(label)
        self.systems.append(system)
        self.attachments.append(list(attachments or []))

        top = set(schema.get("properties", {}))
        if "candidates" in top:
            payload = self._archetypes
        elif "vignettes" in top:
            payload = self._vignettes if self._vignettes is not None else vignettes_reply()
        else:
            payload = self._facts

        return LLMResult(
            payload=json.loads(json.dumps(payload)),
            input_tokens=1000,
            output_tokens=200,
            model="fake",
        )


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()
