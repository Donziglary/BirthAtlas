"""Country comparison engine: per-country and per-year statistics."""

from __future__ import annotations

import pandas as pd


def format_birth_share_label(births: float, pct: float) -> str:
    """Format birth share without displaying tiny positive values as 0.000%."""
    if pd.isna(pct):
        return "N/A"
    pct_val = float(pct)
    births_val = float(births) if pd.notna(births) else 0.0
    if (pct_val == 0.0 and births_val > 0.0) or (0.0 < pct_val < 0.001):
        return "< 0.001%"
    return f"{pct_val:.3f}%"


def build_yearly_stats(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add within-year birth and HDI ranks and return per-year aggregates."""
    out = df.copy()
    out["BirthRank"] = (
        out.groupby("Year")["Births"]
        .rank(ascending=False, method="min")
        .astype(int)
    )
    out["Rank"] = out["BirthRank"]
    out["HDI_Rank"] = out.groupby("Year")["HDI"].rank(ascending=False, method="min")

    yearly_stats = (
        out.groupby("Year", as_index=False)
        .agg(
            AvgBirthProbability=("BirthProbability", "mean"),
            AvgHDI=("HDI", "mean"),
            CountriesWithHDI=("HDI", lambda s: int(s.notna().sum())),
            TotalCountries=("Country Code", "nunique"),
            TotalBirths=("Births", "sum"),
        )
        .sort_values("Year")
        .reset_index(drop=True)
    )
    return out, yearly_stats


def get_country_summary(
    df: pd.DataFrame,
    yearly_stats: pd.DataFrame,
    country_code: str,
    year: int,
) -> dict:
    """Return comparison metrics for a single country and year.

    Raises ValueError if the (country_code, year) pair is absent.
    """
    code = str(country_code).strip().upper()
    matches = df[(df["Country Code"] == code) & (df["Year"] == year)]
    if matches.empty:
        raise ValueError(
            f"No data found for country_code='{code}', year={year}. "
            "Verify the ISO-3 code and ensure the year exists in the dataset."
        )

    row = matches.iloc[0]
    avg_row = yearly_stats[yearly_stats["Year"] == year].iloc[0]

    raw_pct = float(row["BirthProbability"])
    births = float(row["Births"])
    avg_pct = float(avg_row["AvgBirthProbability"])
    has_hdi = pd.notna(row["HDI"])
    birth_rank = int(row["BirthRank"]) if "BirthRank" in row.index else int(row["Rank"])

    summary = {
        "CountryName": str(row["Country Name"]),
        "CountryCode": code,
        "Year": int(year),
        "BirthProbability": round(raw_pct, 3) if raw_pct >= 0.001 else round(raw_pct, 6),
        "BirthShareLabel": format_birth_share_label(births, raw_pct),
        "BirthRank": birth_rank,
        "EstimatedBirths": round(births),
        "RelativeToGlobalAverage": round(raw_pct / avg_pct, 2) if avg_pct > 0 else None,
        "HDI": round(float(row["HDI"]), 3) if has_hdi else None,
        "HDI_Rank": int(row["HDI_Rank"]) if has_hdi else None,
        "CountriesWithHigherHDI": None,
        "CountriesWithLowerHDI": None,
        "TotalCountriesThisYear": int(avg_row["TotalCountries"]),
        "TotalHDICountries": int(avg_row["CountriesWithHDI"]),
    }

    if has_hdi:
        year_hdi = df.loc[(df["Year"] == year) & df["HDI"].notna(), "HDI"]
        country_hdi = float(row["HDI"])
        summary["CountriesWithHigherHDI"] = int((year_hdi > country_hdi).sum())
        summary["CountriesWithLowerHDI"] = int((year_hdi < country_hdi).sum())

    return summary