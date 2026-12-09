"""As-at (leakage) test harness for variables.

A variable for a run in race R may use only what was known before R went off
(docs/VARIABLE_NOTES.md). The harness checks a variable function by computing it twice
for chosen target races:

  full:      history = the whole event table (including R and everything after it)
  truncated: history = only events before R, plus R's runner rows with every result
             column blanked (the runners are known before the off; the result is not)

Both must give identical values. A difference means the function used information
from R itself or from later races.

A variable function has the signature  fn(con, history_table, target_race_ids) -> rows,
where rows is a list of tuples starting with (race_id, dog_id, ...) for the runners of
the target races.
"""

# Columns only known after the off (blanked for the target race in the truncated history).
# SP is included: it is set at the off, so it must not feed a variable of the same race.
RESULT_COLUMNS = [
    "race_status", "n_ran", "win_margin_lengths",
    "status", "position", "dead_heat", "sp_decimal", "sp_flag", "is_fav", "market_pos", "market_cnt",
    "btn_lengths", "btn_code", "cum_btn_lengths", "run_time", "adj_time", "sectional",
    "comment_raw", "prize_won",
]


def truncated_history(con, events, race_id, out="asat_hist"):
    """Temp table `out`: events before race_id, plus race_id's rows with results blanked."""
    seq = con.execute(f"SELECT min(event_seq) FROM {events} WHERE race_id = ?", [race_id]).fetchone()[0]
    if seq is None:
        raise ValueError(f"race {race_id} not in {events}")
    cols = [r[0] for r in con.execute(f"DESCRIBE {events}").fetchall()]
    blank = ", ".join(f"NULL AS {c}" if c in RESULT_COLUMNS else c for c in cols)
    con.execute(f"""
        CREATE OR REPLACE TEMP TABLE {out} AS
        SELECT * FROM {events} WHERE event_seq < {int(seq)}
        UNION ALL BY NAME
        SELECT {blank} FROM {events} WHERE race_id = {int(race_id)}""")
    return out


def check(con, fn, events, race_ids):
    """Run fn on full and truncated history for each target race. Returns a list of mismatches
    (race_id, full_rows, truncated_rows); empty means the variable is as-at clean."""
    bad = []
    for rid in race_ids:
        full = sorted(fn(con, events, [rid]))
        hist = truncated_history(con, events, rid)
        trunc = sorted(fn(con, hist, [rid]))
        if full != trunc:
            bad.append((rid, full, trunc))
    return bad
