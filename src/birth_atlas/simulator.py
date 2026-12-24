"""Weighted random birth simulator using SeedSequence for independent streams."""

from __future__ import annotations

import numpy as np
import pandas as pd

from birth_atlas.comparison import get_country_summary
from birth_atlas.narrative import generate_birth_story


def _normalize_weights(series: pd.Series, label: str) -> np.ndarray:
    values = pd.to_numeric(series, errors="coerce").to_numpy(dtype=float)
    if len(values) == 0 or not np.all(np.isfinite(values)) or np.any(values < 0):
        raise ValueError(f"Invalid weights in {label}: expected finite non-negative values.")
    total = float(values.sum())
    if total <= 0.0:
        raise ValueError(f"Invalid weights in {label}: sum must be strictly positive.")
    return values / total


def _make_rngs(random_state: int | None) -> tuple[np.random.Generator, np.random.Generator]:
    if random_state is None:
        return np.random.default_rng(), np.random.default_rng()
    s_year, s_country = np.random.SeedSequence(random_state).spawn(2)
    return np.random.default_rng(s_year), np.random.default_rng(s_country)


def pick_random_year(
    yearly_stats: pd.DataFrame,
    random_state: int | np.random.Generator | None = None,
) -> int:
    """Sample a year with probability proportional to annual total births."""
    rng = (
        random_state
        if isinstance(random_state, np.random.Generator)
        else np.random.default_rng(random_state)
    )
    weights = _normalize_weights(yearly_stats["TotalBirths"], "yearly_stats['TotalBirths']")
    return int(rng.choice(yearly_stats["Year"].to_numpy(), p=weights))


def pick_random_country(
    df: pd.DataFrame,
    year: int,
    random_state: int | np.random.Generator | None = None,
) -> str:
    """Sample a country code within a year weighted by Births or BirthProbability."""
    rng = (
        random_state
        if isinstance(random_state, np.random.Generator)
        else np.random.default_rng(random_state)
    )
    year_df = df[df["Year"] == year]
    if year_df.empty:
        raise ValueError(f"No country rows available for year={year}.")
    weight_col = "Births" if "Births" in year_df.columns else "BirthProbability"
    weights = _normalize_weights(year_df[weight_col], f"{weight_col} (year={year})")
    return str(rng.choice(year_df["Country Code"].to_numpy(), p=weights))


def simulate_random_birth(
    df: pd.DataFrame,
    yearly_stats: pd.DataFrame,
    year: int | None = None,
    random_state: int | None = None,
) -> dict:
    """Simulate a weighted random birth and return its summary and narrative story."""
    year_rng, country_rng = _make_rngs(random_state)
    chosen_year = year if year is not None else pick_random_year(yearly_stats, year_rng)
    chosen_country = pick_random_country(df, chosen_year, country_rng)

    summary = get_country_summary(df, yearly_stats, chosen_country, chosen_year)
    story = generate_birth_story(summary)
    return {"summary": summary, "story": story}