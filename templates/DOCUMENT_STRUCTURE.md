# Investor-framed Vignettes - Document Structure

_Structure template v3.0. Generated from `app/output/document_structure.py` - edit that module, not this file._

The document contract for the investor memo produced from any uploaded pitch deck. It carries **5 investor-framed vignettes** that position the company in familiar deal archetypes. It contains no company-specific content: every value below is a placeholder.

## Purpose

The document does not answer *what does this startup do?* It answers:

> What familiar investment patterns does this opportunity resemble, and why
> might those patterns matter?

Each vignette is named and epigraphed so a partner remembers the frame rather than the paragraph, and its evidence is tabulated rather than narrated so every claim stays attached to a named element.

## Page contract

- **Size / orientation:** US Letter, portrait (8.5 x 11.0 in)
- **Margins (in):** left 1.0, right 1.0, top 0.75, bottom 0.75
- **Length:** flows to length - typically 4 to 6 pages for five vignettes
- **Layout:** single column; each vignette is a titled block, kept off a page break
- **Type:** Open Sans, falling back to Arial, Helvetica, DejaVu Sans
- **Sizes (pt):** document_title 16.0, vignette_marker 13.0, archetype_title 11.0, epigraph 11.0, label 11.0, body 11.0, table_header 10.0, table_body 10.0, footer 7.0
- **Note:** The reference document sets titles bold at 16 and 13pt and runs every other element at 11pt, distinguishing labels from prose by weight rather than size. Keep that: a single body size is what makes the page scan.

## Reading order

```
[COMPANY] - Investor-framed Vignettes            <- 16pt bold

VIGNETTE 1                                       <- 13pt bold
The Evocative Title - Qualifying Subtitle        <- 11pt bold
"A one-line aphorism capturing the frame."       <- 11pt, quoted

Investment Thesis                                <- bold label
    [55-90 words]
Deck-Cited Evidence                              <- bold label
    +---------------------+-------------------------------+
    | ELEMENT             | EVIDENCE FROM DECK            |
    +---------------------+-------------------------------+
    | [Named element]     | [Fact with figures, Slide N]  |
    | [Named element]     | [Fact with figures, Slide N]  |
    | [Named element]     | [Fact with figures, Slide N]  |
    +---------------------+-------------------------------+
Return Model                                     <- bold label
    [30-60 words]
Gating Milestone                                 <- bold label
    [12-35 words]
Red Flag                                         <- bold label
    +-----------------------------------------------------+
    | [22-50 words, in a bordered callout box]             |
    +-----------------------------------------------------+
Closing IC Question                              <- bold label
    [12-30 words]

VIGNETTE 2 ... 5                                 <- same shape

[Title]  [Page]  Compiled on [DATE] by TEN Capital Network  [logo]
```

## Sections

### (header - untitled chrome)

- **id:** `header`
- **region:** `header`
- **layout:** `document_title`
- **notes:** One bold title line. No subtitle, no description paragraph.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `document_title` | Document title | text | yes | [COMPANY] - Investor-framed Vignettes | - | - |
| `company_name` | Company | text | yes | [COMPANY NAME] | - | - |

> `document_title`: Rendered from DOCUMENT_TITLE_PATTERN; not extracted.

### VIGNETTE N

