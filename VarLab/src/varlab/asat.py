"""As-at (leakage) test harness for variables (docs/VARIABLE_NOTES.md "As-at rules").

A variable for a run in race R on day D, built for decision lead L seconds before R's advertised off, may use:
  1. past races: everything (results, times, prices ...) of races with race_date < D. Nothing from day D:
     no earlier race at the same meeting, no trial that morning;
  2. R itself: its runners (known before the off, results blanked) and its own exchange market at or before
     the decision point only (varlab.market rule 2). Without a lead, none of R's market.

The harness computes a variable function twice for each target race:
  full:      every event and every market row (including day D, R's results and R's later snapshots)
  truncated: exactly what rules 1 and 2 allow
Both must give identical values. A difference means the function used something it may not see.

A variable function has the signature  fn(con, inputs, target_race_ids) -> rows, where `inputs` is an
Inputs record of table/view names and rows is a list of tuples starting with (race_id, dog_id, ...) for the
runners of the target races. The function must do its own filtering (e.g. h.race_date < t.race_date);
the harness only checks that it did.
"""
from dataclasses import dataclass

from . import market

# Columns only known after the off (blanked for the target race in the truncated history).
# SP is included: it is set at the off, so it must not feed a variable of the same race.
RESULT_COLUMNS = [
    "race_status", "n_ran", "win_margin_lengths",
    "status", "position", "dead_heat", "sp_decimal", "sp_flag", "is_fav", "market_pos", "market_cnt",
    "btn_lengths", "btn_code", "cum_btn_lengths", "run_time", "adj_time", "sectional",
    "comment_raw", "prize_won",
]


@dataclass(frozen=True)
class Inputs:
    """Names of what a variable function may read. events: base.event-like table; price / market / exacta /
    race: exchange views (varlab.market)."""
    events: str
    price: str
    market: str
    exacta: str
    race: str


def full_inputs(con, events):
    """Everything: the 'full' side of the harness (and never what a feature is built from)."""
    return Inputs(events, **market.full(con, prefix="asat_full"))


def truncated_history(con, events, race_id, out="asat_hist"):
    """Temp table `out`: events of earlier days, plus race_id's rows with results blanked."""
    day = con.execute(f"SELECT min(race_date) FROM {events} WHERE race_id = ?", [race_id]).fetchone()[0]
    if day is None:
        raise ValueError(f"race {race_id} not in {events}")
    cols = [r[0] for r in con.execute(f"DESCRIBE {events}").fetchall()]
    blank = ", ".join(f"NULL AS {c}" if c in RESULT_COLUMNS else c for c in cols)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE {out} AS
        SELECT * FROM {events} WHERE race_date < DATE '{day.isoformat()}'
        UNION ALL BY NAME
        SELECT {blank} FROM {events} WHERE race_id = {int(race_id)}""")
    return out, day


def truncated_inputs(con, events, race_id, lead_s=None):
    """What a variable for race_id at decision lead lead_s (None: no current-race market) may see."""
    hist, day = truncated_history(con, events, race_id)
    return Inputs(hist, **market.as_at(con, day, lead_s, [race_id], prefix="asat_trunc"))


def check(con, fn, events, race_ids, lead_s=None):
    """Run fn on full and truncated inputs for each target race. Returns a list of mismatches
    (race_id, full_rows, truncated_rows); empty means the variable is as-at clean at lead lead_s."""
    if lead_s is not None:
        market.allowed_points(lead_s)  # rejects a lead that is not a snapshot point
    full = full_inputs(con, events)
    bad = []
    for rid in race_ids:
        f_rows = sorted(fn(con, full, [rid]), key=repr)
        t_rows = sorted(fn(con, truncated_inputs(con, events, rid, lead_s), [rid]), key=repr)
        if f_rows != t_rows:
            bad.append((rid, f_rows, t_rows))
    return bad
