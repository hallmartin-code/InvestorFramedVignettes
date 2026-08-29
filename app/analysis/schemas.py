"""Response schemas for the three analysis passes.

The API's schema grammar imposes three limits that shape everything here, and
each was found the hard way:

* ``minimum``/``maximum`` and ``maxItems`` are rejected outright. Ranges and
  caps therefore live in field descriptions and are enforced in Python.
* At most **16 union-typed parameters** per schema. So nothing is nullable:
  absence is an empty string or an empty list, normalised on arrival.
* The compiled grammar has a size ceiling. Deeply repeated object shapes blow
  it, so each pass keeps its schema flat and small - which is also why the work
  is split across three passes rather than one.

Splitting the passes is not only a grammar workaround: it enforces the order
the brief requires. Facts are established before any framing is formed from
them, and the framing is scored before any of it is written up.
"""

from __future__ import annotations

from typing import Any, Dict, List

from app.analysis.archetype_library import DIMENSIONS
from app.models.analysis import CompanyProfile
from app.output import document_structure as ds

ABSENT = 'Use "" (or []) if the deck does not supply this.'

_STR = {"type": "string"}
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_INT_LIST = {"type": "array", "items": {"type": "integer"}}

# Fields on CompanyProfile that are lists of short strings.
_PROFILE_LISTS = {
    "market",
    "traction",
    "customers",
    "unit_economics",
    "regulatory",
    "ip",
    "competition",
    "go_to_market",
    "team",
    "partnerships",
    "fundraise",
    "milestones",
    "risks",
    "exit_context",
    "missing_information",
}


# ----------------------------------------------------------------------
# Pass A - the company fact model
# ----------------------------------------------------------------------
def facts_schema() -> Dict[str, Any]:
    properties: Dict[str, Any] = {}
    for name in CompanyProfile.model_fields:
        if name == "evidence":
            continue
        if name in _PROFILE_LISTS:
            properties[name] = {**_STR_LIST, "description": f"Short factual strings. {ABSENT}"}
        else:
            properties[name] = {**_STR, "description": ABSENT}

    properties["evidence"] = {
        "type": "array",
        "description": (
            "One record per non-trivial fact, 20-40 entries. Each must quote text "
            "that genuinely appears on the cited slide."
        ),
        "items": {
            "type": "object",
            "properties": {
                "claim": {**_STR, "description": "The fact in one short sentence."},
                "source_slide": {"type": "integer", "description": "Slide number."},
                "source_text": {
                    **_STR,
                    "description": "Verbatim quote from that slide, 4-25 words.",
                },
                "confidence": {**_STR, "description": "high, medium or low."},
            },
            "required": ["claim", "source_slide", "source_text", "confidence"],
            "additionalProperties": False,
        },
    }

    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


# ----------------------------------------------------------------------
# Pass B - scored candidate archetypes
# ----------------------------------------------------------------------
def archetypes_schema() -> Dict[str, Any]:
    scores = {
        name: {
            "type": "number",
            "description": f"0 to {weight}. {meaning}",
        }
        for name, weight, meaning in ds.SCORING
    }

    candidate = {
        "type": "object",
        "properties": {
            "archetype": {
                **_STR,
                "description": "Investor-recognisable label, 2-6 words.",
            },
            "dimension": {
                **_STR,
                "description": "Exactly one of: " + ", ".join(DIMENSIONS) + ".",
            },
            "rationale": {
                **_STR,
                "description": "One or two sentences naming the deck facts behind it.",
            },
            **scores,
            "supporting_slides": {
                **_INT_LIST,
                "description": "Slide numbers carrying the evidence.",
            },
        },
        "required": ["archetype", "dimension", "rationale", "supporting_slides"]
        + [name for name, _, _ in ds.SCORING],
        "additionalProperties": False,
    }

    return {
        "type": "object",
        "properties": {
            "candidates": {
                "type": "array",
                "description": "8 to 12 scored candidates. Include weak ones, scored honestly.",
                "items": candidate,
            },
            "coverage_note": {
                **_STR,
                "description": (
                    "One sentence on which dimensions this deck can and cannot "
                    "support with evidence."
                ),
            },
        },
        "required": ["candidates", "coverage_note"],
        "additionalProperties": False,
    }


# ----------------------------------------------------------------------
# Pass C - the written vignettes
# ----------------------------------------------------------------------
def _budget(field_id: str) -> str:
    lo, hi = ds.word_budget().get(field_id, (None, None))
    if lo and hi:
        return f" {lo}-{hi} words."
    if hi:
        return f" Max {hi} words."
    return ""


def vignettes_schema() -> Dict[str, Any]:
    fields = {f.id: f for f in ds.vignette_fields()}

    vignette = {
        "type": "object",
        "properties": {
            "archetype": {
                **_STR,
                "description": "The selected label, unchanged from the input.",
            },
            "investor_frame": {
                **_STR,
                "description": (
                    "How an investor would mentally categorise the opportunity. Write "
                    "the pattern, not the company." + _budget("investor_frame")
                ),
            },
            "why_it_fits": {
                **_STR,
                "description": (
                    "Why this company resembles the archetype, naming the mechanism "
                    "the deck describes." + _budget("why_it_fits")
                ),
            },
            "evidence": {
                "type": "array",
                "description": (
                    "Two or three concrete deck facts, each with its slide numbers. "
                    "Not interpretation, not a restatement of why_it_fits."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "statement": {
                            **_STR,
                            "description": "The fact, 8-18 words, with its figure where given.",
                        },
                        "slides": {**_INT_LIST, "description": "Slides the fact came from."},
                    },
                    "required": ["statement", "slides"],
                    "additionalProperties": False,
                },
            },
            "investment_logic": {
                **_STR,
                "description": (
                    "What would make this archetype attractive if it holds. "
                    "Conditional, not promissory." + _budget("investment_logic")
                ),
            },
            "key_question": {
                **_STR,
                "description": (
                    "The question to validate before relying on this thesis, targeting "
                    "the weakest link in this frame." + _budget("key_question")
                ),
            },
            "confidence": {
                **_STR,
                "description": (
                    "high (several explicit quantified facts), medium (partly "
                    "interpretation), or low (thinly evidenced)."
                ),
            },
            "supporting_slides": {
                **_INT_LIST,
                "description": "Every slide the vignette draws on.",
            },
        },
        "required": [
            "archetype",
            "investor_frame",
            "why_it_fits",
            "evidence",
            "investment_logic",
            "key_question",
            "confidence",
            "supporting_slides",
        ],
        "additionalProperties": False,
    }

    return {
        "type": "object",
        "properties": {
            "vignettes": {
                "type": "array",
                "description": (
                    f"Exactly {ds.VIGNETTE_COUNT} vignettes, in the order the "
                    "archetypes were given."
                ),
                "items": vignette,
            }
        },
        "required": ["vignettes"],
        "additionalProperties": False,
    }


def schema_sizes() -> Dict[str, int]:
    """Serialized size of each schema - the grammar ceiling is real."""
    import json

    return {
        "facts": len(json.dumps(facts_schema())),
        "archetypes": len(json.dumps(archetypes_schema())),
        "vignettes": len(json.dumps(vignettes_schema())),
    }


def union_count(node: Any) -> int:
    """Union-typed parameters in a schema. The API allows at most 16."""
    count = 0
    if isinstance(node, dict):
        if isinstance(node.get("type"), list) or "anyOf" in node:
            count += 1
        for value in node.values():
            count += union_count(value)
    elif isinstance(node, list):
        for value in node:
            count += union_count(value)
    return count
