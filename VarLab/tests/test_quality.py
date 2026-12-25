"""Data-quality screens (varlab.quality, docs/DATA_QUALITY.md): each rule on a hand-made table, the screened values,
the market book check, and the as-at property (flags of earlier days never change when later days are added)."""
import datetime as dt

import duckdb
import pytest

from varlab import quality as Q

COLS = ("race_id BIGINT, runner_id BIGINT, race_date DATE, event_seq BIGINT, race_kind VARCHAR, race_status VARCHAR, "
        "entry_status VARCHAR, finish_pos INTEGER, dead_heat BOOLEAN, finish_time_s DOUBLE, early_time_s DOUBLE, "
        "distance_m DOUBLE, weight_kg DOUBLE, born_month DATE, sex VARCHAR, start_pos INTEGER, going_value DOUBLE, "
        "lengths_behind_winner DOUBLE, venue_id BIGINT")
D0 = dt.date(2018, 6, 1)
BORN = dt.date(2015, 6, 1)


def row(race, dog, day, pos, t, *, kind="race", status="ran", early=5.0, dist=480.0, w=30.0, born=BORN, sex="d",
        trap=None, going=0.0, dh=False, btn=1.0, rstatus="resulted"):
    return (race, dog, D0 + dt.timedelta(days=day), race * 10, kind, rstatus, status, pos, dh, t, early, dist, w,
            born, sex, trap or dog, going, btn, 1)


def table(rows):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE ev ({COLS})")
    con.executemany(f"INSERT INTO ev VALUES ({', '.join('?' * 19)})", rows)
    return con


def good(race, day, n=3, **kw):
    return [row(race, d, day, d, 28.0 + 0.2 * d, **kw) for d in range(1, n + 1)]


def flagged(con, src="ev"):
    Q.flags(con, src, "fl", temp=True)
    return {(r, d, q) for r, d, q in con.execute("SELECT race_id, runner_id, rule FROM fl").fetchall()}


def test_clean_races_raise_nothing():
    assert flagged(table(good(1, 0) + good(2, 7))) == set()


def test_each_rule():
    rows = (good(1, 0)
            + [row(2, 1, 1, 1, 28.0, w=0.0), row(2, 2, 1, 2, 28.2, w=2666.0), row(2, 3, 1, 3, 28.4)]     # Q1 x2
            + [row(3, 1, 2, 1, 28.0, dist=0.0), row(3, 2, 2, 2, 28.2, dist=0.0)]                      # Q2
            + [row(4, 1, 3, 1, 20.0), row(4, 2, 3, 2, 28.2), row(4, 3, 3, 3, 60.0)]                   # Q3, Q3s
            + [row(5, d, 4, d, 1.0 + d) for d in (1, 2, 3)]                                            # Q3b
            + [row(6, 1, 5, 1, 28.0, born=dt.date(2017, 9, 1)), row(6, 2, 5, 2, 28.2)]                # Q5 (9 months)
            + [row(7, 1, 6, 2, 28.0), row(7, 2, 6, 3, 28.2)]                                           # Q6: no winner
            + [row(8, 1, 7, 1, 28.5), row(8, 2, 7, 2, 28.2), row(8, 3, 7, 3, 28.6)]                   # Q7
            + [row(9, 1, 8, 1, 28.0, early=29.0), row(9, 2, 8, 2, 28.2, early=0.0)]                   # Q8 x2
            + [row(10, 1, 9, 1, 28.0, going=514.32), row(10, 2, 9, 2, 28.2, going=514.32, btn=80.0)])  # Q11, Q12
    f = flagged(table(rows))
    assert {(2, 1, "Q1"), (2, 2, "Q1")} <= f
    assert (3, None, "Q2") in f and (4, 1, "Q3") in f and (4, 3, "Q3s") in f and (5, None, "Q3b") in f
    assert (6, 1, "Q5") in f and (7, None, "Q6") in f and (8, None, "Q7") in f
    assert {(9, 1, "Q8"), (9, 2, "Q8")} <= f and (10, None, "Q11") in f and (10, 2, "Q12") in f
    assert not any(r in (1,) for r, _, _ in f)
    assert not any(q == "Q7" and r != 8 for r, _, q in f)        # a dead heat or a slower dog behind is fine


def test_weight_jump_against_recent_median_and_dead_heat():
    rows = [row(i, 1, 7 * i, 1, 28.0, w=w) for i, w in enumerate([30.0, 30.2, 30.1, 35.5, 30.3], start=1)]
    rows += [row(i, 2, 7 * i, 2, 28.3) for i in range(1, 6)]
    rows += [row(9, 1, 50, 1, 28.0, dh=True), row(9, 2, 50, 1, 28.0, dh=True), row(9, 3, 50, 3, 28.4)]
    f = flagged(table(rows))
    assert (4, 1, "Q1b") in f                                 # 35.5 against 30.1
    assert (5, 1, "Q1b") not in f                             # back to 30.3: the median of 30.2, 30.1, 35.5 is 30.2
    assert not any(r == 9 for r, _, _ in f)                   # dead heat for first: two winners is fine


