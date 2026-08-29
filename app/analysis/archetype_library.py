"""The catalogue of investor mental models, tagged by the dimension each lights up.

Two jobs. It primes candidate generation with labels an experienced investor
already recognises, and it supplies the *dimension* tag the selector uses to
stop five near-identical frames being chosen. The library is a starting
vocabulary, not a closed set - the model may coin a label, and
:func:`dimension_for` classifies an unknown one by keyword.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

# The five dimensions a good vignette set should collectively cover.
DIMENSIONS: Tuple[str, ...] = (
    "market",  # market or category dynamic
    "business_model",  # how the company makes money
    "defensibility",  # moat: IP, regulation, data, switching costs
    "growth",  # distribution, expansion, go-to-market
    "strategic",  # exit path, inflection point, strategic value
)

DIMENSION_LABELS: Dict[str, str] = {
    "market": "Market & category",
    "business_model": "Business model",
    "defensibility": "Defensibility",
    "growth": "Growth & distribution",
    "strategic": "Strategic & inflection",
    "other": "Other",
}


@dataclass(frozen=True)
class Archetype:
    name: str
    dimension: str
    definition: str


LIBRARY: Tuple[Archetype, ...] = (
    # -- market / category ------------------------------------------------
    Archetype("Category Creator", "market",
              "Defines a new product category rather than competing inside an existing one."),
    Archetype("Better Mousetrap", "market",
              "A materially better version of a product buyers already purchase."),
    Archetype("Replacement Technology", "market",
              "Displaces an incumbent technology in an established workflow."),
    Archetype("Legacy Industry Digitization", "market",
              "Brings software to an industry still running on manual or paper process."),
    Archetype("Fragmented-Market Consolidator", "market",
              "Aggregates a market of many small, undifferentiated providers."),
    Archetype("Disruptive Cost-Reduction Play", "market",
              "Wins on a step-change in delivered cost rather than on features."),
    Archetype("Beachhead-to-Large-Market Expansion", "market",
              "Starts in a narrow, winnable segment adjacent to a much larger market."),
    # -- business model ---------------------------------------------------
    Archetype("Razor-and-Blade Model", "business_model",
              "An installed base pulls recurring, higher-margin consumable revenue."),
    Archetype("Consumables Revenue Model", "business_model",
              "Revenue accrues per use rather than per unit sold."),
    Archetype("Hardware + Recurring Revenue", "business_model",
              "Hardware wins the account; software or service subscription retains it."),
    Archetype("Land-and-Expand SaaS", "business_model",
              "Small initial deployments grow into enterprise-wide contracts."),
    Archetype("Capital-Efficient SaaS", "business_model",
              "Reaches commercial milestones on modest capital."),
    Archetype("Recurring Revenue Compounder", "business_model",
              "Contracted revenue that renews and compounds with low churn."),
    Archetype("Technology Licensing Model", "business_model",
              "Monetises the technology through licences and royalties, not direct sales."),
    Archetype("Outcome-Based Healthcare Play", "business_model",
              "Paid on the clinical or economic outcome delivered, not units shipped."),
    Archetype("Marketplace Flywheel", "business_model",
              "Two-sided liquidity: each side's growth makes the other more valuable."),
    # -- defensibility -----------------------------------------------------
    Archetype("IP-Moat Opportunity", "defensibility",
              "Granted or filed patents protect the core mechanism."),
    Archetype("Regulatory-Moat Opportunity", "defensibility",
              "Approval, clearance or exclusivity is itself the barrier to entry."),
    Archetype("Data-Moat Business", "defensibility",
              "A proprietary dataset compounds and is hard for a competitor to assemble."),
    Archetype("Proprietary Data + AI", "defensibility",
              "Models trained on data a competitor cannot obtain."),
    Archetype("Deep-Tech Breakthrough", "defensibility",
              "A hard technical result others have not achieved."),
    Archetype("Network-Effects Business", "defensibility",
              "Each new participant makes the product more valuable to the rest."),
    Archetype("Mission-Critical Workflow", "defensibility",
              "Embedded where failure is unacceptable, so switching is rare."),
    # -- growth / distribution ---------------------------------------------
    Archetype("Wedge-to-Platform", "growth",
              "A narrow first product opens a broader platform over time."),
    Archetype("Platform Expansion Play", "growth",
              "One validated core extends across several applications or markets."),
    Archetype("Picks-and-Shovels Infrastructure Play", "growth",
              "Sells the enabling layer to everyone competing in a growing market."),
    Archetype("Distribution Advantage", "growth",
              "A partner or channel supplies reach the company could not build alone."),
    Archetype("Vertical SaaS Consolidation", "growth",
              "Owns an entire vertical's software stack rather than one function."),
    Archetype("High-Growth Enterprise Software", "growth",
              "Enterprise contracts scaling quickly from a small base."),
    Archetype("Productivity Multiplier", "growth",
              "Sells measurable labour or throughput savings to the buyer."),
    Archetype("AI Application Layer", "growth",
              "Applies models to a specific workflow rather than building infrastructure."),
    Archetype("AI Infrastructure Play", "growth",
              "Supplies the tooling other AI builders depend on."),
    Archetype("Industrial Automation Play", "growth",
              "Replaces manual industrial labour with instrumented systems."),
    Archetype("Climate Infrastructure Play", "growth",
              "Builds physical assets that decarbonise an existing system."),
    # -- strategic / inflection --------------------------------------------
    Archetype("Strategic Acquisition Candidate", "strategic",
              "Worth more inside an incumbent's portfolio than standalone."),
    Archetype("Clinical Inflection-Point Opportunity", "strategic",
              "A near-term clinical readout should re-rate the asset."),
    Archetype("Regulatory Catalyst Opportunity", "strategic",
              "A pending decision or designation is the value-creating event."),
    Archetype("Biotech Platform Play", "strategic",
              "One technology generating a pipeline of assets or partnerships."),
    Archetype("Medical Device Procedure Expansion", "strategic",
              "Growth comes from expanding the addressable procedure population."),
)

BY_NAME: Dict[str, Archetype] = {a.name.lower(): a for a in LIBRARY}

# Keyword -> dimension, for labels the model coins itself.
_KEYWORD_DIMENSION: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("moat", "patent", "ip ", "proprietary", "defensib", "exclusiv", "lock-in",
      "switching", "regulatory", "fda", "ce mark", "clearance", "approval"), "defensibility"),
    (("razor", "blade", "consumable", "subscription", "recurring", "saas", "licens",
      "royalty", "marketplace", "take rate", "unit economics", "margin",
      "revenue model", "outcome-based"), "business_model"),
    (("expansion", "land-and-expand", "distribution", "channel", "platform", "wedge",
      "go-to-market", "scal", "growth", "adoption", "picks", "automation"), "growth"),
    (("acquisition", "acquirer", "exit", "catalyst", "inflection", "readout",
      "milestone", "strategic", "partnership", "pipeline"), "strategic"),
    (("category", "market", "incumbent", "replacement", "displac", "fragmented",
      "digitiz", "cost", "beachhead", "tam", "mousetrap"), "market"),
)


def lookup(name: str) -> Optional[Archetype]:
    return BY_NAME.get((name or "").strip().lower())


def dimension_for(name: str, declared: str = "") -> str:
    """Resolve an archetype label to one of :data:`DIMENSIONS`.

    A library hit wins; then the model's own declared dimension if it is valid;
    then keyword classification; then ``"other"``.
    """
    known = lookup(name)
    if known:
        return known.dimension
    declared = (declared or "").strip().lower()
    if declared in DIMENSIONS:
        return declared
    low = (name or "").lower()
    for keywords, dimension in _KEYWORD_DIMENSION:
        if any(k in low for k in keywords):
            return dimension
    return "other"


def catalogue_for_prompt() -> str:
    """The library rendered for the archetype-analysis prompt."""
    lines: List[str] = []
    for dimension in DIMENSIONS:
        lines.append(f"\n{DIMENSION_LABELS[dimension].upper()} ({dimension})")
        for archetype in LIBRARY:
            if archetype.dimension == dimension:
                lines.append(f"  - {archetype.name}: {archetype.definition}")
    return "\n".join(lines).strip()


def names() -> List[str]:
    return [a.name for a in LIBRARY]
