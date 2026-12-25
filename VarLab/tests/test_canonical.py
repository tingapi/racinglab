import duckdb
import pytest

from conftest import TROTS, build_gbgb

from varlab import asat, canonical, config, quality


def _events(con):
    build_gbgb(con)
    return con.execute("""SELECT race_id, event_seq, event_ts_estimated, src_build_id
                          FROM canon.event GROUP BY ALL ORDER BY event_seq""").fetchall()


def test_one_row_per_runner(synthetic):
    build_gbgb(synthetic)
    assert synthetic.execute("SELECT count(*) FROM canon.event").fetchone()[0] == 10


def test_ordering_trial_first_untimed_last(synthetic):
    ev = _events(synthetic)
    # trial (00:00) < 19:00 < 19:15 < untimed race (23:00 + race_no) < next day
    assert [r[0] for r in ev] == [1, 2, 3, 4, 5]
    assert [r[1] for r in ev] == [1, 2, 3, 4, 5]
    assert [r[2] for r in ev] == [False, False, False, True, False]
    assert {r[3] for r in ev} == {7}  # source build id carried on every row


def test_runners_of_a_race_share_event_seq(synthetic):
    build_gbgb(synthetic)
    assert synthetic.execute(
        "SELECT max(n) FROM (SELECT race_id, count(DISTINCT event_seq) n FROM canon.event GROUP BY 1)").fetchone()[0] == 1


def test_truncated_keeps_full_event_seq(synthetic):
    build_gbgb(synthetic)
    cut = synthetic.execute("SELECT min(event_ts) FROM canon.event WHERE race_id = 4").fetchone()[0]
    build_gbgb(synthetic, table="canon.event_before", before_ts=cut)
    rows = synthetic.execute("SELECT DISTINCT race_id, event_seq FROM canon.event_before ORDER BY 1").fetchall()
    assert rows == [(1, 1), (2, 2), (3, 3)]


def test_live_canon_matches_model_run():
    """Integration: canon.event_raw has one row per model.run row, and canon.event one per entry of it in the field
    (screen Q0: took part in a race that counted), the rest flagged Q0 (run build-canon first)."""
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
    try:
        if not con.execute("SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'canon' AND table_name = 'event'"
                           ).fetchone()[0]:
            pytest.skip("canon.event not built yet (build-canon)")
        built_from = con.execute("SELECT max(src_build_id) FROM canon.event").fetchone()[0]
        now = con.execute("SELECT build_id FROM src.model.contract").fetchone()[0]
        if built_from != now:
            pytest.skip(f"canon.event built from source build {built_from}, source is now {now}: rebuild")
        diff = con.execute("""SELECT count(*) FROM (
            (SELECT race_id, runner_id FROM canon.event_raw EXCEPT ALL SELECT race_id, dog_id FROM src.model.run)
            UNION ALL
            (SELECT race_id, dog_id FROM src.model.run EXCEPT ALL SELECT race_id, runner_id FROM canon.event_raw))"""
                           ).fetchone()[0]
        assert diff == 0
        field = f"SELECT race_id, runner_id FROM canon.event_raw WHERE {quality.IN_FIELD}"
        diff = con.execute(f"""SELECT count(*) FROM (
            (SELECT race_id, runner_id FROM canon.event EXCEPT ALL {field})
            UNION ALL
            ({field} EXCEPT ALL SELECT race_id, runner_id FROM canon.event))""").fetchone()[0]
        assert diff == 0
        n_raw, n_ev, n_q0 = con.execute("""SELECT (SELECT count(*) FROM canon.event_raw), (SELECT count(*) FROM canon.event),
            (SELECT count(*) FROM qa.flag WHERE rule = 'Q0')""").fetchone()
        assert n_raw - n_ev == n_q0
    finally:
        con.close()


# ---- canonical schema: validation, capabilities, a second source ----

def test_gbgb_canonical_columns_and_capabilities(synthetic):
    build_gbgb(synthetic, screen=False)                 # the canonical layer itself (the screen drops n_declared)
    cols = [r[0] for r in synthetic.execute("DESCRIBE canon.event").fetchall()]
    assert cols[:len(canonical.NAMES)] == canonical.NAMES  # canonical first, in order
    assert all(c.startswith("x_") for c in cols[len(canonical.NAMES):])
    have = canonical.supplied(synthetic)
    assert {"core", "start", "comments", "conn.trainer", "conn.sire", "sp", "exchange"} <= have
    assert not {"conn.driver", "conn.jockey", "conn.breeder"} & have
    row = synthetic.execute("SELECT canonical_version, source, src_build_id, entries FROM canon.contract").fetchone()
    assert row == (canonical.VERSION, "dblab_gbgb", 7, 10)
    assert synthetic.execute("SELECT src_contract_version FROM canon.contract").fetchone()[0] == "2.0"


