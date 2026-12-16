"""The as-at harness must pass as-at variables and catch leaky ones (day rule + decision-point market rule)."""
import duckdb
import pytest

from conftest import build_gbgb

from varlab import asat, config


def _ids(race_ids):
    return ",".join(str(int(r)) for r in race_ids)


# ---- result history: past days only ----

def prior_runs(con, inp, race_ids):
    """As-at: number of runs (and wins) on earlier days for each runner of the target races."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id), count(h.race_id) FILTER (WHERE h.finish_pos = 1)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id AND h.race_date < t.race_date
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_same_day(con, inp, race_ids):
    """Leaky: counts earlier runs the same day (the old 'went off before' rule)."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id AND h.event_seq < t.event_seq
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_trainer_same_day(con, inp, race_ids):
    """Leaky: the trainer's earlier runners, the same day included. Dogs rarely run twice a day; trainers do."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.trainer_id = t.trainer_id AND h.event_seq < t.event_seq
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_all_runs(con, inp, race_ids):
    """Leaky: counts every run of the dog, including the target race and later races."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_own_result(con, inp, race_ids):
    """Leaky: uses the target race's own finishing position."""
    return con.execute(f"SELECT race_id, runner_id, finish_pos FROM {inp.events} "
                       f"WHERE race_id IN ({_ids(race_ids)})").fetchall()


# ---- market: past days + the current race up to the decision point ----

def _current_price(point):
    def fn(con, inp, race_ids):
        return con.execute(f"""
            SELECT t.race_id, t.runner_id, p.back0
            FROM {inp.events} t LEFT JOIN {inp.price} p ON p.race_id = t.race_id AND p.dog_id = t.runner_id
                 AND p.exchange = 'BF' AND p.market = 'WIN' AND p.point = '{point}'
            WHERE t.race_id IN ({_ids(race_ids)})""").fetchall()
    return fn


market_m060 = _current_price("m060")    # as-at at lead 60 (and any lead <= 60)
leaky_m015 = _current_price("m015")     # too late for lead 60
leaky_off = _current_price("off")       # never allowed for the current race


def market_asat(con, inp, race_ids):
    """As-at at lead 60: the current race's m060 price and matched total, plus the dog's last SP-time ('off')
    exchange price on an earlier day."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, p.back0, m.matched,
               (SELECT max(q.back0) FROM {inp.price} q WHERE q.dog_id = t.runner_id AND q.point = 'off'
                    AND q.exchange = 'BF' AND q.market = 'WIN' AND q.race_date < t.race_date) AS last_off_price
        FROM {inp.events} t
        LEFT JOIN {inp.price} p ON p.race_id = t.race_id AND p.dog_id = t.runner_id
             AND p.exchange = 'BF' AND p.market = 'WIN' AND p.point = 'm060'
        LEFT JOIN {inp.market} m ON m.race_id = t.race_id AND m.exchange = 'BF' AND m.market = 'WIN'
             AND m.point = 'm060'
        WHERE t.race_id IN ({_ids(race_ids)})""").fetchall()


def leaky_latest_price(con, inp, race_ids):
    """Leaky: the current race's latest snapshot of any kind ('the price just before the off')."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, arg_max(p.back0, coalesce(p.offset_s, 1))
        FROM {inp.events} t LEFT JOIN {inp.price} p ON p.race_id = t.race_id AND p.dog_id = t.runner_id
             AND p.exchange = 'BF' AND p.market = 'WIN'
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_same_day_price(con, inp, race_ids):
    """Leaky: the dog's exchange price in an earlier race the same day."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id,
               (SELECT max(q.back0) FROM {inp.price} q WHERE q.dog_id = t.runner_id AND q.race_id <> t.race_id
                    AND q.race_date <= t.race_date) AS p
        FROM {inp.events} t WHERE t.race_id IN ({_ids(race_ids)})""").fetchall()


def leaky_matched_m015(con, inp, race_ids):
    """Leaky at lead 60: the current race's matched total at m015."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, m.matched FROM {inp.events} t
        LEFT JOIN {inp.market} m ON m.race_id = t.race_id AND m.point = 'm015'
        WHERE t.race_id IN ({_ids(race_ids)})""").fetchall()


TARGETS = [2, 3, 4, 5]


def test_harness_on_synthetic(synthetic):
    build_gbgb(synthetic)
    assert asat.check(synthetic, prior_runs, "canon.event", TARGETS) == []
    assert asat.check(synthetic, leaky_same_day, "canon.event", TARGETS) != []
    assert asat.check(synthetic, leaky_trainer_same_day, "canon.event", TARGETS) != []
    assert asat.check(synthetic, leaky_all_runs, "canon.event", TARGETS) != []
    assert asat.check(synthetic, leaky_own_result, "canon.event", TARGETS) != []
    # values: dog 1 had 3 runs (trial win, a 2nd, a win) on day D, so 3 prior runs at race 5 and none at race 4
    rows = prior_runs(synthetic, asat.full_inputs(synthetic, "canon.event"), [4, 5])
    assert (5, 1, 3, 2) in rows and (4, 1, 0, 0) in rows


def last_weight(con, inp, race_ids):
    """As-at: the weight at the dog's last run on an earlier day."""
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, arg_max(h.weight_kg, h.event_seq)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id AND h.race_date < t.race_date
        WHERE t.race_id IN ({_ids(race_ids)}) GROUP BY ALL""").fetchall()


def leaky_today_weight(con, inp, race_ids):
    """Leaky: today's weight is a result (weighed on the day, known to us only after the race)."""
    return con.execute(f"SELECT race_id, runner_id, weight_kg FROM {inp.events} "
                       f"WHERE race_id IN ({_ids(race_ids)})").fetchall()