def test_screened_values():
    rows = (good(1, 0) + [row(2, 1, 1, 1, 20.0, w=0.0), row(2, 2, 1, 2, 28.2), row(2, 3, 1, 3, 60.0)]
            + [row(3, 1, 2, 1, 28.0, dist=0.0), row(3, 2, 2, 2, 28.2, dist=0.0)]
            + [row(4, 1, 3, 2, 28.0), row(4, 2, 3, 3, 28.2)])
    con = table(rows)
    Q.flags(con, "ev", "fl", temp=True)
    s = {(r[0], r[1]): r[2:] for r in con.execute(f"""SELECT race_id, runner_id, weight_kg, finish_time_s, distance_m,
            race_status, qa_time FROM ({Q.screened_sql('ev', 'fl')})""").fetchall()}
    assert s[2, 1] == (None, 20.0, 480.0, "resulted", "invalid")     # weight blanked, time kept but invalid
    assert s[2, 3][1] is None and s[2, 3][4] == "ok"                  # slow: no time (well beaten), not invalid
    assert s[3, 1][2] is None and s[3, 1][1] == 28.0                  # distance blanked, times and place kept
    assert s[4, 1][3] == "qa_excluded"
    assert s[1, 1] == (30.0, 28.2, 480.0, "resulted", "ok")


def test_market_book_check():
    con = duckdb.connect()
    con.execute("CREATE TABLE p (race_id BIGINT, exchange VARCHAR, market VARCHAR, point VARCHAR, dog_id BIGINT, "
                "back0 DOUBLE, lay0 DOUBLE)")
    prices = {1: [(2.0, 2.1), (3.0, 3.2), (5.8, 6.2)],          # back book 1.006, lay 0.950: passes
              2: [(1.8, 2.1), (2.6, 3.2), (5.0, 6.2)],          # back book 1.140: wide, real, served
              3: [(2.2, 2.1), (3.0, 3.2), (5.8, 6.2)],          # back above lay: M2
              4: [(1.9, 1.95), (2.9, 2.95), (5.5, 5.6)]}        # back 1.053 ok, lay book 1.030 >= 1: crossed
    for r, ps in prices.items():
        for d, (b, la) in enumerate(ps):
            con.execute("INSERT INTO p VALUES (?, 'BF', 'WIN', 'm060', ?, ?, ?)", [r, d, b, la])
    Q.market_screen(con, price="p", out="qm", temp=True)
    fail = dict(con.execute("SELECT race_id, fail FROM qm").fetchall())
    assert fail == {1: None, 2: None, 3: "M2", 4: "M1"}


def test_flags_are_as_at():
    """Flags of the races before a day are the same whether or not later days are in the table."""
    rows = [row(i, 1, 7 * i, 1, 28.0, w=w) for i, w in enumerate([30.0, 30.2, 36.1, 30.1, 24.0], start=1)]
    rows += [row(i, 2, 7 * i, 2, 28.3 if i != 4 else 27.0, sex="b" if i < 5 else "d") for i in range(1, 6)]
    con = table(rows)
    full = flagged(con)
    con.execute("CREATE TABLE ev3 AS SELECT * FROM ev WHERE race_date < ?", [D0 + dt.timedelta(days=22)])
    part = flagged(con, "ev3")
    assert part == {f for f in full if f[0] <= 3}
    assert any(q == "Q7" for _, _, q in full) and any(q == "Q10" for _, _, q in full)


@pytest.mark.parametrize("rule", sorted(Q.RULES))
def test_every_rule_documented(rule):
    level, action, desc = Q.RULES[rule]
    assert level in ("run", "race") and desc


def test_measures_drop_invalid_times_but_keep_places():
    from varlab import measures
    rows = [row(1, 1, 0, 1, 20.0), row(1, 2, 0, 2, 28.2), row(1, 3, 0, 3, 28.4), row(1, 4, 0, 4, 60.0)]
    con = table(rows)
    con.execute("ALTER TABLE ev ADD COLUMN source VARCHAR DEFAULT 's'")
    con.execute("ALTER TABLE ev ADD COLUMN grade_raw VARCHAR")
    Q.flags(con, "ev", "fl", temp=True)
    con.execute(f"CREATE TABLE sc AS {Q.screened_sql('ev', 'fl')}")
    measures.build(con, events="sc", table="m", log=lambda *a: None)
    m = {r[0]: r[1:] for r in con.execute("SELECT runner_id, nfp, cap_time_s, time_capped, med_time_s FROM m").fetchall()}
    assert m[1][0] == 0.5 and m[1][1] is None and m[1][2] == "invalid"      # won; its 20 s time is not used
    assert m[2][3] == pytest.approx(28.3)                                    # median of 28.2 and 28.4 only
    assert m[4][1] == pytest.approx(1.015 * 28.3) and m[4][2] == "missing"   # slow: well beaten


