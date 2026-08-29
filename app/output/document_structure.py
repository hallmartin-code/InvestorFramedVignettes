"""The document structure contract for the one-page investor vignette summary.

This module is the single source of truth for *what the document contains* -
its regions, the six parts of a vignette, word budgets and limits - independent
of any particular company. The extraction schema, the PDF layout and the
human-readable template in ``templates/DOCUMENT_STRUCTURE.md`` all derive from
it, so a change here propagates rather than drifting.

Run ``python -m app.output.document_structure`` to regenerate that template.

Nothing here describes a specific company. Placeholders are written in square
brackets and describe what belongs in the slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.analysis.archetype_library import DIMENSION_LABELS, DIMENSIONS

VIGNETTE_COUNT = 5

# ----------------------------------------------------------------------
# Page contract
# ----------------------------------------------------------------------
PAGE = {
    "size": "US Letter",
    "orientation": "portrait",
    "width_pt": 612.0,
    "height_pt": 792.0,
    "pages": 1,
    "margin_x_pt": 42.0,
    "margin_top_pt": 38.0,
    "margin_bottom_pt": 34.0,
    "layout": "single column - five stacked vignette cards between a header and a footer",
}

TYPOGRAPHY = {
    "family": "Open Sans, falling back to Arial, Helvetica, DejaVu Sans",
    "company_pt": 20.0,
    "subtitle_pt": 10.5,
    "description_pt": 8.6,
    "archetype_pt": 10.5,
    "label_pt": 6.4,
    "body_pt": 8.4,
    "evidence_pt": 8.2,
    "source_pt": 6.6,
    "footer_pt": 6.8,
    "min_body_pt": 7.5,
    "fit_policy": (
        "Sizes and spacing step down through a bounded ladder until the five "
        "vignettes fit one page; body and evidence text never go below 7.5pt, and "
        "a two-page result is an error rather than a silent outcome. If the floor "
        "is reached, generated copy is shortened - never the type."
    ),
}

# ----------------------------------------------------------------------
# Grounding
# ----------------------------------------------------------------------
CLASSIFICATION: Tuple[Tuple[str, str], ...] = (
    ("FACT", "Explicitly stated in the deck."),
    ("CALCULATION", "Derived arithmetically from numbers the deck supplies."),
    (
        "INTERPRETATION",
        "A reasonable investor reading of several facts. Must be marked as such in "
        "the language, never presented as fact.",
    ),
    ("UNKNOWN", "Not supplied in the deck. Never filled with an assumption."),
)

HEDGE_PHRASES: Tuple[str, ...] = (
    "The deck suggests...",
    "This could resemble...",
    "Based on the stated...",
    "If validated...",
    "The deck does not establish...",
)

BANNED_LANGUAGE: Tuple[str, ...] = (
    "revolutionary",
    "game-changing",
    "world-class",
    "unprecedented",
    "guaranteed",
    "dominant",
    "massive opportunity",
)

GROUNDING_RULES: Tuple[str, ...] = (
    "Every claim must be traceable to a slide in the source deck.",
    "Never present an INTERPRETATION as a FACT, and never fill an UNKNOWN with an "
    "assumption.",
    "Never fabricate revenue, customers, partners, market size, growth, margins, "
    "pipeline, regulatory status, patents, financing, valuation, team experience, "
    "or exit opportunities.",
    "Where evidence is thin, hedge explicitly in the language and set the "
    "vignette's confidence to low. A frankly hedged vignette is correct output.",
    "Do not force an archetype the evidence does not support; a weaker but honest "
    "set of five beats five confident inventions.",
    "Promotional language is barred unless quoted from the deck and attributed.",
)

# ----------------------------------------------------------------------
# Archetype selection (brief section 9)
# ----------------------------------------------------------------------
SCORING: Tuple[Tuple[str, int, str], ...] = (
    ("evidence_strength", 30, "How directly the deck supports this framing."),
    ("investor_relevance", 20, "How much the frame helps a partner decide."),
    ("distinctiveness", 15, "How much it adds that the other frames do not."),
    ("business_model_fit", 15, "How well it matches the economics the deck describes."),
    ("traction_validation_fit", 10, "Whether shown validation is consistent with it."),
    ("strategic_insight", 10, "Whether it reveals something a summary would miss."),
)

SELECTION = {
    "candidate_pool": "8 to 12 candidate archetypes are generated and scored.",
    "selected": VIGNETTE_COUNT,
    "distinctness": (
        "Selection maximises coverage across the five dimensions below. Two frames "
        "resting on the same evidence and leading to the same question are treated "
        "as duplicates, and the lower-scoring one is dropped."
    ),
    "dimensions": {d: DIMENSION_LABELS[d] for d in DIMENSIONS},
}


# ----------------------------------------------------------------------
# Field model
# ----------------------------------------------------------------------
KINDS = ("text", "prose", "enum", "list_text", "list_object", "number")


@dataclass(frozen=True)
class Field:
    id: str
    label: str
    kind: str
    required: bool = False
    placeholder: str = ""
    allowed_values: Tuple[str, ...] = ()
    max_items: Optional[int] = None
    min_words: Optional[int] = None
    max_words: Optional[int] = None
    item_fields: Tuple[Tuple[str, str], ...] = ()
    printed: bool = True
    notes: str = ""


@dataclass(frozen=True)
class Section:
    id: str
    title: str
    region: str  # header | vignette | footer
    layout: str
    fields: Tuple[Field, ...] = ()
    notes: str = ""


SECTIONS: Tuple[Section, ...] = (
    Section(
        id="header",
        title="",
        region="header",
        layout="identity_block",
        notes=(
            "Company name, the fixed document subtitle, and a one-line description "
            "in the deck's own terms, above a full-width rule."
        ),
        fields=(
            Field("company_name", "Company", "text", True, "[COMPANY NAME]"),
            Field(
                "document_subtitle",
                "Subtitle",
                "text",
                True,
                "Investor Deal Archetypes",
                notes="Fixed string; not extracted.",
            ),
            Field(
                "one_sentence_description",
                "Description",
                "prose",
                True,
                "[What the company does, in the deck's own terms]",
                max_words=25,
            ),
            Field("sector", "Sector", "text", False, "[Sector / sub-sector]"),
            Field("stage", "Stage", "text", False, "[Stage, only if the deck states it]"),
        ),
    ),
    Section(
        id="vignette",
        title="N | ARCHETYPE NAME",
        region="vignette",
        layout="numbered_card",
        notes=(
            f"Repeated exactly {VIGNETTE_COUNT} times. Each card is a numbered rule, "
            "the archetype in small caps, then five labelled parts. Target 90-130 "
            "words per vignette across all parts."
        ),
        fields=(
            Field(
                "archetype",
                "Archetype",
                "text",
                True,
                "[Investor-recognisable label]",
                min_words=2,
                max_words=6,
                notes="A familiar mental model beats a creative marketing label.",
            ),
            Field(
                "investor_frame",
                "Investor Frame",
                "prose",
                True,
                "[One sentence on how an investor would mentally categorise this "
                "opportunity - the pattern, not the company]",
                min_words=15,
                max_words=25,
            ),
            Field(
                "why_it_fits",
                "Why It Fits",
                "prose",
                True,
                "[One or two sentences on why THIS company resembles the archetype, "
                "referencing the mechanism the deck describes]",
                min_words=25,
                max_words=45,
            ),
            Field(
                "evidence",
                "Deck Evidence",
                "list_object",
                True,
                "[A concrete fact from the deck - a figure, a named partner, a "
                "stated status - not interpretation]",
                max_items=3,
                max_words=18,
                item_fields=(
                    ("statement", "The fact, 8-18 words, with its figure where given."),
                    ("slides", "Array of slide numbers the fact was read from."),
                ),
                notes="Two or three bullets. Never a restatement of Why It Fits.",
            ),
            Field(
                "investment_logic",
                "Investment Logic",
                "prose",
                True,
                "[One sentence on what would make this archetype attractive if it "
                "holds - conditional, not promissory]",
                min_words=15,
                max_words=30,
            ),
            Field(
                "key_question",
                "Key Question",
                "prose",
                True,
                "[The question to validate before relying on this thesis - targeting "
                "the weakest link in the frame, answerable by the founder]",
                min_words=10,
                max_words=20,
            ),
            Field(
                "confidence",
                "Confidence",
                "enum",
                True,
                "[high | medium | low]",
                allowed_values=("high", "medium", "low"),
                printed=False,
                notes="Drives the confidence dot printed beside the archetype.",
            ),
            Field(
                "dimension",
                "Dimension",
                "enum",
                True,
                "[Which dimension of the deal this frame illuminates]",
                allowed_values=DIMENSIONS,
                printed=False,
                notes="Used to enforce that the five frames are not near-duplicates.",
            ),
            Field(
                "supporting_slides",
                "Supporting slides",
                "list_text",
                True,
                "[Every slide number the vignette draws on]",
                max_items=12,
                notes='Printed compactly as "Source: Slides 5, 8, 11".',
            ),
        ),
    ),
    Section(
        id="footer",
        title="",
        region="footer",
        layout="footer_line",
        notes="A rule, then two centred lines.",
        fields=(
            Field(
                "source_line",
                "Source",
                "text",
                True,
                "Source: Company Pitch Deck  -  [SOURCE FILENAME]  -  [N] slides",
            ),
            Field(
                "disclaimer",
                "Disclaimer",
                "text",
                True,
                "Analysis based solely on information supplied in the deck. "
                "Generated by TEN Capital - [DD Mon YYYY] - Internal use only",
            ),
            Field(
                "confidence_caveat",
                "Confidence caveat",
                "text",
                False,
                "[N] vignette(s) rest on limited evidence - verify before relying on them",
                notes="Printed only when a vignette's confidence is low.",
            ),
        ),
    ),
)


# ----------------------------------------------------------------------
# Accessors
# ----------------------------------------------------------------------
def section(section_id: str) -> Optional[Section]:
    return next((s for s in SECTIONS if s.id == section_id), None)


def vignette_fields() -> Tuple[Field, ...]:
    found = section("vignette")
    return found.fields if found else ()


def header_fields() -> Tuple[Field, ...]:
    found = section("header")
    return found.fields if found else ()


def all_fields() -> List[Field]:
    return [f for s in SECTIONS for f in s.fields]


def word_budget() -> Dict[str, Tuple[Optional[int], Optional[int]]]:
    return {f.id: (f.min_words, f.max_words) for f in vignette_fields() if f.max_words}


# ----------------------------------------------------------------------
# Template rendering
# ----------------------------------------------------------------------
def _row(f: Field) -> str:
    limits: List[str] = []
    if f.min_words and f.max_words:
        limits.append(f"{f.min_words}-{f.max_words} words")
    elif f.max_words:
        limits.append(f"max {f.max_words} words")
    if f.max_items:
        limits.append(f"max {f.max_items} items")
    allowed = ", ".join(f.allowed_values) if f.allowed_values else "-"
    kind = f.kind + ("" if f.printed else " *(json only)*")
    return (
        f"| `{f.id}` | {f.label} | {kind} | {'yes' if f.required else 'no'} | "
        f"{f.placeholder.replace('|', chr(92) + '|')} | {', '.join(limits) or '-'} | {allowed} |"
    )


def render_markdown() -> str:
    out: List[str] = []
    add = out.append

    add("# Investor Deal Archetypes - One-Page Document Structure")
    add("")
    add(
        "_Structure template v2.0. Generated from `app/output/document_structure.py` "
        "- edit that module, not this file._"
    )
    add("")
    add(
        f"The document contract for the single-page investor summary produced from any "
        f"uploaded pitch deck. The page carries **{VIGNETTE_COUNT} investor-framed "
        "vignettes** that position the company in familiar deal archetypes. It defines "
        "regions, the parts of a vignette, word budgets and limits, and contains no "
        "company-specific content: every value below is a placeholder."
    )
    add("")

    add("## Purpose")
    add("")
    add("The document does not answer *what does this startup do?* It answers:")
    add("")
    add("> What familiar investment patterns does this opportunity resemble, and why")
    add("> might those patterns matter?")
    add("")
    add(
        "It should move a reader from company information, to investment pattern "
        "recognition, to thesis, to validation question in 60-90 seconds."
    )
    add("")

    add("## Page contract")
    add("")
    add(
        f"- **Size / orientation:** {PAGE['size']}, {PAGE['orientation']} "
        f"({PAGE['width_pt']:.0f} x {PAGE['height_pt']:.0f} pt)"
    )
    add(f"- **Pages:** exactly {PAGE['pages']}")
    add(
        f"- **Margins (pt):** x {PAGE['margin_x_pt']:.0f}, top {PAGE['margin_top_pt']:.0f}, "
        f"bottom {PAGE['margin_bottom_pt']:.0f}"
    )
    add(f"- **Layout:** {PAGE['layout']}")
    add(f"- **Type:** {TYPOGRAPHY['family']}")
    sizes = ", ".join(
        f"{k.replace('_pt', '')} {v}"
        for k, v in TYPOGRAPHY.items()
        if k.endswith("_pt") and not k.startswith("min_")
    )
    add(f"- **Sizes (pt):** {sizes}")
    add(f"- **Floor:** body text never below {TYPOGRAPHY['min_body_pt']} pt")
    add(f"- **Fit policy:** {TYPOGRAPHY['fit_policy']}")
    add("")

    add("## Reading order")
    add("")
    add("```")
    add("+--------------------------------------------------------------+")
    add("| COMPANY NAME                                                 |")
    add("| Investor Deal Archetypes                                     |")
    add("| [one-line company description]                               |")
    add("+--------------------------------------------------------------+")
    add("| 1 | ARCHETYPE NAME                                     (o)   |")
    add("|     Investor Frame   ...                                     |")
    add("|     Why It Fits      ...                                     |")
    add("|     Deck Evidence    - ...                                   |")
    add("|                      - ...                                   |")
    add("|     Investment Logic ...                                     |")
    add("|     Key Question     ...              Source: Slides 5, 8    |")
    add("+--------------------------------------------------------------+")
    add("| 2 | ARCHETYPE NAME                                           |")
    add("| 3 | ARCHETYPE NAME                                           |")
    add("| 4 | ARCHETYPE NAME                                           |")
    add("| 5 | ARCHETYPE NAME                                           |")
    add("+--------------------------------------------------------------+")
    add("| Source: Company Pitch Deck - [FILE] - [N] slides             |")
    add("| Analysis based solely on information supplied in the deck    |")
    add("+--------------------------------------------------------------+")
    add("```")
    add("")

    add("## Sections")
    add("")
    for sec in SECTIONS:
        heading = sec.title or f"({sec.id} - untitled chrome)"
        add(f"### {heading}")
        add("")
        add(f"- **id:** `{sec.id}`")
        add(f"- **region:** `{sec.region}`")
        add(f"- **layout:** `{sec.layout}`")
        if sec.notes:
            add(f"- **notes:** {sec.notes}")
        add("")
        add("| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |")
        add("|---|---|---|---|---|---|---|")
        for f in sec.fields:
            add(_row(f))
        add("")
        for f in sec.fields:
            if f.item_fields:
                add(f"`{f.id}` item shape:")
                add("")
                add("| Key | Contents |")
                add("|---|---|")
                for key, meaning in f.item_fields:
                    add(f"| `{key}` | {meaning} |")
                add("")
            if f.notes:
                add(f"> `{f.id}`: {f.notes}")
                add("")

    add("## Archetype selection")
    add("")
    add(f"- {SELECTION['candidate_pool']}")
    add(f"- The highest-scoring **{SELECTION['selected']}** distinct frames are printed.")
    add(f"- {SELECTION['distinctness']}")
    add("")
    add("Each candidate is scored out of 100:")
    add("")
    add("| Component | Weight | Meaning |")
    add("|---|---|---|")
    for name, weight, meaning in SCORING:
        add(f"| `{name}` | {weight} | {meaning} |")
    add("")
    add("A good set collectively covers these dimensions:")
    add("")
    add("| Dimension | Illuminates |")
    add("|---|---|")
    for key, label in SELECTION["dimensions"].items():
        add(f"| `{key}` | {label} |")
    add("")

    add("## Grounding")
    add("")
    add("Every extracted item is classified internally as one of:")
    add("")
    add("| Class | Meaning |")
    add("|---|---|")
    for name, meaning in CLASSIFICATION:
        add(f"| `{name}` | {meaning} |")
    add("")
    add("**Rules**")
    add("")
    for rule in GROUNDING_RULES:
        add(f"- {rule}")
    add("")
    add("Where evidence is insufficient, use hedging language such as:")
    add("")
    for phrase in HEDGE_PHRASES:
        add(f"- \"{phrase}\"")
    add("")
    add(
        "**Barred language** (unless quoted from the deck and attributed): "
        + ", ".join(BANNED_LANGUAGE)
        + "."
    )
    add("")

    add("## Output JSON skeleton")
    add("")
    add("```json")
    add("{")
    add('  "profile": { "company_name": "", "one_sentence_description": "", "...": [] },')
    add('  "candidates": [')
    add('    { "archetype": "", "dimension": "", "rationale": "",')
    add(
        "      "
        + ", ".join(f'"{name}": 0' for name, _, _ in SCORING)
        + ","
    )
    add('      "supporting_slides": [], "selected": false }')
    add("  ],")
    add('  "vignettes": [')
    add("    {")
    add('      "number": 1,')
    for f in vignette_fields():
        if f.id == "evidence":
            add('      "evidence": [ { "statement": "", "slides": [] } ],')
        elif f.id == "supporting_slides":
            add('      "supporting_slides": []')
        else:
            add(f'      "{f.id}": "",')
    add("    }")
    add("  ],")
    add('  "coverage_note": "",')
    add('  "validation_notes": [],')
    add('  "provenance": { "source_filename": "", "source_page_count": 0, "model": "" }')
    add("}")
    add("```")
    add("")

    return "\n".join(out) + "\n"


def write_template(path: Optional[str] = None) -> str:
    from pathlib import Path

    target = (
        Path(path)
        if path
        else Path(__file__).resolve().parents[2] / "templates" / "DOCUMENT_STRUCTURE.md"
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_markdown(), encoding="utf-8")
    return str(target)


if __name__ == "__main__":  # pragma: no cover
    print(f"wrote {write_template()}")
