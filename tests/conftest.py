"""Shared fixtures: synthetic decks and a fake LLM, so tests never hit the API."""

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
    for index, (title, body) in enumerate(
        [
            ("Testco", "Cold chain telemetry for perishable freight"),
            ("Problem", "18% of shipments spoil, a $2.4B annual write-off"),
            ("Business Model", "Sensors at cost plus $40 per container per month"),
        ]
    ):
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
    from pptx.util import Inches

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


class FakeLLM(LLMClient):
    """Returns a canned reply in the real wire shape, recording what it was sent."""

    def __init__(self, payload: Optional[Dict[str, Any]] = None) -> None:
        self.payload = payload if payload is not None else default_reply()
        self.prompts: List[str] = []
        self.schemas: List[Dict[str, Any]] = []
        self.attachments: List[List[Attachment]] = []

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
        self.schemas.append(schema)
        self.attachments.append(list(attachments or []))
        return LLMResult(
            payload=json.loads(json.dumps(self.payload)),
            input_tokens=1000,
            output_tokens=200,
            model="fake",
        )


def default_reply() -> Dict[str, Any]:
    """A reply covering the interesting cases: values, blanks, and a bad citation."""
    from app.analysis.schemas import extraction_field_ids

    fields: Dict[str, Any] = {}
    for field_id in extraction_field_ids():
        fields[field_id] = ""
    fields.update(
        {
            "company_name": "Testco",
            "tagline": "Cold chain telemetry",
            "sector": "Logistics",
            "stage": "Seed",
            "problem": "18% of shipments spoil, a $2.4B annual write-off.",
            "solution": "Sensors reporting container temperature continuously.",
            "business_model": "Sensors at cost plus $40 per container per month.",
            "raise_amount_usd": "2000000",
            "tam_usd": "4000000000",
            "use_of_funds": ["Hardware", "Sales"],
            "key_strengths": ["Named pilot customer", "Low hardware cost", "Recurring revenue"],
            "key_risks": ["Pre-revenue", "Hardware supply", "Unproven churn"],
            "missing_information": ["Cap table", "Burn rate", "Churn history"],
            "team": [{"name": "A. Founder", "role": "CEO", "background": "10 yrs freight"}],
            "traction_metrics": [
                {"label": "Pilots", "value": "Two pilots signed", "period": "2026", "source_slide": 2}
            ],
            "competitors": ["Incumbent Co"],
        }
    )
    evidence = [
        {"field": "company_name", "confidence": 0.95, "source_slides": [1], "note": ""},
        {"field": "problem", "confidence": 0.9, "source_slides": [2], "note": ""},
        {"field": "business_model", "confidence": 0.88, "source_slides": [3], "note": ""},
        {"field": "raise_amount_usd", "confidence": 0.8, "source_slides": [3], "note": ""},
        # Deliberately cites a slide the deck does not have.
        {"field": "tam_usd", "confidence": 0.9, "source_slides": [99], "note": ""},
        {"field": "stage", "confidence": 0.5, "source_slides": [1], "note": "Inferred."},
        {"field": "tagline", "confidence": 0.9, "source_slides": [1], "note": ""},
        {"field": "sector", "confidence": 0.9, "source_slides": [1], "note": ""},
        {"field": "solution", "confidence": 0.9, "source_slides": [1], "note": ""},
        {"field": "use_of_funds", "confidence": 0.8, "source_slides": [3], "note": ""},
        {"field": "team", "confidence": 0.9, "source_slides": [4], "note": ""},
        {"field": "traction_metrics", "confidence": 0.8, "source_slides": [2], "note": ""},
        {"field": "competitors", "confidence": 0.7, "source_slides": [3], "note": ""},
        {"field": "key_strengths", "confidence": 0.8, "source_slides": [2], "note": ""},
        {"field": "key_risks", "confidence": 0.8, "source_slides": [2], "note": ""},
        {"field": "missing_information", "confidence": 0.8, "source_slides": [2], "note": ""},
    ]
    return {"fields": fields, "evidence": evidence}


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()
