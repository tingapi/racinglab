"""E3 comments: the token parser, per-run measures, and comment-qualified speed vs par."""
import duckdb
import pytest

from varlab import comments
from varlab.comments import parse_token


def _one(tok):
    items = parse_token(tok)
    assert len(items) == 1, items
    return items[0]


@pytest.mark.parametrize("tok, cat, label, bends", [
    ("Crd1", "trouble", "crowded", (1, 1)),
    ("Crd 1/4", "trouble", "crowded", (1, 4)),     # between bends 1 and 4 (Valley / Towcester key)
    ("Crd1&2", "trouble", "crowded", (1, 2)),
    ("FcdTCk1", "trouble", "checked", (1, 1)),
    ("Ld2/3-4", "lead", "led", (2, 4)),
    ("LedTo3", "lead", "led", (1, 3)),         # led from the start to bend 3
    ("LdT1", "lead", "led", (1, 1)),
    ("Blk3", "trouble", "baulked", (3, 3)),
    ("VSAw", "break", "vslow", (None, None)),
    ("(HT)", "marker", "hand_timed", (None, None)),
    ("(HndTm)", "marker", "hand_timed", (None, None)),
    ("(Handslip)", "marker", "handslip", (None, None)),
    ("MidToRls", "line", "middle_to_rails", (None, None)),
    ("NotChasing", "run", "not_chasing", (None, None)),
])
def test_single_tokens(tok, cat, label, bends):
    i = _one(tok)
    assert (i["cat"], i["label"], (i["bend_min"], i["bend_max"])) == (cat, label, bends)


def test_modifiers_places_and_joined_words():
    assert _one("BCrd1")["badly"] and _one("BadlyBaulked1")["badly"] and _one("VBBmp1")["badly"]
    assert _one("SltCrd1")["label"] == "crowded_mild"
    assert _one("CrdRnUp")["runup"] and _one("StmbStt")["start"] and _one("LedRunIn")["runin"]
    i = _one("Crd1&RnIn")
    assert i["bend_min"] == 1 and i["runin"]
    assert [x["label"] for x in parse_token("Crd&Led1")] == ["crowded", "led"]
    assert all(x["bend_min"] == 1 for x in parse_token("Crd&Led1"))     # the location applies to both
    assert [x["label"] for x in parse_token("SAwEP")] == ["slow", "early"]
    assert [x["label"] for x in parse_token("MidCrd1")] == ["middle", "crowded"]
    assert _one("xyzzy")["cat"] is None


COLS = ("race_id BIGINT, runner_id BIGINT, comment_raw VARCHAR")


def test_run_measures_and_race_counts():
    con = duckdb.connect()
    con.execute(f"CREATE TABLE ev ({COLS})")
    con.executemany("INSERT INTO ev VALUES (?, ?, ?)", [
        (1, 11, "QAw,Rls,ALd"), (1, 12, "SAw,Crd1,MidToWide"), (1, 13, "EP,Bmp3,RanOn"), (1, 14, "Mid,(HT)"),
        (2, 21, "Rls,ClrRun"), (2, 22, "Wide,EvCh"),
    ])
    comments.build(con, events="ev", log=lambda *a: None)
    r = {x[0]: x[1:] for x in con.execute("""SELECT runner_id, break_quick, break_slow, led_early, tr_any, tr_early,
            tr_late, line_pos, fin_strong, hand_timed, race_n_tr, race_others_tr_early, race_clean
            FROM meas.cmt""").fetchall()}
    assert r[11][:6] == (True, False, True, False, False, False) and r[11][6] == 0.0
    assert r[12][3:6] == (True, True, False) and r[12][6] == pytest.approx(1.5)   # middle -> wide
    assert r[13][3:6] == (True, False, True) and r[13][7]
    assert r[14][8] and r[14][6] == 1.0
    assert r[11][9:] == (2, 1, False) and r[12][9:] == (2, 0, False)              # others' early trouble
    assert r[21][9:] == (0, 0, True) and r[22][11]                                  # a clean race


def test_qualified_speed_par():
    con = duckdb.connect()
    con.execute("CREATE TABLE speed_par (race_id BIGINT, runner_id BIGINT, event_seq BIGINT, start_pos INTEGER, "
                "speed_par DOUBLE, nfp DOUBLE)")
    con.executemany("INSERT INTO speed_par VALUES (?, ?, 1, 1, ?, ?)",
                    [(1, 11, 101.0, 0.5), (1, 12, 99.0, -0.5), (1, 14, 100.0, 0.0), (2, 21, 100.5, 0.5),
                     (2, 22, 100.2, -0.5), (3, 31, 100.0, 0.5)])
    con.execute(f"CREATE TABLE ev ({COLS})")
    con.executemany("INSERT INTO ev VALUES (?, ?, ?)", [
        (1, 11, "QAw,Rls"), (1, 12, "Crd1"), (1, 14, "Mid,(HT)"), (2, 21, "Rls"), (2, 22, "Wide")])
    comments.build(con, events="ev", log=lambda *a: None)
    comments.combine(con, speed_par="speed_par", events="ev", trouble_costs=False, log=lambda *a: None)
    r = {x[0]: x[1:] for x in con.execute(
        "SELECT runner_id, speed_par_clean, speed_par_cleanrace, speed_par_traffic, nfp_clean FROM meas.feat").fetchall()}
    assert r[11] == (101.0, None, None, 0.5)       # clean run, but a race with trouble
    assert r[12] == (None, None, 99.0, None)       # traffic
    assert r[14][:2] == (None, None)               # hand-timed: never a clean speed_par
    assert r[21][:2] == (100.5, 100.5)             # clean run in a clean race
    assert r[31] == (None, None, None, None)       # no comment: unknown, not clean


def test_handslip_trials_left_out_of_trial_speed_par():
    from varlab.features import e1
    con = duckdb.connect()
    con.execute("CREATE TABLE t AS SELECT 99.0 AS speed_par, 1 AS n_took_part, TRUE AS handslip UNION ALL "
                "SELECT 99.0, 1, FALSE UNION ALL SELECT 99.0, 3, NULL")
    v = [x[0] for x in con.execute(f"SELECT {e1.MEASURES['speed_par_trl'][0]} FROM t").fetchall()]
    assert v[0] is None and float(v[1]) == pytest.approx(99.0 - 0.405) and float(v[2]) == pytest.approx(99.0 - 0.24)
