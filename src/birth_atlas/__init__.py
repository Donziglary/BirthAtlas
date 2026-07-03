"""birth_atlas — shared analysis and narrative logic for the BirthAtlas project.

This package centralizes the statistical and text-generation logic that is
reused across multiple notebooks (country comparison, birth story generation,
and the random birth simulator), so it is defined once instead of being
copy-pasted into every notebook that needs it.

Example
-------
>>> import pandas as pd
>>> from birth_atlas.comparison import build_yearly_stats, get_country_summary
>>> from birth_atlas.narrative import generate_birth_story
>>>
>>> df = pd.read_csv("data/processed/birth_probability_hdi.csv")
>>> df, yearly = build_yearly_stats(df)
>>> summary = get_country_summary(df, yearly, country_code="IRN", year=2007)
>>> story = generate_birth_story(summary)
>>> print(story["paragraph"])
"""

from birth_atlas.comparison import build_yearly_stats, get_country_summary
from birth_atlas.narrative import generate_birth_story, probability_to_analogy
from birth_atlas.simulator import simulate_random_birth

__all__ = [
    "build_yearly_stats",
    "get_country_summary",
    "generate_birth_story",
    "probability_to_analogy",
    "simulate_random_birth",
]
