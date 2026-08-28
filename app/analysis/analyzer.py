"""The analysis pass: deck in, filled :class:`Document` out.

One schema-constrained call to Claude. The reply is validated against the
document contract before anything reaches the renderer, and the source PDF is
attached alongside the extracted text so chart-only and image-only slides are
still readable.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.analysis.llm_client import Attachment, LLMClient, LLMError
from app.analysis.schemas import document_schema, merge_reply
from app.config import Settings
from app.models.deck import Deck
from app.models.document import Document, Provenance, coerce_payload
from app.output import document_structure as ds
from app.utils.logging import get_logger

log = get_logger("analysis")

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "extraction.txt"

MAX_DECK_CHARS = 120_000

# Claude Opus 5 list pricing, USD per million tokens.
PRICE_IN_PER_MTOK = 5.00
PRICE_OUT_PER_MTOK = 25.00


def analyze(
    deck: Deck,
    client: LLMClient,
    *,
    settings: Optional[Settings] = None,
    attach_source: bool = True,
) -> Document:
    """Run the extraction and return a validated document record."""
    settings = settings or Settings.from_env()
    system = PROMPT_PATH.read_text(encoding="utf-8")
    prompt = _build_prompt(deck)
    attachments = _attachments(deck) if attach_source else []

    log.info("analysing %s slides with %s", deck.slide_count, settings.model)
    result = client.generate_structured(
        prompt,
        document_schema(),
        system=system,
        attachments=attachments,
        label="deck analysis",
    )

    document = _to_document(merge_reply(result.payload), deck)
    document.provenance = _provenance(deck, result, settings, attachments)
    _post_validate(document, deck)

    log.info(
        "extracted %s of %s slots (%s below confidence threshold)",
        document.known_count(),
        len(document.fields()),
        len(document.flagged_fields()),
    )
    return document


# ----------------------------------------------------------------------
def _build_prompt(deck: Deck) -> str:
    header = [
        f"Pitch deck: {Path(deck.source_path).name}",
        f"Format: {deck.source_format.upper()}",
        f"Slides: {deck.slide_count} ({deck.text_slide_count} carry extractable text)",
    ]
    if deck.metadata:
        header.append(f"Document metadata: {json.dumps(deck.metadata)[:400]}")

    blank = [s.slide_number for s in deck.slides if s.is_empty]
    if blank:
        header.append(
            "Slides with no extractable text - read these from the attached PDF if one is "
            f"present, otherwise treat them as unknown: {blank}"
        )

    return (
        "\n".join(header)
        + "\n\nEXTRACTED DECK TEXT\n"
        + "=" * 60
        + "\n"
        + deck.to_text(MAX_DECK_CHARS)
        + "\n"
        + "=" * 60
        + "\n\nFill every slot in the schema from this deck, following the rules in the "
        "system prompt. Slide numbers you cite must match the numbering above. Leave a "
        "slot null rather than supplying a figure the deck does not contain."
    )


def _attachments(deck: Deck) -> List[Attachment]:
    path = Path(deck.source_path)
    if deck.source_format == "pdf" and path.exists():
        return [Attachment(path=path)]
    return []


def _to_document(payload: Dict[str, Any], deck: Deck) -> Document:
    try:
        return Document.model_validate(coerce_payload(payload))
    except Exception as exc:  # noqa: BLE001 - pydantic raises its own error type
        raise LLMError(f"The analysis reply did not match the document contract: {exc}") from exc


def _post_validate(document: Document, deck: Deck) -> None:
    """Repair the two things the model gets wrong that we can check locally."""
    for name, field in document.fields().items():
        # 1. Citations pointing at slides that do not exist.
        valid = [n for n in field.source_slides if deck.slide(n) is not None]
        if len(valid) != len(field.source_slides):
            log.debug("%s cited out-of-range slides; dropped", name)
            field.source_slides = valid

        # 2. A value with no citation cannot be at high confidence.
        if field.known and not field.source_slides and field.confidence >= 0.60:
            field.confidence = 0.59
            field.note = field.note or "No slide citation returned for this value."

    # The schema grammar expresses neither item caps nor a nullable enum, so
    # both are enforced here rather than trusted.
    for field_def in ds.all_fields():
        if field_def.id in ("footer_line", "confidence_caveat"):
            continue
        field = document.field(field_def.id)

        if field_def.max_items and isinstance(field.value, list):
            if len(field.value) > field_def.max_items:
                log.debug(
                    "%s returned %s items; capped at %s",
                    field_def.id,
                    len(field.value),
                    field_def.max_items,
                )
                field.value = field.value[: field_def.max_items]

        if field_def.kind != "enum":
            continue
        if field.known and field.value not in field_def.allowed_values:
            log.debug("%s returned out-of-vocabulary value %r", field_def.id, field.value)
            field.note = f"Deck value '{field.value}' did not map to a standard stage."
            field.value = None
            field.confidence = 0.0
            field.source_slides = []

    if not document.company_name.known and deck.company:
        document.company_name.value = deck.company
        document.company_name.confidence = 0.40
        document.company_name.note = "Inferred from the deck filename or metadata."


def _provenance(
    deck: Deck,
    result: Any,
    settings: Settings,
    attachments: List[Attachment],
) -> Provenance:
    warnings: List[str] = []
    blank = deck.slide_count - deck.text_slide_count
    if blank:
        warnings.append(f"{blank} slide(s) had no extractable text.")
    if deck.source_format == "pdf" and not attachments:
        warnings.append("Source PDF was not attached; image-only slides were not read.")

    truncations: List[str] = []
    if deck.total_characters > MAX_DECK_CHARS:
        truncations.append(
            f"Deck text truncated to {MAX_DECK_CHARS} characters for the prompt."
        )

    cost = (
        result.input_tokens / 1_000_000 * PRICE_IN_PER_MTOK
        + result.output_tokens / 1_000_000 * PRICE_OUT_PER_MTOK
    )
    return Provenance(
        source_filename=Path(deck.source_path).name,
        source_page_count=deck.slide_count,
        model=settings.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        estimated_cost_usd=round(cost, 5),
        ingest_warnings=warnings,
        truncations=truncations,
    )
