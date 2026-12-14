"""Run context: the explicit inputs every run is parameterised by.

Legacy derives its config from ``PyUtils/Utils.py:GetConfigClass(todaysDate, myHostMachine, mySport, myCountry,
isPostRace, ...)``. The new code takes country and sport explicitly and never hard-codes a combination
(CLAUDE.md, *Run context variables*). Per-country / per-sport config branches are added here as the variables that
need them are ported.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import Enum

from varlablegacy.legacy import constants as k


class Country(Enum):
    """Legacy ``PyUtils/Enums.py:Country``. ``.name`` is used in binary file names, ``.value`` in DB names."""

    US = "us"
    OZ = "oz"
    UK = "uk"


class Sport(Enum):
    """Legacy ``PyUtils/Enums.py:Sport``. ``.name`` is used in binary file names, ``.value`` in DB names."""

    GreyhoundRacing = "gh"
    HarnessRacing = "tr"
    HorseRacing = "hr"


class RunMode(Enum):
    """Legacy entry points in ``PyRacingModel/PyRacingModel/wcfInterface.py``."""

    STATIC = "static"  # performStaticUpdate
    LIVE = "live"  # performLiveUpdate


def sport_folder(sport: Sport) -> str:
    """Model-files folder for a sport (CLAUDE.md, *Run context variables*: harness has its own folder)."""
    return "Harness Model Files" if sport is Sport.HarnessRacing else "Racing Model Files"


@dataclass(frozen=True)
class RunContext:
    """Inputs that select the config branch for a run."""

    country: Country
    sport: Sport
    mode: RunMode
    run_date: date
    is_post_race: bool = False

    @property
    def combo(self) -> str:
        """``{COUNTRY}.{SPORT}`` label, as used for golden fixture folders."""
        return f"{self.country.name}.{self.sport.name}"


def all_time_metrics(country: Country, sport: Sport) -> tuple[str, ...]:
    """Config ``AllTimeMetrics`` (legacy ``PyUtils/Utils.py:GetConfigClass``, line 848)."""
    by_country = {Country.UK: k.ALL_TIME_METRICS_UK, Country.US: k.ALL_TIME_METRICS_US,
                  Country.OZ: k.ALL_TIME_METRICS_OZ}[country]
    harness = k.ALL_TIME_METRICS_HARNESS if sport is Sport.HarnessRacing else ()
    return k.ALL_TIME_METRICS_COMMON + by_country + harness


def update_cell_column_mapping(country: Country, sport: Sport, is_post_race: bool) -> dict[str, str]:
    """V036 config ``UpdateCellColumnDictionary``: source column -> target column.

    Legacy: ``PyUtils/Utils.py:GetUpdateCellMappingDictionary`` (lines 516-830), set in ``GetConfigClass`` (line 895).
    Common pairs, then the country block, then (OZ only) the greyhound / harness block. ``{phase}`` in a target is
    ``fin`` when ``is_post_race`` else ``liv`` (only US and OZ tote columns depend on it). Same order as legacy; no
    combination has duplicate keys or targets (checked against the legacy dump for all 18 combinations).
    """
    blocks = [k.UPDATE_CELL_MAPPING_COMMON,
              {Country.UK: k.UPDATE_CELL_MAPPING_UK, Country.US: k.UPDATE_CELL_MAPPING_US,
               Country.OZ: k.UPDATE_CELL_MAPPING_OZ}[country]]
    if country is Country.OZ:
        blocks.append({Sport.GreyhoundRacing: k.UPDATE_CELL_MAPPING_OZ_GREYHOUND,
                       Sport.HarnessRacing: k.UPDATE_CELL_MAPPING_OZ_HARNESS,
                       Sport.HorseRacing: ()}[sport])
    phase = k.UPDATE_CELL_PHASE_POST_RACE if is_post_race else k.UPDATE_CELL_PHASE_PRE_RACE
    return {src: dst.format(phase=phase) for block in blocks for src, dst in block}


def all_time_columns(country: Country, sport: Sport) -> tuple[str, ...]:
    """V035 ``allTimeColumnsToUse``: ``GetElementKeys(GetAllElements()) + configClass.AllTimeMetrics``.

    Legacy call sites: ``PyVarCalculatorService.py:227,339``, ``PyVarCalculatorStatic.py:946,1051``,
    ``PyVarCalculatorRatings.py:30``.
    """
    return k.ELEMENT_KEYS + all_time_metrics(country, sport)


def metric_jurisdiction(country: Country, sport: Sport) -> str:
    """C02 (V014) ``MetricList.csv`` jurisdiction code, e.g. ``UKGH``.

    Legacy ``PyVarCalculatorStatic.py:_GetMetricTupleList`` (line 1501):
    ``CountryName.name.upper() + SportName.value.upper()``.
    """
    return country.name.upper() + sport.value.upper()


def starter_column(country: Country) -> str:
    """Config ``StarterColumnToUse`` (legacy ``PyUtils/Utils.py:GetConfigClass``, line 838)."""
    return k.STARTER_COLUMN_UK_US if country in (Country.US, Country.UK) else k.STARTER_COLUMN_OTHER


def places_paid(country: Country) -> tuple[tuple[int, int], ...]:
    """Config ``PlacesPaid`` (``Utils.py:886``): (starter count, places paid) pairs, in legacy order."""
    return k.PLACES_PAID_UK_US if country in (Country.UK, Country.US) else k.PLACES_PAID_OTHER


def batch_row_columns(country: Country) -> tuple[str, str]:
    """Columns the batch-row step (V001, ``CalcBaseVariables``) adds: ``ra_cou_<starter>``, ``ra_numplacespaid``."""
    return (k.V023_STARTER_COUNT_PREFIX + starter_column(country), k.PLACES_PAID_COLUMN)


def distance_groupings(country: Country, sport: Sport) -> tuple[tuple[float, str], ...]:
    """Config ``DistanceGroupingsToUse`` (``Utils.py:854``): harness, else US, else the UK/OZ edges."""
    if sport is Sport.HarnessRacing:
        return k.DISTANCE_GROUPINGS_HARNESS
    return k.DISTANCE_GROUPINGS_US if country is Country.US else k.DISTANCE_GROUPINGS_OTHER


def price_columns(country: Country, sport: Sport, final: bool) -> tuple[str, ...]:
    """C03 ``priceColumnsToUse``: ``Win + Place + Show Price{Final,Live}Columns`` (``Utils.py:840-845``), legacy order.

    Stage 3 uses the final lists (``PyVarCalculatorService.py:194``); stage 11 the live columns not in final (:229); the
    live update the live lists, loop-renamed (:105)."""
    c = country.name
    kind = "FINAL" if final else "LIVE"
    return (price_columns_win(country, sport, final) + getattr(k, f"PRICE_PLA_{kind}_{c}")
            + getattr(k, f"PRICE_SHO_{kind}_{c}"))


def live_minus_final_price_columns(country: Country, sport: Sport) -> tuple[str, ...]:
    """Stage-11 price columns with ``doStatic`` (``PyVarCalculatorService.py:229``): live columns not in final."""
    fin = set(price_columns(country, sport, final=True))
    return tuple(c for c in price_columns(country, sport, final=False) if c not in fin)


def places_paid_from_column(country: Country) -> bool:
    """C03 place/show ``P`` (``PyVarCalculatorPrice.py:110``): ``ra_numplacespaid`` for UK/OZ, else 2 / 3."""
    return country in (Country.OZ, Country.UK)


def info_columns(country: Country, sport: Sport, is_post_race: bool) -> tuple[str, ...]:
    """Config ``InfoColumns`` (``Utils.py:861``), sorted as legacy (``sorted(set(...))``).

    ``ModelService.CalcVariablesStatic`` (``PyModelService.py:137``) adds them to every static's info columns, so they
    are requested and returned. The price-derived names follow the win price lists (``_mid_`` ``prob_norm`` for UK/OZ
    exchange columns, ``_tot_all_`` for OZ, plain ``prob_norm`` for US final)."""
    starter = starter_column(country)
    win_live = price_columns_win(country, sport, final=False)
    win_final = price_columns_win(country, sport, final=True)

    def mid_norm(cols):
        return [x.replace("_bac_", "_mid_").replace("_lay_", "_mid_") + "_prob_norm" for x in cols]

    def all_norm(cols):
        return [x.replace("_tot_one_", "_tot_all_").replace("_tot_two_", "_tot_all_").replace("_tot_thr_", "_tot_all_")
                + "_prob_norm" for x in cols]

    names = list(k.INFO_COLUMNS_BASE) + [starter, k.V023_STARTER_COUNT_PREFIX + starter] + list(win_live)
    names += [] if country in (Country.OZ, Country.US) else mid_norm(win_live)
    names += [] if country in (Country.UK, Country.US) else all_norm(win_live)
    if is_post_race:
        names += list(k.INFO_COLUMNS_POST_RACE) + list(win_final)
        names += [] if country in (Country.OZ, Country.US) else mid_norm(win_final)
        if country is Country.US:
            names += [x + "_prob_norm" for x in win_final]
        elif country is not Country.UK:
            names += all_norm(win_final)
    return tuple(sorted(set(names)))


def price_columns_win(country: Country, sport: Sport, final: bool) -> tuple[str, ...]:
    """``WinPrice{Final,Live}Columns`` (``Utils.py:840-841``)."""
    c = country.name
    if not final:
        return getattr(k, f"PRICE_WIN_LIVE_{c}")
    win = getattr(k, f"PRICE_WIN_FINAL_{c}")
    if country is Country.OZ and sport is not Sport.HarnessRacing:
        win = win + k.PRICE_WIN_FINAL_OZ_NOT_HARNESS
    return win


def gain_loss_ratings(country: Country, sport: Sport) -> tuple[tuple[int, int, float], ...]:
    """Config ``GainLossRatingsToUse`` (``Utils.py:856``): () for harness, the 6-trap table for UK, else 8 traps."""
    if sport is Sport.HarnessRacing:
        return ()
    return k.GAIN_LOSS_RATINGS_UK if country is Country.UK else k.GAIN_LOSS_RATINGS_OTHER


def median_race_speed_bounds(country: Country, sport: Sport) -> tuple[float, float]:
    """Config ``MedianRaceSpeedBoundsToUse`` (``Utils.py:876``)."""
    if sport is Sport.HarnessRacing:
        return k.MEDIAN_RACE_SPEED_BOUNDS_HARNESS
    return k.MEDIAN_RACE_SPEED_BOUNDS_US if country is Country.US else k.MEDIAN_RACE_SPEED_BOUNDS_OTHER


def average_floor_speed(country: Country, sport: Sport) -> float:
    """Config ``AverageFloorSpeedToUse`` (``Utils.py:850``)."""
    if sport is Sport.HarnessRacing:
        return k.AVERAGE_FLOOR_SPEED_HARNESS
    return k.AVERAGE_FLOOR_SPEED_US if country is Country.US else k.AVERAGE_FLOOR_SPEED_OTHER