def test_today_weight_is_a_result(synthetic):
    build_gbgb(synthetic)
    synthetic.execute("UPDATE canon.event SET weight_kg = 30 + runner_id + race_id / 10")
    assert asat.check(synthetic, last_weight, "canon.event", TARGETS) == []
    assert asat.check(synthetic, leaky_today_weight, "canon.event", TARGETS) != []


def test_market_harness_on_synthetic(synthetic):
    build_gbgb(synthetic)
    assert asat.check(synthetic, market_asat, "canon.event", TARGETS, lead_s=60) == []
    assert asat.check(synthetic, market_m060, "canon.event", TARGETS, lead_s=120) != []   # m060 is after lead 120
    assert asat.check(synthetic, market_m060, "canon.event", TARGETS) != []               # no lead: no current market
    for leaky in (leaky_m015, leaky_off, leaky_latest_price, leaky_same_day_price, leaky_matched_m015):
        assert asat.check(synthetic, leaky, "canon.event", TARGETS, lead_s=60) != [], leaky.__name__
    assert asat.check(synthetic, leaky_m015, "canon.event", TARGETS, lead_s=15) == []      # m015 is fine at lead 15
    assert asat.check(synthetic, leaky_off, "canon.event", TARGETS, lead_s=0) != []        # 'off' never
    # values: dog 1 at race 5 sees 4.0 at m060, matched 100, and its day-D off price 2.5 (not the 99.0 sentinel)
    full = asat.full_inputs(synthetic, "canon.event")
    assert (5, 1, 4.0, 100.0, 2.5) in market_asat(synthetic, full, [5])


def test_lead_must_be_a_snapshot_point(synthetic):
    build_gbgb(synthetic)
    with pytest.raises(ValueError, match="not a snapshot point"):
        asat.check(synthetic, market_m060, "canon.event", [5], lead_s=61)


def test_truncated_history_is_earlier_days_plus_blanked_target(synthetic):
    build_gbgb(synthetic)
    h, _ = asat.truncated_history(synthetic, "canon.event", 5)
    rows = synthetic.execute(f"SELECT race_id, finish_pos, sp_decimal, finish_time_s FROM {h} ORDER BY event_seq").fetchall()
    assert {r[0] for r in rows} == {1, 2, 3, 4, 5}
    assert {r[1:] for r in rows if r[0] == 5} == {(None, None, None)}
    h, _ = asat.truncated_history(synthetic, "canon.event", 3)  # day D: nothing earlier, not even the trial
    assert {r[0] for r in synthetic.execute(f"SELECT race_id FROM {h}").fetchall()} == {3}


def _live(day):
    """Read-only VarLab DB with DBLab attached, or skip."""
    if not (config.VARLAB_DB.exists() and config.SRC_DB.exists()):
        pytest.skip("build-canon not run yet")
    try:
        con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    except duckdb.Error as e:
        pytest.skip(str(e))
    try:
        con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    except duckdb.Error as e:
        con.close()  # a leaked read-only handle makes later read-write connects in this process fail
        pytest.skip(str(e))
    if not con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'canon' AND table_name = 'event'"
                       ).fetchone()[0]:
        con.close()
        pytest.skip("canon.event not built yet (build-canon)")
    return con


@pytest.mark.parametrize("day", ["2016-03-12", "2025-06-14"])
def test_harness_on_live_base(day):
    """Integration: two real days (one race each) from outputs/varlab.duckdb (run build-canon first)."""
    con = _live(day)
    try:
        rid = con.execute(f"""SELECT race_id FROM canon.event WHERE race_date = DATE '{day}' AND race_kind = 'race'
                              AND race_status = 'resulted' AND finish_pos IS NOT NULL
                              ORDER BY event_seq DESC, race_id LIMIT 1""").fetchone()[0]
        assert asat.check(con, prior_runs, "canon.event", [rid]) == []
        assert asat.check(con, leaky_trainer_same_day, "canon.event", [rid]) != []  # last race of the day
        assert asat.check(con, leaky_own_result, "canon.event", [rid]) != []
    finally:
        con.close()


def test_market_harness_on_live_base():
    """Integration: a real priced race (win prices at m060 and m015): as-at at lead 60 passes, m015 is caught."""
    con = _live("2025-06-14")
    try:
        rid = con.execute("""SELECT e.race_id FROM canon.event e JOIN src.model.race_bf b USING (race_id)
                             WHERE e.race_date = DATE '2025-06-14' AND b.bf_win_m060 AND b.bf_win_m015
                             ORDER BY e.race_id LIMIT 1""").fetchone()[0]
        assert asat.check(con, market_m060, "canon.event", [rid], lead_s=60) == []
        assert asat.check(con, leaky_m015, "canon.event", [rid], lead_s=60) != []
    finally:
        con.close()