def test_market_views_serve_screened_snapshots(tmp_path):
    from varlab import market
    con = duckdb.connect()
    con.execute(f"ATTACH '{(tmp_path / 's.duckdb').as_posix()}' AS src")
    con.execute("CREATE SCHEMA src.model")
    con.execute("CREATE TABLE src.model.bf_price (race_id BIGINT, exchange VARCHAR, market VARCHAR, point VARCHAR, "
                "dog_id BIGINT, back0 DOUBLE, lay0 DOUBLE, race_date DATE)")
    for v in ("bf_market", "bf_exacta", "race_bf"):
        con.execute(f"CREATE TABLE src.model.{v} (race_id BIGINT, race_date DATE)")
    for r, ps in {1: [(2.0, 2.1), (3.0, 3.2), (5.8, 6.2)], 2: [(1.9, 1.95), (2.9, 2.95), (5.5, 5.6)]}.items():
        for d, (b, la) in enumerate(ps):
            con.execute("INSERT INTO src.model.bf_price VALUES (?, 'BF', 'WIN', 'm060', ?, ?, ?, DATE '2018-01-01')",
                        [r, d, b, la])
    assert con.execute(f"SELECT count(*) FROM {market.full(con, 'a')['price']}").fetchone()[0] == 6   # no qa.market
    con.execute("CREATE SCHEMA qa")
    Q.market_screen(con, price="src.model.bf_price")
    v = market.full(con, "b")["price"]
    assert sorted({r[0] for r in con.execute(f"SELECT race_id FROM {v}").fetchall()}) == [1]           # 2 is crossed


def test_track_distance_time_check_is_as_at():
    """Q3c: a race 12% faster than the earlier races at its track and distance (a wrong distance) is caught; the
    earlier races are not judged by later ones."""
    rows = []
    for i in range(1, 26):
        rows += [row(i, 1, i, 1, 28.0 + 0.01 * (i % 3)), row(i, 2, i, 2, 28.3)]
    rows += [row(30, 1, 30, 1, 24.6), row(30, 2, 30, 2, 24.8)]           # 12% faster: wrong distance
    rows += [row(31, 1, 31, 1, 28.9), row(31, 2, 31, 2, 29.1)]           # 3% slower: heavy going, fine
    f = flagged(table(rows))
    assert (30, None, "Q3c") in f and not any(q == "Q3c" and r != 30 for r, _, q in f)


def test_sectional_and_finish_time_rules_cover_every_entry_of_the_field():
    """VarLabLegacy's report: sectionals of 0 and sectionals longer than the finish time, also on disqualified
    entries; and finish times of 0. Void entries are not in the field (Q0), so no other rule sees them."""
    rows = good(1, 0) + [row(1, 7, 0, None, 28.0, status="void", early=0.0),
                         row(1, 8, 0, 4, 24.8, status="dnf", early=24.8),
                         row(1, 9, 0, None, 0.0, status="disqualified", early=5.1)]
    con = table(rows)
    f = flagged(con)
    assert {(1, 7, "Q0"), (1, 8, "Q8"), (1, 9, "Q8f")} <= f and (1, 9, "Q8") not in f
    assert not any(d == 7 and q != "Q0" for _, d, q in f)
    Q.flags(con, "ev", "fl", temp=True)
    got = dict((d, (t, e)) for d, t, e in con.execute(
        f"SELECT runner_id, finish_time_s, early_time_s FROM ({Q.screened_sql('ev', 'fl')}) WHERE runner_id >= 7").fetchall())
    assert got == {8: (24.8, None), 9: (None, 5.1)}


def test_field_screen_removes_entries_that_did_not_take_part():
    """Q0 (the human, 2026-12-25): non-runner and void entries, and every entry of a void or no-result race, leave
    canon.event (kept in the raw table and qa.flag); the other rules see only the field."""
    rows = (good(1, 0) + [row(1, 9, 0, None, None, status="non_runner", w=0.0, born=dt.date(2018, 3, 1))]
            + good(2, 1, rstatus="void") + [row(2, 8, 1, None, None, status="dnf", rstatus="void")]
            + [row(3, d, 2, None, None, status="non_runner", rstatus="no_result") for d in (1, 2)]
            + good(4, 3, kind="trial") + [row(4, 7, 3, None, None, kind="trial", status="void", early=0.0)])
    con = table(rows)
    f = flagged(con)
    q0 = {(r, d) for r, d, q in f if q == "Q0"}
    assert q0 == {(1, 9), (2, 1), (2, 2), (2, 3), (2, 8), (3, 1), (3, 2), (4, 7)}
    assert not any(q != "Q0" for r, d, q in f if (r, d) in q0 or r in (2, 3))   # no other rule sees them
    con.execute("ALTER TABLE ev ADD COLUMN n_declared INTEGER")
    Q.flags(con, "ev", "fl", temp=True)
    sc = con.execute(f"SELECT * FROM ({Q.screened_sql('ev', 'fl', con)})").df()
    assert sorted(zip(sc.race_id, sc.runner_id)) == [(1, 1), (1, 2), (1, 3), (4, 1), (4, 2), (4, 3)]
    assert "n_declared" not in sc.columns
    assert con.execute("SELECT count(*) FROM ev").fetchone()[0] == len(rows)       # the raw table keeps them all