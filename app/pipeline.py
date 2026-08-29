"""The end-to-end pipeline: deck file in, vignette one-pager out, result emailed."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.analysis.analyzer import analyze
from app.analysis.llm_client import AnthropicClient, LLMClient
from app.config import EmailSettings, Settings
from app.ingestion import load_deck
from app.models.deck import Deck
from app.models.analysis import Analysis
from app.notifications.emailer import EmailOutcome, send_result_email
from app.output.docx_generator import generate_docx
from app.utils.logging import get_logger

log = get_logger("pipeline")


@dataclass
class Result:
    deck: Deck
    analysis: Analysis
    doc_path: Path
    json_path: Optional[Path] = None
    email: EmailOutcome = None  # type: ignore[assignment]


def slug(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name or "").strip("_")
    return (cleaned or "company")[:60]


def run(
    deck_path: str | Path,
    output_dir: str | Path = "output",
    *,
    settings: Optional[Settings] = None,
    email_settings: Optional[EmailSettings] = None,
    client: Optional[LLMClient] = None,
    write_json: bool = True,
    send_email: bool = True,
    email_to: str = "",
    basename: Optional[str] = None,
) -> Result:
    """Ingest, analyse, render, and report. Raises only on unrecoverable failure.

    Emailing is deliberately last and deliberately non-fatal: the artefacts are
    already on disk by the time it runs, so a delivery problem is reported
    rather than raised.
    """
    settings = settings or Settings.from_env()
    output_dir = Path(output_dir)

    deck = load_deck(deck_path)
    log.info("loaded %s: %s slides", Path(deck.source_path).name, deck.slide_count)

    client = client or AnthropicClient(settings)
    analysis = analyze(deck, client, settings=settings, attach_source=settings.attach_pdf)

    stem = basename or slug(analysis.display_name())
    doc_path = generate_docx(analysis, output_dir / f"{stem}_vignettes.docx")

    json_path = None
    if write_json:
        json_path = output_dir / f"{stem}_vignettes.json"
        json_path.write_text(
            json.dumps(analysis.model_dump(mode="json"), indent=2), encoding="utf-8"
        )
        log.info("wrote %s", json_path)

    email_settings = email_settings or EmailSettings.from_env()
    if not send_email:
        outcome = EmailOutcome(skipped="disabled for this run")
    else:
        extras = [json_path] if (email_settings.attach_json and json_path) else []
        outcome = send_result_email(
            analysis,
            doc_path,
            to=email_to,
            config=email_settings,
            extra_attachments=extras,
        )
    log.info("%s", outcome.summary())

    return Result(
        deck=deck,
        analysis=analysis,
        doc_path=doc_path,
        json_path=json_path,
        email=outcome,
    )
