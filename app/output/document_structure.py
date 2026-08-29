"""The document structure contract for the one-page investor deal summary.

This module is the single source of truth for *what the document contains* -
its regions, sections, field slots, value kinds, limits and allowed values -
independent of any particular company. The extraction schema, the PDF layout
and the human-readable template in ``templates/DOCUMENT_STRUCTURE.md`` are all
derived from it, so a change here propagates rather than drifting.

Run ``python -m app.output.document_structure`` to regenerate that template.

Nothing in this file describes a specific company. Placeholders are written in
square brackets and are what the renderer prints when a slot is deliberately
left blank in a specimen.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from typing import Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Page contract
# ----------------------------------------------------------------------
PAGE = {
    "size": "US Letter",
    "orientation": "portrait",
    "width_pt": 612.0,
    "height_pt": 792.0,
    "pages": 1,
    "margin_x_pt": 36.0,
    "margin_top_pt": 34.0,
    "margin_bottom_pt": 34.0,
    "body_left_column_pt": 297.0,
    "body_right_column_pt": 221.0,
    "gutter_pt": 22.0,
    "column_split": "57% narrative (left) / 43% evidence (right)",
}

TYPOGRAPHY = {
    "family": "Open Sans, falling back to Arial, Helvetica, DejaVu Sans",
    "company_pt": 20.0,
    "tagline_pt": 8.5,
    "section_label_pt": 6.6,
    "metric_label_pt": 6.0,
    "metric_value_pt": 12.0,
    "body_pt": 8.4,
    "list_pt": 8.2,
    "footer_pt": 6.8,
    "min_body_pt": 7.5,
    "fit_policy": (
        "Sizes and spacing step down through a bounded ladder until the content "
        "fits one page; body text never goes below 7.5pt, and a two-page result "
        "is an error rather than a silent outcome."
    ),
}

CONFIDENCE = {
    "scale": "float 0.0 - 1.0",
    "high": ">= 0.85 - stated plainly in the deck",
    "medium": "0.60 - 0.84 - stated partially, or implied by layout or adjacency",
    "low": "< 0.60 - inferred; flagged in the footer caveat line",
    "absent": "0.0 with a null value and an empty source_slides list",
    "flag_threshold": 0.60,
}

# Every extracted slot carries this envelope in the output JSON.
EVIDENCE_ENVELOPE: Tuple[Tuple[str, str], ...] = (
    ("value", "The extracted value, or null when the deck does not supply it."),
    ("confidence", "Float 0.0-1.0. See the confidence scale."),
    ("source_slides", "Array of integer slide numbers the value was read from."),
    (
        "note",
        "Optional qualifier: how a figure was derived, which slides disagree, or "
        "why confidence is low. Null when the value is stated plainly.",
    ),
)

PROVENANCE: Tuple[Tuple[str, str], ...] = (
    ("source_filename", "Name of the ingested deck file."),
    ("source_page_count", "Slide or page count detected at ingestion."),
    ("extracted_at", "UTC ISO-8601 timestamp of the extraction run."),
    ("model", "Model identifier used for extraction."),
    ("input_tokens", "Prompt tokens consumed."),
    ("output_tokens", "Completion tokens produced."),
    ("estimated_cost_usd", "Estimated cost of the run."),
    ("cached", "Whether the result was served from cache."),
    ("ingest_warnings", "Non-fatal ingestion warnings (unreadable slides, etc.)."),
    ("truncations", "Any content dropped for length, with the reason."),
)

GROUNDING_RULES: Tuple[str, ...] = (
    "Every printed value must be traceable to a slide in the source deck.",
    "A slot the deck does not supply is left null and prints as 'Not stated' in "
    "muted grey. No benchmark, sector average, or inferred figure is ever "
    "substituted for missing data.",
    "Figures derived arithmetically from deck numbers are permitted, but the "
    "derivation is recorded in `note` and confidence is capped at 0.90.",
    "Where two slides disagree, both figures are recorded and the conflict is "
    "stated in `note` rather than silently resolved.",
    "Never fabricate: revenue, customers, partners, market size, growth, margins, "
    "pipeline, regulatory status, patents, financing terms, valuation, team "
    "credentials, or exit prospects.",
    "The footer states how many fields fell below the confidence flag threshold.",
)


# ----------------------------------------------------------------------
# Field and section model
# ----------------------------------------------------------------------
KINDS = (
    "text",  # short single-line string
    "prose",  # a paragraph, word-capped
    "currency",  # integer USD, rendered abbreviated ($2M, $350K)
    "number",  # bare numeric
    "enum",  # one of allowed_values
    "date_text",  # a date or period as the deck expresses it
    "list_text",  # array of short strings
    "list_object",  # array of records, see item_fields
)


@dataclass(frozen=True)
class Field:
    id: str
    label: str
    kind: str
    required: bool = False
    placeholder: str = ""
    allowed_values: Tuple[str, ...] = ()
    max_items: Optional[int] = None
    max_words: Optional[int] = None
    item_fields: Tuple[Tuple[str, str], ...] = ()
    printed: bool = True  # False = captured in JSON, not shown on the page
    notes: str = ""


@dataclass(frozen=True)
class Section:
    id: str
    title: str  # printed heading; "" for untitled chrome
    region: str  # header | body_left | body_right | assessment | footer
    layout: str
    fields: Tuple[Field, ...] = ()
    notes: str = ""


# ----------------------------------------------------------------------
# The document
# ----------------------------------------------------------------------
STAGES = (
    "Pre-Seed",
    "Seed",
    "Seed Extension",
    "Series A",
    "Series B",
    "Series C+",
    "Growth",
    "Bridge",
)

SECTIONS: Tuple[Section, ...] = (
    Section(
        id="identity",
        title="",
        region="header",
        layout="identity_block",
        notes=(
            "Company identity on the left, stage badge right-aligned on the same "
            "baseline. Tagline, website and sector sit on one line beneath the name."
        ),
        fields=(
            Field("company_name", "Company", "text", True, "[COMPANY NAME]"),
            Field(
                "tagline",
                "Tagline",
                "text",
                False,
                "[One-line positioning statement, in the deck's own words]",
                max_words=12,
            ),
            Field("website", "Website", "text", False, "[domain.com]"),
            Field(
                "stage",
                "Stage",
                "enum",
                False,
                "[STAGE]",
                allowed_values=STAGES,
                notes="Only if the deck states or clearly implies it; note the inference.",
            ),
            Field("sector", "Sector", "text", True, "[Sector / Industry]"),
            Field(
                "sub_sector",
                "Sub-sector",
                "text",
                False,
                "[Specific sub-sector and regulatory class]",
                printed=False,
                notes="Held in JSON; surfaces on the page only if the sector line is short.",
            ),
            Field("hq_location", "HQ", "text", False, "[City, Country]", printed=False),
            Field("founded_year", "Founded", "number", False, "[YYYY]", printed=False),
        ),
    ),
    Section(
        id="deal_strip",
        title="",
        region="header",
        layout="metric_strip",
        notes=(
            "Five equal cells across the full width, directly beneath the identity "
            "block. Label above value. An unsupplied cell prints 'Not stated'."
        ),
        fields=(
            Field("raise_amount_usd", "RAISE", "currency", True, "[$X.XM]"),
            Field("pre_money_valuation_usd", "PRE-MONEY", "currency", False, "[$X.XM]"),
            Field(
                "instrument",
                "INSTRUMENT",
                "text",
                False,
                "[Instrument, rate, discount, cap]",
                max_words=12,
            ),
            Field("amount_committed_usd", "COMMITTED", "currency", False, "[$XXXK]"),
            Field(
                "close_date",
                "CLOSE",
                "date_text",
                False,
                "[Target close, or tranche schedule]",
                max_words=10,
            ),
            Field("min_check_usd", "Min check", "currency", False, "[$XXK]", printed=False),
        ),
    ),
    Section(
        id="problem",
        title="PROBLEM",
        region="body_left",
        layout="prose_block",
        notes="What is broken today, quantified as the deck quantifies it.",
        fields=(
            Field(
                "problem",
                "Problem",
                "prose",
                True,
                "[The problem as the deck frames it: who suffers it, how large it is, "
                "and what it costs. Use the deck's own figures and cite nothing else.]",
                max_words=60,
            ),
        ),
    ),
    Section(
        id="solution",
        title="SOLUTION",
        region="body_left",
        layout="prose_block",
        notes="What the company sells and the mechanism by which it works.",
        fields=(
            Field(
                "solution",
                "Solution",
                "prose",
                True,
                "[The product and its mechanism of action, in concrete terms: what it "
                "is, what it does, and how it is delivered to the user.]",
                max_words=55,
            ),
        ),
    ),
    Section(
        id="business_model",
        title="BUSINESS MODEL",
        region="body_left",
        layout="prose_block",
        notes="How revenue is earned. Include price points and margins where stated.",
        fields=(
            Field(
                "business_model",
                "Business model",
                "prose",
                True,
                "[Revenue model, pricing, unit economics and margin structure as "
                "stated in the deck. Name the model type where it is recognisable.]",
                max_words=50,
            ),
        ),
    ),
    Section(
        id="go_to_market",
        title="GO-TO-MARKET",
        region="body_left",
        layout="prose_block",
        notes="Route to the customer, and who inside the customer actually buys.",
        fields=(
            Field(
                "go_to_market",
                "Go-to-market",
                "prose",
                False,
                "[Channels, named partners or distributors, sales motion, and the "
                "identified economic buyer.]",
                max_words=45,
            ),
        ),
    ),
    Section(
        id="use_of_funds",
        title="USE OF FUNDS",
        region="body_left",
        layout="bullet_list",
        notes="Line items only, in the deck's order. No invented allocations.",
        fields=(
            Field(
                "use_of_funds",
                "Use of funds",
                "list_text",
                False,
                "[Funded workstream or milestone]",
                max_items=5,
                max_words=12,
            ),
        ),
    ),
    Section(
        id="traction",
        title="TRACTION",
        region="body_right",
        layout="metric_grid",
        notes=(
            "Two-column grid of evidence cells. Each cell prints the value above a "
            "muted 'label - period' caption. Only milestones the deck evidences."
        ),
        fields=(
            Field(
                "traction_metrics",
                "Traction",
                "list_object",
                False,
                "[Evidenced milestone]",
                max_items=6,
                item_fields=(
                    ("label", "Short metric name, e.g. 'Product status', 'Pilot sites'."),
                    ("value", "The evidenced fact, with its figure. Max 12 words."),
                    ("period", "When it was true, as the deck dates it, or 'Current'."),
                    ("source_slide", "Integer slide number carrying the claim."),
                ),
            ),
        ),
    ),
    Section(
        id="market",
        title="MARKET",
        region="body_right",
        layout="market_trio",
        notes=(
            "TAM / SAM / SOM as three abbreviated figures on one row, with the "
            "sizing methodology in a prose note beneath. Any figure the deck omits "
            "prints 'Not stated' rather than being derived from the other two."
        ),
        fields=(
            Field("tam_usd", "TAM", "currency", False, "[$X.XB]"),
            Field("sam_usd", "SAM", "currency", False, "[$X.XB]"),
            Field("som_usd", "SOM", "currency", False, "[$XXXM]"),
            Field(
                "market_note",
                "Sizing basis",
                "prose",
                False,
                "[How the deck derives these figures - unit counts, price per unit, "
                "penetration assumption and time horizon - plus any adjacent markets "
                "the deck names separately.]",
                max_words=45,
            ),
        ),
    ),
    Section(
        id="team",
        title="TEAM",
        region="body_right",
        layout="roster",
        notes=(
            "Name and role in ink, the claimed credential in muted grey after a "
            "separator. Only credentials the deck itself asserts."
        ),
        fields=(
            Field(
                "team",
                "Team",
                "list_object",
                False,
                "[Named operator or advisor]",
                max_items=5,
                item_fields=(
                    ("name", "Name and post-nominals as the deck gives them."),
                    ("role", "Title, plus commitment level where stated (Full-Time)."),
                    ("background", "The credential the deck claims. Max 10 words."),
                ),
            ),
        ),
    ),
    Section(
        id="competition",
        title="COMPETITION",
        region="body_right",
        layout="competitor_list",
        notes=(
            "Named competitors separated by a middot, then the differentiation "
            "statement. Claims the company makes about itself are attributed "
            "('claimed', 'the deck states')."
        ),
        fields=(
            Field(
                "competitors",
                "Competitors",
                "list_text",
                False,
                "[Competitor name (category, price point)]",
                max_items=4,
                max_words=10,
            ),
            Field(
                "differentiation",
                "Differentiation",
                "prose",
                False,
                "[What the company claims separates it, with the claim attributed to "
                "the deck rather than asserted as established fact.]",
                max_words=45,
            ),
        ),
    ),
    Section(
        id="assessment",
        title="TEN Capital analysis - AI-generated",
        region="assessment",
        layout="three_column_band",
        notes=(
            "A ruled band across the foot of the page in three equal columns. This "
            "is the only region containing analysis rather than extraction, and it "
            "is labelled as such. Each column takes exactly three bullets."
        ),
        fields=(
            Field(
                "key_strengths",
                "STRENGTHS",
                "list_text",
                True,
                "[An evidenced strength, with the specific fact that supports it]",
                max_items=3,
                max_words=16,
            ),
            Field(
                "key_risks",
                "RISKS",
                "list_text",
                True,
                "[A material risk, stated concretely - including internal "
                "inconsistencies between slides]",
                max_items=3,
                max_words=16,
            ),
            Field(
                "missing_information",
                "REQUEST FROM FOUNDER",
                "list_text",
                True,
                "[Diligence item the deck does not answer, phrased as an ask]",
                max_items=3,
                max_words=16,
            ),
        ),
    ),
    Section(
        id="footer",
        title="",
        region="footer",
        layout="footer_line",
        notes=(
            "One centred line, plus a caveat line whenever any field fell below the "
            "confidence flag threshold."
        ),
        fields=(
            Field(
                "footer_line",
                "Footer",
                "text",
                True,
                "Generated by TEN Capital - [SOURCE FILENAME] - [DD Mon YYYY] - Internal use only",
            ),
            Field(
                "confidence_caveat",
                "Confidence caveat",
                "text",
                False,
                "[N] field(s) - below 60% confidence - verify before relying on it",
                notes="Printed only when at least one field is below the flag threshold.",
            ),
        ),
    ),
)


# ----------------------------------------------------------------------
# Accessors
# ----------------------------------------------------------------------
def section(section_id: str) -> Optional[Section]:
    return next((s for s in SECTIONS if s.id == section_id), None)


def all_fields() -> List[Field]:
    return [f for s in SECTIONS for f in s.fields]


def printed_fields() -> List[Field]:
    return [f for f in all_fields() if f.printed]


def extraction_field_ids() -> List[str]:
    """Field ids the extraction pass must fill (everything but rendered chrome)."""
    return [f.id for f in all_fields() if f.id not in ("footer_line", "confidence_caveat")]


def sections_in(region: str) -> List[Section]:
    return [s for s in SECTIONS if s.region == region]


# ----------------------------------------------------------------------
# Template rendering
# ----------------------------------------------------------------------
_REGION_TITLES: Dict[str, str] = {
    "header": "Header",
    "body_left": "Body - left column (narrative)",
    "body_right": "Body - right column (evidence)",
    "assessment": "Assessment band",
    "footer": "Footer",
}


def _fmt_cell(value: str) -> str:
    return (value or "-").replace("|", r"\|")


def _field_row(f: Field) -> str:
    limits: List[str] = []
    if f.max_items:
        limits.append(f"max {f.max_items} items")
    if f.max_words:
        limits.append(f"max {f.max_words} words")
    allowed = ", ".join(f.allowed_values) if f.allowed_values else "-"
    return "| `{id}` | {label} | {kind} | {req} | {ph} | {limits} | {allowed} |".format(
        id=f.id,
        label=_fmt_cell(f.label),
        kind=f.kind + ("" if f.printed else " *(json only)*"),
        req="yes" if f.required else "no",
        ph=_fmt_cell(f.placeholder),
        limits=_fmt_cell(", ".join(limits)),
        allowed=_fmt_cell(allowed),
    )


def render_markdown() -> str:
    out: List[str] = []
    add = out.append

    add("# Investor Deal Summary - One-Page Document Structure")
    add("")
    add(
        "_Structure template v1.0. Generated from `app/output/document_structure.py` - "
        "edit that module, not this file._"
    )
    add("")
    add(
        "The document contract for the single-page investor summary produced from any "
        "uploaded pitch deck. It defines regions, sections, field slots, value kinds, "
        "limits and allowed values. It contains no company-specific content: every "
        "value below is a placeholder describing what belongs in the slot."
    )
    add("")

    # -- page contract
    add("## Page contract")
    add("")
    add(f"- **Size / orientation:** {PAGE['size']}, {PAGE['orientation']} "
        f"({PAGE['width_pt']:.0f} x {PAGE['height_pt']:.0f} pt)")
    add(f"- **Pages:** exactly {PAGE['pages']}")
    add(f"- **Margins (pt):** x {PAGE['margin_x_pt']:.0f}, top {PAGE['margin_top_pt']:.0f}, "
        f"bottom {PAGE['margin_bottom_pt']:.0f}")
    add(f"- **Columns:** {PAGE['column_split']} - left {PAGE['body_left_column_pt']:.0f} pt, "
        f"right {PAGE['body_right_column_pt']:.0f} pt, gutter {PAGE['gutter_pt']:.0f} pt")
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

    # -- reading order
    add("## Reading order")
    add("")
    add("```")
    add("+--------------------------------------------------------------+")
    add("| COMPANY NAME                                       [ STAGE ] |")
    add("| tagline - website - sector                                   |")
    add("+--------------------------------------------------------------+")
    add("| RAISE | PRE-MONEY | INSTRUMENT | COMMITTED |      CLOSE      |")
    add("+---------------------------------+----------------------------+")
    add("| PROBLEM                         | TRACTION                   |")
    add("| SOLUTION                        |   (2-col metric grid)      |")
    add("| BUSINESS MODEL                  | MARKET                     |")
    add("| GO-TO-MARKET                    |   TAM | SAM | SOM + basis  |")
    add("| USE OF FUNDS                    | TEAM                       |")
    add("|                                 | COMPETITION                |")
    add("+---------------------------------+----------------------------+")
    add("| TEN Capital analysis - AI-generated                          |")
    add("| STRENGTHS      | RISKS           | REQUEST FROM FOUNDER      |")
    add("+--------------------------------------------------------------+")
    add("| Generated by TEN Capital - [FILE] - [DATE] - Internal use    |")
    add("+--------------------------------------------------------------+")
    add("```")
    add("")

    # -- evidence envelope
    add("## Evidence envelope")
    add("")
    add("Every extracted field is stored as an object with this shape, not as a bare value:")
    add("")
    add("| Property | Meaning |")
    add("|---|---|")
    for name, meaning in EVIDENCE_ENVELOPE:
        add(f"| `{name}` | {meaning} |")
    add("")
    add("**Confidence scale**")
    add("")
    for key in ("high", "medium", "low", "absent"):
        add(f"- **{key}** - {CONFIDENCE[key]}")
    add(f"- Fields below **{CONFIDENCE['flag_threshold']}** are counted in the footer caveat.")
    add("")

    # -- grounding
    add("## Grounding rules")
    add("")
    for rule in GROUNDING_RULES:
        add(f"- {rule}")
    add("")

    # -- sections by region
    add("## Sections")
    add("")
    for region, region_title in _REGION_TITLES.items():
        region_sections = sections_in(region)
        if not region_sections:
            continue
        add(f"### {region_title}")
        add("")
        for sec in region_sections:
            heading = sec.title or f"({sec.id} - untitled chrome)"
            add(f"#### {heading}")
            add("")
            add(f"- **id:** `{sec.id}`")
            add(f"- **layout:** `{sec.layout}`")
            if sec.notes:
                add(f"- **notes:** {sec.notes}")
            add("")
            add("| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |")
            add("|---|---|---|---|---|---|---|")
            for f in sec.fields:
                add(_field_row(f))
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

    # -- provenance
    add("## Provenance block")
    add("")
    add("Recorded once per document in the output JSON, outside the field map:")
    add("")
    add("| Key | Meaning |")
    add("|---|---|")
    for name, meaning in PROVENANCE:
        add(f"| `{name}` | {meaning} |")
    add("")

    # -- json skeleton
    add("## Output JSON skeleton")
    add("")
    add("```json")
    add("{")
    body: List[str] = []
    for f in all_fields():
        if f.id in ("footer_line", "confidence_caveat"):
            continue
        empty = "[]" if f.kind.startswith("list") else "null"
        body.append(
            f'  "{f.id}": {{ "value": {empty}, "confidence": 0.0, '
            '"source_slides": [], "note": null }'
        )
    add(",\n".join(body) + ",")
    add('  "provenance": {')
    add(
        ",\n".join(
            f'    "{name}": null' for name, _ in PROVENANCE
        )
    )
    add("  }")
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
