"""Narrative generation: single source of truth for story wording and odds ladder."""

from __future__ import annotations

_ORDINAL_SUFFIX = {1: "st", 2: "nd", 3: "rd"}

ODDS_LADDER: list[tuple[float, str]] = [
    (1.50, "rarer than getting dealt a royal flush in poker"),
    (1.00, "rarer than a hole-in-one in golf"),
    (0.70, "rarer than identical twins being born"),
    (0.50, "about as rare as finding a four-leaf clover"),
    (0.35, "rarer than being dealt a perfect bridge hand"),
    (0.25, "about as rare as a meteor strike making news headlines that year"),
    (0.15, "rarer than winning a coin flip ten times straight"),
    (0.08, "about as rare as being struck by lightning in your lifetime"),
    (0.04, "rarer than randomly picking a winning lottery scratch ticket"),
    (0.00, "rarer than almost anything else that could happen to you"),
]


def ordinal(n: int) -> str:
    """Format an integer as an English ordinal (e.g. 1 -> '1st', 12 -> '12th')."""
    value = int(n)
    if 11 <= (value % 100) <= 13:
        return f"{value}th"
    suffix = _ORDINAL_SUFFIX.get(value % 10, "th")
    return f"{value}{suffix}"


def probability_to_analogy(probability_percent: float) -> str:
    """Map a percentage birth share to a human-scale analogy."""
    for threshold, phrase in ODDS_LADDER:
        if probability_percent >= threshold:
            return phrase
    return ODDS_LADDER[-1][1]


def _beat_headline(summary: dict) -> str:
    phrase = probability_to_analogy(summary["BirthProbability"])
    return phrase[0].upper() + phrase[1:] + "."


def _beat_probability(summary: dict) -> str:
    pct = summary["BirthProbability"]
    births = summary.get("EstimatedBirths", 0)
    is_tiny = (pct == 0 and births > 0) or (0 < pct < 0.001)
    share_label = summary.get("BirthShareLabel") or ("< 0.001%" if is_tiny else f"{pct}%")
    rank_label = ordinal(summary["BirthRank"])
    total = summary["TotalCountriesThisYear"]
    rel = summary.get("RelativeToGlobalAverage")

    if rel is None:
        rel_phrase = "compared with observed countries that year"
    elif is_tiny or rel < 0.01:
        rel_phrase = "well below 0.01x the average country share for that year"
    elif rel >= 1:
        rel_phrase = f"about {rel}x the average country share for that year"
    else:
        rel_phrase = f"only {rel}x the average country share for that year"

    return (
        f"Out of estimated global births in {summary['Year']}, {share_label} occurred "
        f"in {summary['CountryName']}. That places {summary['CountryName']} {rank_label} "
        f"out of {total} observed countries by birth count ({rel_phrase})."
    )


def _beat_hdi(summary: dict) -> str | None:
    if summary.get("HDI") is None or summary.get("HDI_Rank") is None:
        return None
    hdi_total = summary.get("TotalHDICountries") or summary["TotalCountriesThisYear"]
    return (
        f"That same year, {summary['CountryName']} had a Human Development Index "
        f"of {summary['HDI']:.3f}, ranking {ordinal(summary['HDI_Rank'])} out of "
        f"{hdi_total} countries with HDI data."
    )


def _beat_hdi_fallback(summary: dict) -> str:
    return (
        f"Human Development Index data for {summary['CountryName']} is unavailable for "
        f"{summary['Year']}, so only birth-share metrics are shown."
    )


def generate_birth_story(summary: dict) -> dict:
    """Build ordered story beats and a combined paragraph from a country summary."""
    beats = [
        _beat_headline(summary),
        _beat_probability(summary),
        _beat_hdi(summary) or _beat_hdi_fallback(summary),
        "Run it again to see how different your story could have been.",
    ]
    return {"beats": beats, "paragraph": " ".join(beats)}