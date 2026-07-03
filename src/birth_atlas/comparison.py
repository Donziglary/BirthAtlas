"""Country comparison engine: per-country, per-year statistics.

Given the merged birth-probability + HDI dataset, this module computes the
values every downstream feature needs: annual HDI rank, global yearly
averages, and a single-country/year summary combining both.
"""

from __future__ import annotations

import pandas as pd


def build_yearly_stats(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Add an annual HDI rank column and compute per-year global averages.

    HDI rank is computed *within each year* rather than across the full
    dataset, because the number of countries with available HDI data differs
    from year to year — a global rank across all years would be misleading.

    Parameters
    ----------
    df : the merged birth_probability_hdi dataframe (one row per country/year)

    Returns
    -------
    (df, yearly_stats) : the input dataframe with an added "HDI_Rank" column,
        and a separate per-year summary dataframe with columns
        AvgBirthProbability, AvgHDI, CountriesWithHDI, TotalCountries,
        TotalBirths.
    """
    df = df.copy()
    df["HDI_Rank"] = df.groupby("Year")["HDI"].rank(ascending=False, method="min")

    yearly_stats = (
        df.groupby("Year")
        .agg(
            AvgBirthProbability=("BirthProbability", "mean"),
            AvgHDI=("HDI", "mean"),
            CountriesWithHDI=("HDI", lambda s: s.notna().sum()),
            TotalCountries=("Country Code", "nunique"),
            TotalBirths=("Births", "sum"),
        )
        .reset_index()
    )

    return df, yearly_stats


def get_country_summary(
    df: pd.DataFrame,
    yearly_stats: pd.DataFrame,
    country_code: str,
    year: int,
) -> dict:
    """Return every comparison metric for one country in one year.

    Parameters
    ----------
    df : dataframe returned by build_yearly_stats (must already have HDI_Rank)
    yearly_stats : the per-year summary dataframe returned by build_yearly_stats
    country_code : ISO-3 country code, e.g. "IRN"
    year : calendar year, e.g. 2007

    Returns
    -------
    A dictionary with CountryName, CountryCode, Year, BirthProbability,
    BirthRank, EstimatedBirths, RelativeToGlobalAverage, HDI, HDI_Rank,
    CountriesWithHigherHDI, CountriesWithLowerHDI, and TotalCountriesThisYear.
    HDI-related fields are None when HDI data is unavailable for that
    country/year, rather than raising an error — missing HDI data is a real,
    expected case in this dataset and every downstream consumer must handle it.

    Raises
    ------
    ValueError if no row matches the given country_code/year combination.
    """
    row = df[(df["Country Code"] == country_code) & (df["Year"] == year)]

    if row.empty:
        raise ValueError(
            f"No data found for country_code='{country_code}', year={year}. "
            "Check spelling/ISO code and confirm the year exists in the dataset."
        )

    row = row.iloc[0]
    avg_row = yearly_stats[yearly_stats["Year"] == year].iloc[0]
    has_hdi = pd.notna(row["HDI"])

    summary = {
        "CountryName": row["Country Name"],
        "CountryCode": country_code,
        "Year": year,
        "BirthProbability": round(float(row["BirthProbability"]), 3),
        "BirthRank": int(row["Rank"]),
        "EstimatedBirths": round(float(row["Births"])),
        "RelativeToGlobalAverage": round(
            float(row["BirthProbability"]) / avg_row["AvgBirthProbability"], 2
        ),
        "HDI": round(float(row["HDI"]), 3) if has_hdi else None,
        "HDI_Rank": int(row["HDI_Rank"]) if has_hdi else None,
        "CountriesWithHigherHDI": None,
        "CountriesWithLowerHDI": None,
        "TotalCountriesThisYear": int(avg_row["TotalCountries"]),
    }

    if has_hdi:
        year_df = df[df["Year"] == year]
        summary["CountriesWithHigherHDI"] = int((year_df["HDI"] < row["HDI"]).sum())
        summary["CountriesWithLowerHDI"] = int((year_df["HDI"] > row["HDI"]).sum())

    return summary