def test_feat_contract_follows_canon_and_catalog(synthetic):
    from varlab import store
    build_gbgb(synthetic)
    store.TableWriter(synthetic, "t1").write(
        synthetic.execute("SELECT source, race_id, runner_id FROM canon.event").fetchnumpy(), {"f1": [1.0] * 10})
    store.record(synthetic, "t1", [{"name": "f1", "family": "x"}])
    row = synthetic.execute("""SELECT store_version, variables, tables, dblab_contract_version, dblab_builds,
                                      canonical_version, decision_lead_s, data_from <= data_to FROM feat.contract""").fetchall()
    assert row == [(store.STORE_VERSION, 1, 1, "2.0", "7", canonical.VERSION, 60, True)]


def test_trots_source_builds_through_the_same_path(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    rows = trots.execute("""SELECT race_id, event_seq, race_kind, runner_id, start_pos, start_row, driver_id,
                                   entry_status FROM canon.event ORDER BY event_seq, runner_id""").fetchall()
    assert [r[0] for r in rows][:2] == [901, 901] and rows[0][2] == "trial"   # qualifier first on its day
    assert (902, 2, "race", 13, 1, 2, 53, "ran") in rows                   # second row, post 1
    assert (903, 3, "race", 13, 2, 1, 53, "dnf") in rows
    have = canonical.supplied(trots)
    assert "conn.driver" in have and not {"comments", "sectionals", "sp", "exchange", "conn.owner"} & have


def test_undeclared_group_with_values_is_rejected(trots):
    lying = canonical.Adapter("synthetic_trots", TROTS.sql.replace("NULL::VARCHAR AS comment_raw", "'x' AS comment_raw"),
                              TROTS.capabilities, TROTS.build_id)
    with pytest.raises(canonical.CanonicalError, match="comment_raw has values but group comments"):
        canonical.build(trots, lying, log=lambda *a: None)


def test_bad_type_enum_and_extra_are_rejected(trots):
    for old, new, msg in [("r.dist_m::DOUBLE AS distance_m", "r.dist_m AS distance_m", "distance_m is INTEGER"),
                          ("'flat' AS obstacle", "'grass' AS obstacle", "obstacle has values"),
                          ("s.galloped AS x_galloped", "s.galloped AS galloped", "extra columns must start with x_")]:
        bad = canonical.Adapter("synthetic_trots", TROTS.sql.replace(old, new), TROTS.capabilities, TROTS.build_id)
        with pytest.raises(canonical.CanonicalError, match=msg):
            canonical.build(trots, bad, log=lambda *a: None)


def prior_form(con, inp, race_ids):
    """A source-agnostic as-at feature on canonical columns only: earlier-day runs, wins and mean finish time."""
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id), count(h.race_id) FILTER (WHERE h.finish_pos = 1),
               avg(h.finish_time_s)
        FROM {inp.events} t LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id AND h.race_date < t.race_date
             AND h.entry_status = 'ran'
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def leaky_form(con, inp, race_ids):
    ids = ",".join(str(int(r)) for r in race_ids)
    return con.execute(f"""
        SELECT t.race_id, t.runner_id, count(h.race_id) FROM {inp.events} t
        LEFT JOIN {inp.events} h ON h.runner_id = t.runner_id AND h.event_seq < t.event_seq
        WHERE t.race_id IN ({ids}) GROUP BY ALL""").fetchall()


def test_source_agnostic_feature_is_as_at_on_both_sources(synthetic, trots):
    build_gbgb(synthetic)
    canonical.build(trots, TROTS, log=lambda *a: None)
    assert asat.check(synthetic, prior_form, "canon.event", [2, 3, 4, 5]) == []
    assert asat.check(trots, prior_form, "canon.event", [902, 903, 904]) == []
    assert asat.check(trots, leaky_form, "canon.event", [903, 904]) != []  # same-day runs leak
    rows = prior_form(trots, asat.full_inputs(trots, "canon.event"), [904])
    assert (904, 11, 2, 1, 149.5) in rows and (904, 14, 1, 1, 149.5) in rows


def test_harness_blanks_results_and_extras(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    h, _ = asat.truncated_history(trots, "canon.event", 904)
    rows = trots.execute(f"SELECT finish_pos, finish_time_s, entry_status, x_galloped, start_pos, driver_id "
                         f"FROM {h} WHERE race_id = 904").fetchall()
    assert all(r[:4] == (None,) * 4 and r[4] is not None and r[5] is not None for r in rows)


def test_lead_on_a_source_without_exchange_is_rejected(trots):
    canonical.build(trots, TROTS, log=lambda *a: None)
    with pytest.raises(ValueError, match="no exchange market"):
        asat.check(trots, prior_form, "canon.event", [904], lead_s=60)
