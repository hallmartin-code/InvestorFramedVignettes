"""The document structure contract for the investor-framed vignettes document.

This module is the single source of truth for *what the document contains* -
its regions, the eight parts of a vignette, word budgets and table shapes -
independent of any particular company. The analysis schemas, the renderer and
the human-readable template in ``templates/DOCUMENT_STRUCTURE.md`` all derive
from it, so a change here propagates rather than drifting.

Run ``python -m app.output.document_structure`` to regenerate that template.

The format is modelled on a reference document supplied by TEN Capital
(a five-vignette investor memo). Two things distinguish it from a plain
summary, and both are load-bearing:

* Each vignette is *named and epigraphed* - an evocative title and a one-line
  aphorism - so a partner remembers the frame rather than the paragraph.
* Evidence is tabulated, not narrated: a two-column ELEMENT / EVIDENCE FROM
  DECK table, which forces each claim to be attached to a named element and
  keeps the prose from absorbing unsourced detail.

Nothing here describes a specific company. Placeholders are in square brackets.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from app.analysis.archetype_library import DIMENSION_LABELS, DIMENSIONS

VIGNETTE_COUNT = 5

DOCUMENT_TITLE_PATTERN = "{company} - Investor-framed Vignettes"

# ----------------------------------------------------------------------
# Page contract - matched to the reference document
# ----------------------------------------------------------------------
PAGE = {
    "size": "US Letter",
    "orientation": "portrait",
    "width_in": 8.5,
    "height_in": 11.0,
    "margin_left_in": 1.0,
    "margin_right_in": 1.0,
    "margin_top_in": 0.75,
    "margin_bottom_in": 0.75,
    "pages": "flows to length - typically 4 to 6 pages for five vignettes",
    "layout": "single column; each vignette is a titled block, kept off a page break",
}

TYPOGRAPHY = {
    "family": "Open Sans, falling back to Arial, Helvetica, DejaVu Sans",
    "document_title_pt": 16.0,
    "vignette_marker_pt": 13.0,
    "archetype_title_pt": 11.0,
    "epigraph_pt": 11.0,
    "label_pt": 11.0,
    "body_pt": 11.0,
    "table_header_pt": 10.0,
    "table_body_pt": 10.0,
    "footer_pt": 7.0,
    "notes": (
        "The reference document sets titles bold at 16 and 13pt and runs every "
        "other element at 11pt, distinguishing labels from prose by weight rather "
        "than size. Keep that: a single body size is what makes the page scan."
    ),
}


# ----------------------------------------------------------------------
# Field model
# ----------------------------------------------------------------------
KINDS = ("text", "prose", "epigraph", "enum", "table", "callout", "list_text")


@dataclass(frozen=True)
class Field:
    id: str
    label: str
    kind: str
    required: bool = False
    placeholder: str = ""
    allowed_values: Tuple[str, ...] = ()
    min_words: Optional[int] = None
    max_words: Optional[int] = None
    rows: Optional[int] = None
    columns: Tuple[str, ...] = ()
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


# The eight parts of a vignette, in printed order. Labels are exactly as they
# appear in the reference document; changing one changes the rendered page.
SECTIONS: Tuple[Section, ...] = (
    Section(
        id="header",
        title="",
        region="header",
        layout="document_title",
        notes="One bold title line. No subtitle, no description paragraph.",
        fields=(
            Field(
                "document_title",
                "Document title",
                "text",
                True,
                "[COMPANY] - Investor-framed Vignettes",
                notes="Rendered from DOCUMENT_TITLE_PATTERN; not extracted.",
            ),
            Field("company_name", "Company", "text", True, "[COMPANY NAME]"),
        ),
    ),
    Section(
        id="vignette",
        title="VIGNETTE N",
        region="vignette",
        layout="titled_block",
        notes=(
            f"Repeated exactly {VIGNETTE_COUNT} times. The marker VIGNETTE N sits "
            "above an evocative title and a one-line epigraph, then six labelled "
            "parts. Two of them are tables, not prose."
        ),
        fields=(
            Field(
                "archetype_title",
                "Archetype title",
                "text",
                True,
                "[An evocative, memorable name for the frame - optionally "
                "'Name - Qualifying Subtitle']",
                min_words=2,
                max_words=10,
                notes=(
                    "Not the textbook label. The reference uses 'The Retrofit Wedge', "
                    "'The Trojan Horse - Hospitality Beachhead to Platform'. The "
                    "standard archetype it maps to is recorded separately."
                ),
            ),
            Field(
                "archetype",
                "Standard archetype",
                "text",
                True,
                "[The recognisable investor archetype this title maps to]",
                printed=False,
                notes="Kept for the selector and the JSON; the page prints the title.",
            ),
            Field(
                "epigraph",
                "Epigraph",
                "epigraph",
                True,
                "[A one-line aphorism capturing the frame, in double quotes]",
                min_words=8,
                max_words=22,
                notes=(
                    "Printed in quotation marks beneath the title. It should state "
                    "the pattern, not the company - memorable enough to be repeated "
                    "in an IC discussion."
                ),
            ),
            Field(
                "investment_thesis",
                "Investment Thesis",
                "prose",
                True,
                "[Why this company resembles the archetype, naming the mechanism "
                "the deck describes and the analogy an investor would reach for]",
                min_words=55,
                max_words=90,
            ),
            Field(
                "deck_cited_evidence",
                "Deck-Cited Evidence",
                "table",
                True,
                "[Named element | the deck fact supporting it, with figures and "
                "a slide reference]",
                rows=3,
                columns=("ELEMENT", "EVIDENCE FROM DECK"),
                notes=(
                    "Exactly three rows. The left cell names what the evidence is "
                    "about (2-4 words); the right cell carries the fact with its "
                    "figures. Tabulating this is what stops unsourced detail "
                    "drifting into the prose."
                ),
                max_words=40,
            ),
            Field(
                "return_model",
                "Return Model",
                "prose",
                True,
                "[How money is made and what the return depends on, using the "
                "deck's own economics]",
                min_words=30,
                max_words=60,
            ),
            Field(
                "gating_milestone",
                "Gating Milestone",
                "prose",
                True,
                "[The single event that must occur before the thesis can advance, "
                "with its stated date]",
                min_words=12,
                max_words=35,
            ),
            Field(
                "red_flag",
                "Red Flag",
                "callout",
                True,
                "[The most material risk to this specific frame, stated concretely "
                "- rendered in a bordered callout box]",
                min_words=22,
                max_words=50,
                notes=(
                    "A single-cell bordered table in the reference document, which "
                    "is what makes it impossible to skim past. One risk, the one "
                    "that would break THIS frame - not a generic risk list."
                ),
            ),
            Field(
                "closing_ic_question",
                "Closing IC Question",
                "prose",
                True,
                "[The question to put to the founder, targeting the weakest link "
                "in this frame]",
                min_words=12,
                max_words=30,
            ),
            Field(
                "confidence",
                "Confidence",
                "enum",
                True,
                "[high | medium | low]",
                allowed_values=("high", "medium", "low"),
                printed=False,
                notes="Drives the low-evidence caveat; not printed per vignette.",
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
                printed=False,
                notes="Slide references appear inline in the evidence table.",
            ),
        ),
    ),
    Section(
        id="footer",
        title="",
        region="footer",
        layout="footer_line",
        notes=(
            "The TEN Capital single-line centred footer, per the house standard: "
            "title, page number, compilation line, logo."
        ),
        fields=(
            Field(
                "footer_line",
                "Footer",
                "text",
                True,
                "[Document Title]   [PAGE#]   Compiled on [DATE] by TEN Capital Network",
            ),
            Field(
                "source_note",
                "Source note",
                "text",
                True,
                "Analysis based solely on information supplied in the deck: "
                "[SOURCE FILENAME], [N] slides.",
            ),
            Field(
                "confidence_caveat",
                "Confidence caveat",
                "text",
                False,
                "[N] vignette(s) rest on limited deck evidence - verify before "
                "relying on them",
                notes="Printed only when a vignette's confidence is low.",
            ),
        ),
    ),
)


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
    "The evidence table carries figures; the prose may interpret them but may not "
    "introduce figures the table does not support.",
    "The epigraph is rhetorical, not evidential - it must not assert a fact the "
    "deck has not established.",
    "Where evidence is thin, hedge explicitly and set the vignette's confidence to "
    "low. A frankly hedged vignette is correct output.",
    "Do not force an archetype the evidence does not support.",
    "Promotional language is barred unless quoted from the deck and attributed.",
)

# ----------------------------------------------------------------------
# Archetype selection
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
# Accessors
# ----------------------------------------------------------------------
def section(section_id: str) -> Optional[Section]:
    return next((s for s in SECTIONS if s.id == section_id), None)


def vignette_fields() -> Tuple[Field, ...]:
    found = section("vignette")
    return found.fields if found else ()


def printed_parts() -> Tuple[Field, ...]:
    """The eight parts that actually appear on the page, in order."""
    return tuple(f for f in vignette_fields() if f.printed)


def all_fields() -> List[Field]:
    return [f for s in SECTIONS for f in s.fields]


def word_budget() -> Dict[str, Tuple[Optional[int], Optional[int]]]:
    return {f.id: (f.min_words, f.max_words) for f in vignette_fields() if f.max_words}


def evidence_columns() -> Tuple[str, ...]:
    field = next((f for f in vignette_fields() if f.id == "deck_cited_evidence"), None)
    return field.columns if field else ()


def evidence_rows() -> int:
    field = next((f for f in vignette_fields() if f.id == "deck_cited_evidence"), None)
    return field.rows or 3


# ----------------------------------------------------------------------
# Template rendering
# ----------------------------------------------------------------------
def _row(f: Field) -> str:
    limits: List[str] = []
    if f.min_words and f.max_words:
        limits.append(f"{f.min_words}-{f.max_words} words")
    elif f.max_words:
        limits.append(f"max {f.max_words} words")
    if f.rows:
        limits.append(f"{f.rows} rows")
    allowed = ", ".join(f.allowed_values) if f.allowed_values else "-"
    kind = f.kind + ("" if f.printed else " *(json only)*")
    placeholder = f.placeholder.replace("|", "\\|")
    return (
        f"| `{f.id}` | {f.label} | {kind} | {'yes' if f.required else 'no'} | "
        f"{placeholder} | {', '.join(limits) or '-'} | {allowed} |"
    )


def render_markdown() -> str:
    out: List[str] = []
    add = out.append

    add("# Investor-framed Vignettes - Document Structure")
    add("")
    add(
        "_Structure template v3.0. Generated from `app/output/document_structure.py` "
        "- edit that module, not this file._"
    )
    add("")
    add(
        f"The document contract for the investor memo produced from any uploaded pitch "
        f"deck. It carries **{VIGNETTE_COUNT} investor-framed vignettes** that position "
        "the company in familiar deal archetypes. It contains no company-specific "
        "content: every value below is a placeholder."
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
        "Each vignette is named and epigraphed so a partner remembers the frame rather "
        "than the paragraph, and its evidence is tabulated rather than narrated so "
        "every claim stays attached to a named element."
    )
    add("")

    add("## Page contract")
    add("")
    add(
        f"- **Size / orientation:** {PAGE['size']}, {PAGE['orientation']} "
        f"({PAGE['width_in']} x {PAGE['height_in']} in)"
    )
    add(
        f"- **Margins (in):** left {PAGE['margin_left_in']}, right {PAGE['margin_right_in']}, "
        f"top {PAGE['margin_top_in']}, bottom {PAGE['margin_bottom_in']}"
    )
    add(f"- **Length:** {PAGE['pages']}")
    add(f"- **Layout:** {PAGE['layout']}")
    add(f"- **Type:** {TYPOGRAPHY['family']}")
    sizes = ", ".join(
        f"{k.replace('_pt', '')} {v}" for k, v in TYPOGRAPHY.items() if k.endswith("_pt")
    )
    add(f"- **Sizes (pt):** {sizes}")
    add(f"- **Note:** {TYPOGRAPHY['notes']}")
    add("")

    add("## Reading order")
    add("")
    add("```")
    add("[COMPANY] - Investor-framed Vignettes            <- 16pt bold")
    add("")
    add("VIGNETTE 1                                       <- 13pt bold")
    add("The Evocative Title - Qualifying Subtitle        <- 11pt bold")
    add('"A one-line aphorism capturing the frame."       <- 11pt, quoted')
    add("")
    add("Investment Thesis                                <- bold label")
    add("    [55-90 words]")
    add("Deck-Cited Evidence                              <- bold label")
    add("    +---------------------+-------------------------------+")
    add("    | ELEMENT             | EVIDENCE FROM DECK            |")
    add("    +---------------------+-------------------------------+")
    add("    | [Named element]     | [Fact with figures, Slide N]  |")
    add("    | [Named element]     | [Fact with figures, Slide N]  |")
    add("    | [Named element]     | [Fact with figures, Slide N]  |")
    add("    +---------------------+-------------------------------+")
    add("Return Model                                     <- bold label")
    add("    [30-60 words]")
    add("Gating Milestone                                 <- bold label")
    add("    [12-35 words]")
    add("Red Flag                                         <- bold label")
    add("    +-----------------------------------------------------+")
    add("    | [22-50 words, in a bordered callout box]             |")
    add("    +-----------------------------------------------------+")
    add("Closing IC Question                              <- bold label")
    add("    [12-30 words]")
    add("")
    add("VIGNETTE 2 ... 5                                 <- same shape")
    add("")
    add("[Title]  [Page]  Compiled on [DATE] by TEN Capital Network  [logo]")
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
            if f.columns:
                add(f"`{f.id}` table shape - {f.rows} rows under a fixed header:")
                add("")
                add("| " + " | ".join(f.columns) + " |")
                add("|" + "---|" * len(f.columns))
                for _ in range(f.rows or 0):
                    add("| [named element] | [deck fact with figures and slide] |")
                add("")
            if f.notes:
                add(f"> `{f.id}`: {f.notes}")
                add("")

    add("## Word budget")
    add("")
    add("Per vignette, the parts that carry prose:")
    add("")
    add("| Part | Words |")
    add("|---|---|")
    total_low = total_high = 0
    for f in vignette_fields():
        if not f.max_words:
            continue
        low = f.min_words or 0
        add(f"| {f.label} | {low}-{f.max_words} |")
        total_low += low
        total_high += f.max_words
    add(f"| **Total per vignette** | **{total_low}-{total_high}** |")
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
        add(f'- "{phrase}"')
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
    add("      " + ", ".join(f'"{n}": 0' for n, _, _ in SCORING) + ",")
    add('      "supporting_slides": [], "selected": false }')
    add("  ],")
    add('  "vignettes": [')
    add("    {")
    add('      "number": 1,')
    for f in vignette_fields():
        if f.kind == "table":
            add(
                '      "deck_cited_evidence": '
                '[ { "element": "", "evidence": "", "slides": [] } ],'
            )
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
