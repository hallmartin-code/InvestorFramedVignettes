"""Choose five distinct archetypes from the scored candidate pool.

Selection is deliberately deterministic Python rather than a second judgement
call to the model. Two reasons: the same candidates always yield the same five,
and the *distinctness* rule can be enforced mechanically instead of hoped for.

The rule that matters is coverage. Five frames that all restate the business
model are five ways of saying one thing; the brief asks for a set that
illuminates different dimensions of the deal. So the selector takes the best
candidate in each dimension first, then fills remaining slots by score.
"""

from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple

from app.analysis.archetype_library import DIMENSIONS, dimension_for
from app.models.analysis import ArchetypeCandidate
from app.output.document_structure import VIGNETTE_COUNT
from app.utils.logging import get_logger

log = get_logger("selector")

# Two candidates whose labels or evidence overlap this much are one idea twice.
_LABEL_OVERLAP = 0.60
_SLIDE_OVERLAP = 0.80

_STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "for", "with", "play",
    "opportunity", "model", "business", "company",
}


def _tokens(label: str) -> set:
    words = re.findall(r"[a-z0-9]+", (label or "").lower())
    return {w for w in words if w not in _STOPWORDS and len(w) > 2}


def _jaccard(left: set, right: set) -> float:
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _duplicates(a: ArchetypeCandidate, b: ArchetypeCandidate) -> bool:
    """Whether two candidates are the same idea relabelled."""
    if _jaccard(_tokens(a.archetype), _tokens(b.archetype)) >= _LABEL_OVERLAP:
        return True
    # Same dimension AND resting on essentially the same slides.
    if a.dimension == b.dimension:
        left, right = set(a.supporting_slides), set(b.supporting_slides)
        if left and right and _jaccard(left, right) >= _SLIDE_OVERLAP:
            return True
    return False


def normalise(candidates: Sequence[ArchetypeCandidate]) -> List[ArchetypeCandidate]:
    """Clamp scores to their weights and resolve every dimension tag."""
    from app.output.document_structure import SCORING

    weights = {name: weight for name, weight, _ in SCORING}
    cleaned: List[ArchetypeCandidate] = []

    for candidate in candidates:
        if not (candidate.archetype or "").strip():
            continue
        for name, weight in weights.items():
            value = float(getattr(candidate, name, 0.0) or 0.0)
            setattr(candidate, name, max(0.0, min(float(weight), value)))
        candidate.dimension = dimension_for(candidate.archetype, candidate.dimension)
        candidate.supporting_slides = sorted({int(s) for s in candidate.supporting_slides})
        cleaned.append(candidate)
    return cleaned


def select(
    candidates: Sequence[ArchetypeCandidate], count: int = VIGNETTE_COUNT
) -> Tuple[List[ArchetypeCandidate], List[str]]:
    """Return ``count`` distinct candidates, plus notes on what selection did."""
    notes: List[str] = []
    pool = sorted(normalise(candidates), key=lambda c: c.total, reverse=True)

    if not pool:
        return [], ["No candidate archetypes were returned."]

    # 1. Drop near-duplicates, keeping the higher score.
    unique: List[ArchetypeCandidate] = []
    for candidate in pool:
        clash = next((u for u in unique if _duplicates(u, candidate)), None)
        if clash is not None:
            notes.append(
                f"Dropped '{candidate.archetype}' ({candidate.total:.0f}) as a duplicate "
                f"of '{clash.archetype}' ({clash.total:.0f})."
            )
            continue
        unique.append(candidate)

    # 2. Best candidate in each dimension first - this is what buys coverage.
    chosen: List[ArchetypeCandidate] = []
    by_dimension: Dict[str, List[ArchetypeCandidate]] = {}
    for candidate in unique:
        by_dimension.setdefault(candidate.dimension, []).append(candidate)

    for dimension in DIMENSIONS:
        if len(chosen) >= count:
            break
        best = next(iter(by_dimension.get(dimension, [])), None)
        if best is not None:
            chosen.append(best)

    # 3. Fill any remaining slots by score.
    if len(chosen) < count:
        for candidate in unique:
            if len(chosen) >= count:
                break
            if candidate not in chosen:
                chosen.append(candidate)

    if len(chosen) < count:
        notes.append(
            f"Only {len(chosen)} distinct archetypes were supportable from this deck; "
            f"{count} were requested."
        )

    # Present in descending strength, so the strongest frame is read first.
    chosen.sort(key=lambda c: c.total, reverse=True)
    for candidate in chosen:
        candidate.selected = True

    covered = sorted({c.dimension for c in chosen})
    notes.append(
        f"Selected {len(chosen)} archetypes covering {len(covered)} dimension(s): "
        + ", ".join(covered)
        + "."
    )
    log.info("selected: %s", ", ".join(f"{c.archetype} ({c.total:.0f})" for c in chosen))
    return chosen[:count], notes
