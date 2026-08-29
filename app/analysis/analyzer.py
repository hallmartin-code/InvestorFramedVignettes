"""The analysis pipeline: deck in, five grounded vignettes out.

Three passes, in this order for a reason the brief is explicit about:

    A. facts        what the deck says, with a slide and a quote behind each claim
    B. archetypes   8-12 candidate frames, scored - judgement formed from those facts
    C. vignettes    the five the selector picked, written up

Facts are established before any framing, and the framing is scored before any
of it is written. Collapsing this into one prompt is what produces confident
prose resting on invented detail.

Only pass A attaches the source PDF - it is the expensive one, and it is where
reading the charts matters. B and C work from the extracted profile and the
deck text, which keeps the run near the cost of a single deep pass.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.analysis.archetype_library import catalogue_for_prompt
from app.analysis.archetype_selector import select
from app.analysis.llm_client import Attachment, LLMClient, LLMError
from app.analysis.schemas import archetypes_schema, facts_schema, vignettes_schema
from app.config import Settings
from app.models.analysis import (
    Analysis,
    ArchetypeCandidate,
    CompanyProfile,
    Provenance,
    Vignette,
)
from app.models.deck import Deck
from app.output import document_structure as ds
from app.utils.logging import get_logger

log = get_logger("analysis")

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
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
) -> Analysis:
    """Run all three passes and return a validated, grounded analysis."""
    settings = settings or Settings.from_env()
    deck_text = deck.to_text(MAX_DECK_CHARS)
    tokens_in = tokens_out = 0
    notes: List[str] = []

    # -- A. facts ------------------------------------------------------
    log.info("pass A: extracting facts from %s slides", deck.slide_count)
    attachments = _attachments(deck) if attach_source else []
    result_a = client.generate_structured(
        _facts_prompt(deck, deck_text),
        facts_schema(),
        system=_prompt("facts"),
        attachments=attachments,
        label="fact extraction",
    )
    tokens_in += result_a.input_tokens
    tokens_out += result_a.output_tokens
    profile = _to_profile(result_a.payload, deck)
    log.info(
        "  %s fields populated, %s evidence items",
        len(profile.populated_fields()),
        len(profile.evidence),
    )

    # -- B. candidate archetypes ---------------------------------------
    log.info("pass B: generating candidate archetypes")
    result_b = client.generate_structured(
        _archetypes_prompt(profile, deck_text),
        archetypes_schema(),
        system=_prompt("archetypes"),
        label="archetype analysis",
    )
    tokens_in += result_b.input_tokens
    tokens_out += result_b.output_tokens
    candidates = _to_candidates(result_b.payload, deck)
    coverage_note = str(result_b.payload.get("coverage_note", "") or "")
    log.info("  %s candidates proposed", len(candidates))

    chosen, selection_notes = select(candidates)
    notes.extend(selection_notes)
    if not chosen:
        raise LLMError(
            "No archetype was supportable from this deck. It may carry too little "
            "text to analyse - check the extraction warnings."
        )

    # -- C. written vignettes ------------------------------------------
    log.info("pass C: writing %s vignettes", len(chosen))
    result_c = client.generate_structured(
        _vignettes_prompt(profile, chosen, deck_text),
        vignettes_schema(),
        system=_prompt("vignettes"),
        label="vignette generation",
    )
    tokens_in += result_c.input_tokens
    tokens_out += result_c.output_tokens
    vignettes = _to_vignettes(result_c.payload, chosen, deck)

    analysis = Analysis(
        profile=profile,
        candidates=candidates,
        vignettes=vignettes,
        coverage_note=coverage_note,
        validation_notes=notes,
    )
    analysis.provenance = _provenance(deck, settings, tokens_in, tokens_out, attachments)
    _validate(analysis, deck)

    log.info(
        "produced %s vignettes covering %s",
        len(analysis.vignettes),
        ", ".join(analysis.dimensions_covered()),
    )
    return analysis


# ----------------------------------------------------------------------
# Prompts
# ----------------------------------------------------------------------
def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


def _deck_header(deck: Deck) -> str:
    lines = [
        f"Pitch deck: {Path(deck.source_path).name}",
        f"Format: {deck.source_format.upper()}",
        f"Slides: {deck.slide_count} ({deck.text_slide_count} carry extractable text)",
    ]
    if deck.metadata:
        lines.append(f"Document metadata: {json.dumps(deck.metadata)[:300]}")
    blank = [s.slide_number for s in deck.slides if s.is_empty]
    if blank:
        lines.append(
            "Slides with no extractable text - read them from the attached PDF if one "
            f"is present, otherwise treat as unknown: {blank}"
        )
    return "\n".join(lines)


def _facts_prompt(deck: Deck, deck_text: str) -> str:
    return (
        _deck_header(deck)
        + "\n\nEXTRACTED DECK TEXT\n"
        + "=" * 60
        + f"\n{deck_text}\n"
        + "=" * 60
        + "\n\nExtract the company fact model, following the rules in the system prompt. "
        "Slide numbers you cite must match the numbering above. Leave a field empty "
        "rather than supplying anything the deck does not contain."
    )


def _archetypes_prompt(profile: CompanyProfile, deck_text: str) -> str:
    evidence = [
        {"claim": e.claim, "slide": e.source_slide, "quote": e.source_text}
        for e in profile.evidence
    ]
    return (
        "COMPANY FACT MODEL (extracted from the deck; empty fields mean the deck is silent)\n"
        + "=" * 60
        + "\n"
        + json.dumps(profile.for_prompt(), indent=1)[:14000]
        + "\n\nSUPPORTING DECK EVIDENCE\n"
        + "=" * 60
        + "\n"
        + json.dumps(evidence, indent=1)[:12000]
        + "\n\nDECK TEXT (for slide numbers and any detail the fact model omits)\n"
        + "=" * 60
        + f"\n{deck_text[:40000]}\n"
        + "=" * 60
        + "\n\nARCHETYPE VOCABULARY - familiar frames, grouped by the dimension each\n"
        "illuminates. Prefer one of these where it fits; coin a label only when\n"
        "nothing here does.\n"
        + "=" * 60
        + f"\n{catalogue_for_prompt()}\n"
        + "=" * 60
        + "\n\nPropose and score 8 to 12 candidate archetypes for this company."
    )


def _vignettes_prompt(
    profile: CompanyProfile, chosen: List[ArchetypeCandidate], deck_text: str
) -> str:
    selected = [
        {
            "position": index + 1,
            "archetype": c.archetype,
            "dimension": c.dimension,
            "why_it_was_selected": c.rationale,
            "supporting_slides": c.supporting_slides,
            "score_out_of_100": c.total,
        }
        for index, c in enumerate(chosen)
    ]
    evidence = [
        {"claim": e.claim, "slide": e.source_slide, "quote": e.source_text}
        for e in profile.evidence
    ]
    return (
        f"THE {len(chosen)} SELECTED ARCHETYPES - write these, in this order\n"
        + "=" * 60
        + "\n"
        + json.dumps(selected, indent=1)
        + "\n\nCOMPANY FACT MODEL\n"
        + "=" * 60
        + "\n"
        + json.dumps(profile.for_prompt(), indent=1)[:14000]
        + "\n\nSUPPORTING DECK EVIDENCE - your evidence bullets should come from here\n"
        + "=" * 60
        + "\n"
        + json.dumps(evidence, indent=1)[:12000]
        + "\n\nDECK TEXT\n"
        + "=" * 60
        + f"\n{deck_text[:40000]}\n"
        + "=" * 60
        + f"\n\nWrite exactly {len(chosen)} vignettes, one per selected archetype, in the "
        "given order, following the structure and word budgets in the system prompt."
    )


def _attachments(deck: Deck) -> List[Attachment]:
    path = Path(deck.source_path)
    if deck.source_format == "pdf" and path.exists():
        return [Attachment(path=path)]
    return []


# ----------------------------------------------------------------------
# Reply -> model
# ----------------------------------------------------------------------
def _to_profile(payload: Dict[str, Any], deck: Deck) -> CompanyProfile:
    try:
        profile = CompanyProfile.model_validate(payload)
    except Exception as exc:  # noqa: BLE001 - pydantic raises its own type
        raise LLMError(f"The fact-extraction reply did not validate: {exc}") from exc

    # Drop evidence citing slides that do not exist.
    profile.evidence = [
        e
        for e in profile.evidence
        if e.source_slide is not None and deck.slide(e.source_slide) is not None
    ]
    if not profile.company_name.strip():
        profile.company_name = deck.company
    return profile


def _to_candidates(payload: Dict[str, Any], deck: Deck) -> List[ArchetypeCandidate]:
    out: List[ArchetypeCandidate] = []
    for raw in payload.get("candidates") or []:
        if not isinstance(raw, dict):
            continue
        try:
            candidate = ArchetypeCandidate.model_validate(raw)
        except Exception as exc:  # noqa: BLE001
            log.debug("skipping malformed candidate: %s", exc)
            continue
        candidate.supporting_slides = [
            s for s in candidate.supporting_slides if deck.slide(s) is not None
        ]
        out.append(candidate)
    return out


def _to_vignettes(
    payload: Dict[str, Any], chosen: List[ArchetypeCandidate], deck: Deck
) -> List[Vignette]:
    raw_list = payload.get("vignettes") or []
    out: List[Vignette] = []

    for index, candidate in enumerate(chosen):
        raw = raw_list[index] if index < len(raw_list) else {}
        if not isinstance(raw, dict):
            raw = {}
        try:
            vignette = Vignette.model_validate(raw)
        except Exception as exc:  # noqa: BLE001
            log.warning(
                "vignette %s did not validate (%s); keeping the archetype alone",
                index + 1,
                exc,
            )
            vignette = Vignette()

        # The selected archetype is authoritative - the writer may not swap it.
        if (vignette.archetype or "").strip().lower() != candidate.archetype.lower():
            if vignette.archetype:
                log.debug(
                    "vignette %s returned '%s' for '%s'; restoring the selected label",
                    index + 1,
                    vignette.archetype,
                    candidate.archetype,
                )
            vignette.archetype = candidate.archetype

        vignette.number = index + 1
        vignette.dimension = candidate.dimension
        vignette.score = candidate.total
        if vignette.confidence not in ("high", "medium", "low"):
            vignette.confidence = "medium"

        # Citations must point at slides that exist.
        vignette.supporting_slides = sorted(
            {s for s in vignette.supporting_slides if deck.slide(s) is not None}
        )
        for bullet in vignette.evidence:
            bullet.slides = sorted({s for s in bullet.slides if deck.slide(s) is not None})

        # Fall back to the candidate's slides if the writer cited none.
        if not vignette.supporting_slides:
            vignette.supporting_slides = list(candidate.supporting_slides)

        out.append(vignette)
    return out


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------
# Phrases that mark a claim as the deck's rather than the analyst's.
_ATTRIBUTION = (
    "the deck claims",
    "the deck states",
    "the deck describes",
    "the deck calls",
    "the deck's own",
    "claimed",
    "claims to",
    "according to the deck",
    "in the deck's words",
    '"',
)


def _is_attributed(text: str) -> bool:
    """Whether promotional wording in this text is quoted rather than asserted."""
    return any(marker in text for marker in _ATTRIBUTION)


def _validate(analysis: Analysis, deck: Deck) -> None:
    """Local checks the model cannot be trusted to make about itself."""
    notes = analysis.validation_notes

    if len(analysis.vignettes) != ds.VIGNETTE_COUNT:
        notes.append(
            f"{len(analysis.vignettes)} vignettes produced; {ds.VIGNETTE_COUNT} expected."
        )

    seen: set = set()
    for vignette in analysis.vignettes:
        key = vignette.archetype.strip().lower()
        if key in seen:
            notes.append(f"Duplicate archetype in output: '{vignette.archetype}'.")
        seen.add(key)

        if not vignette.evidence:
            vignette.confidence = "low"
            notes.append(
                f"'{vignette.archetype}' cites no deck evidence; marked low confidence."
            )
        if not vignette.supporting_slides:
            vignette.confidence = "low"
            notes.append(
                f"'{vignette.archetype}' has no slide citation; marked low confidence."
            )

        # Promotional language is barred unless the deck is being quoted. Check
        # each field on its own: testing the concatenation meant one sentence
        # saying "the deck describes" disabled the check for the whole vignette.
        for field in ("investor_frame", "why_it_fits", "investment_logic", "key_question"):
            text = (getattr(vignette, field, "") or "").lower()
            if _is_attributed(text):
                continue
            banned = next((b for b in ds.BANNED_LANGUAGE if b in text), None)
            if banned:
                notes.append(
                    f"'{vignette.archetype}' uses promotional language "
                    f"('{banned}') in {field.replace('_', ' ')}."
                )
                break

    covered = analysis.dimensions_covered()
    if len(covered) < 3:
        notes.append(
            f"The five frames span only {len(covered)} dimension(s) - the deck may not "
            "support a broader read."
        )


def _provenance(
    deck: Deck,
    settings: Settings,
    tokens_in: int,
    tokens_out: int,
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

    cost = tokens_in / 1e6 * PRICE_IN_PER_MTOK + tokens_out / 1e6 * PRICE_OUT_PER_MTOK
    return Provenance(
        source_filename=Path(deck.source_path).name,
        source_page_count=deck.slide_count,
        model=settings.model,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        estimated_cost_usd=round(cost, 5),
        ingest_warnings=warnings,
        truncations=truncations,
    )