- **id:** `vignette`
- **region:** `vignette`
- **layout:** `titled_block`
- **notes:** Repeated exactly 5 times. The marker VIGNETTE N sits above an evocative title and a one-line epigraph, then six labelled parts. Two of them are tables, not prose.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `archetype_title` | Archetype title | text | yes | [An evocative, memorable name for the frame - optionally 'Name - Qualifying Subtitle'] | 2-10 words | - |
| `archetype` | Standard archetype | text *(json only)* | yes | [The recognisable investor archetype this title maps to] | - | - |
| `epigraph` | Epigraph | epigraph | yes | [A one-line aphorism capturing the frame, in double quotes] | 8-22 words | - |
| `investment_thesis` | Investment Thesis | prose | yes | [Why this company resembles the archetype, naming the mechanism the deck describes and the analogy an investor would reach for] | 55-90 words | - |
| `deck_cited_evidence` | Deck-Cited Evidence | table | yes | [Named element \| the deck fact supporting it, with figures and a slide reference] | max 40 words, 3 rows | - |
| `return_model` | Return Model | prose | yes | [How money is made and what the return depends on, using the deck's own economics] | 30-60 words | - |
| `gating_milestone` | Gating Milestone | prose | yes | [The single event that must occur before the thesis can advance, with its stated date] | 12-35 words | - |
| `red_flag` | Red Flag | callout | yes | [The most material risk to this specific frame, stated concretely - rendered in a bordered callout box] | 22-50 words | - |
| `closing_ic_question` | Closing IC Question | prose | yes | [The question to put to the founder, targeting the weakest link in this frame] | 12-30 words | - |
| `confidence` | Confidence | enum *(json only)* | yes | [high \| medium \| low] | - | high, medium, low |
| `dimension` | Dimension | enum *(json only)* | yes | [Which dimension of the deal this frame illuminates] | - | market, business_model, defensibility, growth, strategic |
| `supporting_slides` | Supporting slides | list_text *(json only)* | yes | [Every slide number the vignette draws on] | - | - |

> `archetype_title`: Not the textbook label. The reference uses 'The Retrofit Wedge', 'The Trojan Horse - Hospitality Beachhead to Platform'. The standard archetype it maps to is recorded separately.

> `archetype`: Kept for the selector and the JSON; the page prints the title.

> `epigraph`: Printed in quotation marks beneath the title. It should state the pattern, not the company - memorable enough to be repeated in an IC discussion.

`deck_cited_evidence` table shape - 3 rows under a fixed header:

| ELEMENT | EVIDENCE FROM DECK |
|---|---|
| [named element] | [deck fact with figures and slide] |
| [named element] | [deck fact with figures and slide] |
| [named element] | [deck fact with figures and slide] |

> `deck_cited_evidence`: Exactly three rows. The left cell names what the evidence is about (2-4 words); the right cell carries the fact with its figures. Tabulating this is what stops unsourced detail drifting into the prose.

> `red_flag`: A single-cell bordered table in the reference document, which is what makes it impossible to skim past. One risk, the one that would break THIS frame - not a generic risk list.

> `confidence`: Drives the low-evidence caveat; not printed per vignette.

> `dimension`: Used to enforce that the five frames are not near-duplicates.

> `supporting_slides`: Slide references appear inline in the evidence table.

### (footer - untitled chrome)

- **id:** `footer`
- **region:** `footer`
- **layout:** `footer_line`
- **notes:** The TEN Capital single-line centred footer, per the house standard: title, page number, compilation line, logo.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `footer_line` | Footer | text | yes | [Document Title]   [PAGE#]   Compiled on [DATE] by TEN Capital Network | - | - |
| `source_note` | Source note | text | yes | Analysis based solely on information supplied in the deck: [SOURCE FILENAME], [N] slides. | - | - |
| `confidence_caveat` | Confidence caveat | text | no | [N] vignette(s) rest on limited deck evidence - verify before relying on them | - | - |

> `confidence_caveat`: Printed only when a vignette's confidence is low.

## Word budget

Per vignette, the parts that carry prose:

| Part | Words |
|---|---|
| Archetype title | 2-10 |
| Epigraph | 8-22 |
| Investment Thesis | 55-90 |
| Deck-Cited Evidence | 0-40 |
| Return Model | 30-60 |
| Gating Milestone | 12-35 |
| Red Flag | 22-50 |
| Closing IC Question | 12-30 |
| **Total per vignette** | **141-337** |

## Archetype selection

- 8 to 12 candidate archetypes are generated and scored.
- The highest-scoring **5** distinct frames are printed.
- Selection maximises coverage across the five dimensions below. Two frames resting on the same evidence and leading to the same question are treated as duplicates, and the lower-scoring one is dropped.

Each candidate is scored out of 100:

| Component | Weight | Meaning |
|---|---|---|
| `evidence_strength` | 30 | How directly the deck supports this framing. |
| `investor_relevance` | 20 | How much the frame helps a partner decide. |
| `distinctiveness` | 15 | How much it adds that the other frames do not. |
| `business_model_fit` | 15 | How well it matches the economics the deck describes. |
| `traction_validation_fit` | 10 | Whether shown validation is consistent with it. |
| `strategic_insight` | 10 | Whether it reveals something a summary would miss. |

A good set collectively covers these dimensions:

| Dimension | Illuminates |
|---|---|
| `market` | Market & category |
| `business_model` | Business model |
| `defensibility` | Defensibility |
| `growth` | Growth & distribution |
| `strategic` | Strategic & inflection |

## Grounding

Every extracted item is classified internally as one of:

| Class | Meaning |
|---|---|
| `FACT` | Explicitly stated in the deck. |
| `CALCULATION` | Derived arithmetically from numbers the deck supplies. |
| `INTERPRETATION` | A reasonable investor reading of several facts. Must be marked as such in the language, never presented as fact. |
| `UNKNOWN` | Not supplied in the deck. Never filled with an assumption. |

**Rules**

- Every claim must be traceable to a slide in the source deck.
- Never present an INTERPRETATION as a FACT, and never fill an UNKNOWN with an assumption.
- Never fabricate revenue, customers, partners, market size, growth, margins, pipeline, regulatory status, patents, financing, valuation, team experience, or exit opportunities.
- The evidence table carries figures; the prose may interpret them but may not introduce figures the table does not support.
- The epigraph is rhetorical, not evidential - it must not assert a fact the deck has not established.
- Where evidence is thin, hedge explicitly and set the vignette's confidence to low. A frankly hedged vignette is correct output.
- Do not force an archetype the evidence does not support.
- Promotional language is barred unless quoted from the deck and attributed.

Where evidence is insufficient, use hedging language such as:

- "The deck suggests..."
- "This could resemble..."
- "Based on the stated..."
- "If validated..."
- "The deck does not establish..."

**Barred language** (unless quoted from the deck and attributed): revolutionary, game-changing, world-class, unprecedented, guaranteed, dominant, massive opportunity.

## Output JSON skeleton

```json
{
  "profile": { "company_name": "", "one_sentence_description": "", "...": [] },
  "candidates": [
    { "archetype": "", "dimension": "", "rationale": "",
      "evidence_strength": 0, "investor_relevance": 0, "distinctiveness": 0, "business_model_fit": 0, "traction_validation_fit": 0, "strategic_insight": 0,
      "supporting_slides": [], "selected": false }
  ],
  "vignettes": [
    {
      "number": 1,
      "archetype_title": "",
      "archetype": "",
      "epigraph": "",
      "investment_thesis": "",
      "deck_cited_evidence": [ { "element": "", "evidence": "", "slides": [] } ],
      "return_model": "",
      "gating_milestone": "",
      "red_flag": "",
      "closing_ic_question": "",
      "confidence": "",
      "dimension": "",
      "supporting_slides": []
    }
  ],
  "coverage_note": "",
  "validation_notes": [],
  "provenance": { "source_filename": "", "source_page_count": 0, "model": "" }
}
```

