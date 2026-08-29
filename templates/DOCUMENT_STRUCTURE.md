# Investor Deal Archetypes - One-Page Document Structure

_Structure template v2.0. Generated from `app/output/document_structure.py` - edit that module, not this file._

The document contract for the single-page investor summary produced from any uploaded pitch deck. The page carries **5 investor-framed vignettes** that position the company in familiar deal archetypes. It defines regions, the parts of a vignette, word budgets and limits, and contains no company-specific content: every value below is a placeholder.

## Purpose

The document does not answer *what does this startup do?* It answers:

> What familiar investment patterns does this opportunity resemble, and why
> might those patterns matter?

It should move a reader from company information, to investment pattern recognition, to thesis, to validation question in 60-90 seconds.

## Page contract

- **Size / orientation:** US Letter, portrait (612 x 792 pt)
- **Pages:** exactly 1
- **Margins (pt):** x 42, top 38, bottom 34
- **Layout:** single column - five stacked vignette cards between a header and a footer
- **Type:** Open Sans, falling back to Arial, Helvetica, DejaVu Sans
- **Sizes (pt):** company 20.0, subtitle 10.5, description 8.6, archetype 10.5, label 6.4, body 8.4, evidence 8.2, source 6.6, footer 6.8
- **Floor:** body text never below 7.5 pt
- **Fit policy:** Sizes and spacing step down through a bounded ladder until the five vignettes fit one page; body and evidence text never go below 7.5pt, and a two-page result is an error rather than a silent outcome. If the floor is reached, generated copy is shortened - never the type.

## Reading order

```
+--------------------------------------------------------------+
| COMPANY NAME                                                 |
| Investor Deal Archetypes                                     |
| [one-line company description]                               |
+--------------------------------------------------------------+
| 1 | ARCHETYPE NAME                                     (o)   |
|     Investor Frame   ...                                     |
|     Why It Fits      ...                                     |
|     Deck Evidence    - ...                                   |
|                      - ...                                   |
|     Investment Logic ...                                     |
|     Key Question     ...              Source: Slides 5, 8    |
+--------------------------------------------------------------+
| 2 | ARCHETYPE NAME                                           |
| 3 | ARCHETYPE NAME                                           |
| 4 | ARCHETYPE NAME                                           |
| 5 | ARCHETYPE NAME                                           |
+--------------------------------------------------------------+
| Source: Company Pitch Deck - [FILE] - [N] slides             |
| Analysis based solely on information supplied in the deck    |
+--------------------------------------------------------------+
```

## Sections

### (header - untitled chrome)

- **id:** `header`
- **region:** `header`
- **layout:** `identity_block`
- **notes:** Company name, the fixed document subtitle, and a one-line description in the deck's own terms, above a full-width rule.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `company_name` | Company | text | yes | [COMPANY NAME] | - | - |
| `document_subtitle` | Subtitle | text | yes | Investor Deal Archetypes | - | - |
| `one_sentence_description` | Description | prose | yes | [What the company does, in the deck's own terms] | max 25 words | - |
| `sector` | Sector | text | no | [Sector / sub-sector] | - | - |
| `stage` | Stage | text | no | [Stage, only if the deck states it] | - | - |

> `document_subtitle`: Fixed string; not extracted.

### N | ARCHETYPE NAME

- **id:** `vignette`
- **region:** `vignette`
- **layout:** `numbered_card`
- **notes:** Repeated exactly 5 times. Each card is a numbered rule, the archetype in small caps, then five labelled parts. Target 90-130 words per vignette across all parts.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `archetype` | Archetype | text | yes | [Investor-recognisable label] | 2-6 words | - |
| `investor_frame` | Investor Frame | prose | yes | [One sentence on how an investor would mentally categorise this opportunity - the pattern, not the company] | 15-25 words | - |
| `why_it_fits` | Why It Fits | prose | yes | [One or two sentences on why THIS company resembles the archetype, referencing the mechanism the deck describes] | 25-45 words | - |
| `evidence` | Deck Evidence | list_object | yes | [A concrete fact from the deck - a figure, a named partner, a stated status - not interpretation] | max 18 words, max 3 items | - |
| `investment_logic` | Investment Logic | prose | yes | [One sentence on what would make this archetype attractive if it holds - conditional, not promissory] | 15-30 words | - |
| `key_question` | Key Question | prose | yes | [The question to validate before relying on this thesis - targeting the weakest link in the frame, answerable by the founder] | 10-20 words | - |
| `confidence` | Confidence | enum *(json only)* | yes | [high \| medium \| low] | - | high, medium, low |
| `dimension` | Dimension | enum *(json only)* | yes | [Which dimension of the deal this frame illuminates] | - | market, business_model, defensibility, growth, strategic |
| `supporting_slides` | Supporting slides | list_text | yes | [Every slide number the vignette draws on] | max 12 items | - |

> `archetype`: A familiar mental model beats a creative marketing label.

`evidence` item shape:

| Key | Contents |
|---|---|
| `statement` | The fact, 8-18 words, with its figure where given. |
| `slides` | Array of slide numbers the fact was read from. |

> `evidence`: Two or three bullets. Never a restatement of Why It Fits.

> `confidence`: Drives the confidence dot printed beside the archetype.

> `dimension`: Used to enforce that the five frames are not near-duplicates.

> `supporting_slides`: Printed compactly as "Source: Slides 5, 8, 11".

### (footer - untitled chrome)

- **id:** `footer`
- **region:** `footer`
- **layout:** `footer_line`
- **notes:** A rule, then two centred lines.

| Field | Label | Kind | Required | Placeholder | Limits | Allowed values |
|---|---|---|---|---|---|---|
| `source_line` | Source | text | yes | Source: Company Pitch Deck  -  [SOURCE FILENAME]  -  [N] slides | - | - |
| `disclaimer` | Disclaimer | text | yes | Analysis based solely on information supplied in the deck. Generated by TEN Capital - [DD Mon YYYY] - Internal use only | - | - |
| `confidence_caveat` | Confidence caveat | text | no | [N] vignette(s) rest on limited evidence - verify before relying on them | - | - |

> `confidence_caveat`: Printed only when a vignette's confidence is low.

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
- Where evidence is thin, hedge explicitly in the language and set the vignette's confidence to low. A frankly hedged vignette is correct output.
- Do not force an archetype the evidence does not support; a weaker but honest set of five beats five confident inventions.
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
      "archetype": "",
      "investor_frame": "",
      "why_it_fits": "",
      "evidence": [ { "statement": "", "slides": [] } ],
      "investment_logic": "",
      "key_question": "",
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

