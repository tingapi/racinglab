"""V022: normalised in-race position (legacy ``AddNormalisedPosition``).

Spec card: docs/migration/variables/V022.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from varlablegacy.legacy.constants import RACE_ID, V022_CENTRE


def add_normalised_position(df: pd.DataFrame, field_to_normalise: str, field_to_add: str) -> pd.DataFrame:
    """V022: add ``field_to_add`` = centred within-race position of ``field_to_normalise``.

    Legacy: ``legacy/Python Projects/PyVarCalculator/PyVarCalculatorFunctions.py:AddNormalisedPosition`` (lines 15-35).
    Units: dimensionless, in [-0.5, 0.5] (+0.5 = lowest value in the race), float64. DISC ids: none.

    Per race (grouped by ``ra_csr_raceid``, NaN keys dropped as in pandas defaults), with ``a`` the average-method rank,
    ``lo`` the race minimum of the min-method rank and ``hi`` the race maximum of the max-method rank::

        y = 0.5 - ((lo - a) / (lo - hi))

    NaN values stay NaN. A race with one valid value gives 0/0 = NaN (legacy, spec S1). Early exits, as legacy:
    a missing column returns ``df`` itself; an all-null column (including 0 rows) appends an all-NaN column.

    Unlike legacy, the input frame is never mutated (legacy's in-place temporary columns are unobservable; spec card).
    """
    if field_to_normalise not in df.columns:
        return df
    if df[field_to_normalise].isnull().all():
        return df.assign(**{field_to_add: np.nan})

    ranks = df.groupby(RACE_ID)[field_to_normalise]
    rank_min = ranks.rank(ascending=True, method="min")
    rank_avg = ranks.rank(ascending=True, method="average")
    rank_max = ranks.rank(ascending=True, method="max")

    race = df[RACE_ID]
    lo = rank_min.groupby(race).transform("min")
    hi = rank_max.groupby(race).transform("max")

    return df.assign(**{field_to_add: V022_CENTRE - ((lo - rank_avg) / (lo - hi))})
