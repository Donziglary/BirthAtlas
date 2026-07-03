"""Birth Lottery simulator: "if you were born completely at random, when and
where would that most likely have been?"

Note on sampling strategy
--------------------------
This module uses **weighted** random sampling — a year is picked weighted by
that year's total global births, then a country is picked within that year
weighted by its BirthProbability share. This is the statistically accurate
way to simulate a uniformly random birth across all humans ever born in the
dataset's time range: a real random birth is more likely to land in a
high-population country and in a high-birth-count year, not equally likely
across every country regardless of size.

The live web page (index.html) intentionally uses **uniform** sampling
instead — every country has an equal chance of being picked, regardless of
population. That is a deliberate product/UX decision (weighted sampling kept
surfacing the same handful of high-population countries on repeated plays,
which felt repetitive for a shareable web experience), not a statistical
correction — this module remains the analytically rigorous version.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from birth_atlas.comparison import get_country_summary
from birth_atlas.narrative import generate_birth_story


def pick_random_year(yearly_stats: pd.DataFrame, random_state: int | None = None) -> int:
    """Pick one year, with probability proportional to that year's total global births."""
    rng = np.random.default_rng(random_state)
    weights = yearly_stats["TotalBirths"] / yearly_stats["TotalBirths"].sum()
    return int(rng.choice(yearly_stats["Year"], p=weights))


def pick_random_country(df: pd.DataFrame, year: int, random_state: int | None = None) -> str:
    """Pick one country code within a given year, weighted by BirthProbability."""
    rng = np.random.default_rng(random_state)
    year_df = df[df["Year"] == year]
    weights = year_df["BirthProbability"] / year_df["BirthProbability"].sum()
    return str(rng.choice(year_df["Country Code"], p=weights))


def simulate_random_birth(
    df: pd.DataFrame,
    yearly_stats: pd.DataFrame,
    year: int | None = None,
    random_state: int | None = None,
) -> dict:
    """Simulate a random birth and return its full summary + narrative story.

    Parameters
    ----------
    df : dataframe returned by comparison.build_yearly_stats
    yearly_stats : the per-year summary dataframe from build_yearly_stats
    year : if None, the year itself is also randomized (weighted by global
        births that year). If given, only the country is randomized within
        that fixed year.
    random_state : optional seed for reproducible simulations. Year and
        country draws use different derived seeds so they are not correlated.

    Returns
    -------
    A dict with keys "summary" (from get_country_summary) and "story" (from
    generate_birth_story).
    """
    year_seed = random_state
    country_seed = None if random_state is None else random_state + 1

    chosen_year = year if year is not None else pick_random_year(yearly_stats, random_state=year_seed)
    chosen_country = pick_random_country(df, chosen_year, random_state=country_seed)

    summary = get_country_summary(df, yearly_stats, country_code=chosen_country, year=chosen_year)
    story = generate_birth_story(summary)

    return {"summary": summary, "story": story}
