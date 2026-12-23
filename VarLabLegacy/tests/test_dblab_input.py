"""varlablegacy.dblab_input: the DBLab-fed stage-1 input of the legacy code (V3 step 5b)."""
import datetime as dt
import re

import pandas as pd
import pytest

from conftest import D, D1, SYNTHETIC_MARKET, make_source, race, run
from varlablegacy import contract, dblab_input, source


@pytest.fixture
def mapping_dir(tmp_path):
    d = tmp_path / "mapping"
    d.mkdir()
    pd.DataFrame({"class_raw": ["A1", "OR"], "grade_group": [2, 1], "races": [1, 1], "first": ["", ""],
                  "last": ["", ""]}).to_csv(d / "grade_groups.csv", index=False)
    flags = list(dblab_input.FLAG_SOURCE.values())
    look = pd.DataFrame(0, index=range(2), columns=flags, dtype="int8")
    look.loc[0, "cmt_middle"] = 1        # 'MID,CRD1' -> middle + trouble
    look.loc[0, "cmt_trouble_negative"] = 1
    look.insert(0, "comment", ["MID,CRD1", "RANON"])
    look.loc[1, "cmt_finish_positive"] = 1
    look.to_parquet(d / "comment_flags.parquet", index=False)
    tok = pd.DataFrame(0, index=range(2), columns=flags, dtype="int8")
    tok.insert(0, "token", ["WIDE", "CRD"])
    tok.loc[0, "cmt_wide"] = 1
    tok.loc[1, "cmt_trouble_negative"] = 1
    tok.to_csv(d / "comment_tokens.csv", index=False)
    return d


def _con(tmp_path, races, runs, tables=None):
    src = make_source(tmp_path / "src.duckdb", races=races, runs=runs, tables=tables)
    return source.connect(db=tmp_path / "vll.duckdb", src_db=src, retries=0)


def test_row_set_flags_grades_and_run_id(tmp_path, mapping_dir):
    races = [race(1, "trial"), race(2, off="19:00"), race(3, off="19:15", no=2), race(4, off="20:00", no=3)]
    races[1]["class_raw"], races[2]["class_raw"] = "A1", "XX"     # XX: a grade without a group -> NULL
    races[3]["status"] = "void"
    runs = [run(1, 1, 1, 1, "trial"),
            run(2, 1, 1, 1), run(2, 2, 2, 2), run(2, 3, 3, 3), run(2, 4, 4, None),
            run(3, 5, 1, 1), run(3, 6, 2, 2), run(4, 7, 1, 1)]
    runs[3]["status"], runs[4]["status"] = "dnf", "non_runner"
    for r, c in zip(runs[1:4] + runs[5:7], ["MID,CRD1", "Wide,Crd2", "Unseen3", None, "RanOn"]):
        r["comment_raw"] = c
    con = _con(tmp_path, races, runs)
    try:
        df = dblab_input.DBLabReader(con, mapping_dir=mapping_dir).update_cell(D, D)
    finally:
        con.close()
    assert sorted(zip(df.ra_race_id, df.rn_dog_id)) == [(2, 1), (2, 2), (2, 3), (3, 5), (3, 6)]  # no trial, NR, void
    assert df.ru_run_id.is_monotonic_increasing and df.ru_run_id.is_unique
    assert list(df.ra_grade_group[df.ra_race_id == 2].unique()) == [2.0] and df.ra_grade_group[df.ra_race_id == 3].isna().all()
    f = df.set_index("rn_dog_id")
    assert (f.loc[1, "ru_com_mid"], f.loc[1, "ru_com_tbl"], f.loc[1, "ru_com_wid"]) == (1, 1, 0)     # lookup
    assert (f.loc[2, "ru_com_wid"], f.loc[2, "ru_com_tbl"], f.loc[2, "ru_com_mid"]) == (1, 1, 0)     # token rule
    assert f.loc[3, list(dblab_input.FLAGS)].sum() == 0                                          # unknown tokens
    assert f.loc[5, list(dblab_input.FLAGS)].sum() == 0                                          # no comment
    assert f.loc[6, "ru_com_fip"] == 1
    assert df.me_race_date.iloc[0] == (D - dt.date(1899, 12, 30)).days


def test_prices_off_vs_lead(tmp_path, mapping_dir):
    races = [race(2, off="19:00"), race(5, off="19:00", day=D1)]
    runs = [run(2, 1, 1, 2), run(2, 3, 3, 3), run(5, 1, 1, 3, day=D1), run(5, 3, 2, 1, day=D1)]
    con = _con(tmp_path, races, runs, tables=SYNTHETIC_MARKET)
    try:
        off = dblab_input.DBLabReader(con, mapping_dir=mapping_dir).update_cell(D, D1).set_index(["ra_race_id", "rn_dog_id"])
        lead = dblab_input.DBLabReader(con, price_lead=60, mapping_dir=mapping_dir).update_cell(D, D1).set_index(
            ["ra_race_id", "rn_dog_id"])
    finally:
        con.close()
    b = "ru_exc_one_inc_liv_win_bac_pri_0"
    assert off.loc[(5, 1), b] == 3.0 and lead.loc[(5, 1), b] == 4.0       # off vs m060 (never the m015 sentinel)
    assert off.loc[(2, 1), b] == 2.5 and pd.isna(lead.loc[(2, 1), b])       # race 2 dog 1: 'off' only
    assert lead.loc[(5, 1), "ra_exc_one_inc_liv_win_pool"] == 100.0 and pd.isna(off.loc[(5, 1), "ra_exc_one_inc_liv_win_pool"])


def test_contract_covers_every_column_read():
    sql = dblab_input.ROWS_SQL + dblab_input.RUN_ID_SQL
    for alias, view in (("r", "run"), ("x", "race")):
        used = set(re.findall(rf"\b{alias}\.([a-z_0-9]+)", sql))
        missing = used - set(contract.EXPECTED[view])
        assert not missing, (view, missing)


def test_screens_blank_the_legacy_inputs(tmp_path, mapping_dir):
    """Store 0.2: VarLab's data-quality screens (varlablegacy.quality) reach the legacy inputs. Each rule blanks the
    inputs its canonical field feeds; 'times' blanks finish time and sectional, the place stays; Q6 drops the race."""
    races = [race(2, off="19:00"), race(3, off="19:15", no=2), race(4, off="19:30", no=3)]
    runs = [run(2, 1, 1, 1), run(2, 2, 2, 2), run(2, 3, 3, 3), run(3, 5, 1, 1), run(3, 6, 2, 2),
            run(4, 7, 1, 1), run(4, 8, 2, 2)]
    for r in runs:
        r.update(weight_kg=30.0, sectional=5.0, dog_born_month=dt.date(2015, 6, 1))
    con = _con(tmp_path, races, runs)
    try:
        con.execute("CREATE SCHEMA qa")
        con.execute("CREATE TABLE qa.flag (race_id BIGINT, runner_id BIGINT, rule VARCHAR, value DOUBLE)")
        con.execute("""INSERT INTO qa.flag VALUES (2, 1, 'Q1', 0), (2, 2, 'Q3', 20), (2, 3, 'Q8', 0), (2, 3, 'Q5', 9),
                       (3, NULL, 'Q2', 0), (3, NULL, 'Q7', 0.3), (3, 6, 'Q3s', 8), (4, NULL, 'Q6', 0),
                       (2, 1, 'Q12', 60)""")
        df = dblab_input.DBLabReader(con, mapping_dir=mapping_dir, screen=True).update_cell(D, D)
        plain = dblab_input.DBLabReader(con, mapping_dir=mapping_dir, screen=False).update_cell(D, D)
    finally:
        con.close()
    assert sorted(df.rn_dog_id) == [1, 2, 3, 5, 6] and sorted(plain.rn_dog_id) == [1, 2, 3, 5, 6, 7, 8]   # Q6
    f = df.set_index("rn_dog_id")
    nan = lambda d, c: pd.isna(f.loc[d, c])
    assert nan(1, "ru_weight_kg") and f.loc[1, "ru_run_time"] == 28.5 and f.loc[1, "ru_sectional"] == 5.0
    assert nan(2, "ru_run_time") and nan(2, "ru_sectional") and f.loc[2, "ru_position"] == 2 and f.loc[2, "ru_weight_kg"] == 30
    assert nan(3, "ru_sectional") and f.loc[3, "ru_run_time"] == 28.5 and nan(3, "ru_dog_born_month_id")
    assert nan(5, "ra_distance_m") and nan(5, "ru_run_time") and nan(5, "ru_sectional") and f.loc[5, "ru_position"] == 1
    assert nan(6, "ru_run_time") and nan(6, "ru_sectional")                          # Q7 (race) and Q3s
    assert plain.drop(columns="ru_run_id").notna().sum().sum() > df.notna().sum().sum()


def test_every_screen_action_has_a_legacy_mapping():
    """A rule added to the fork must say what it does to the legacy inputs."""
    from varlablegacy import quality
    assert {act for _, act, _ in quality.RULES.values()} <= set(dblab_input.SCREEN_INPUTS)


def test_the_build_requires_the_screens(tmp_path, mapping_dir):
    con = _con(tmp_path, [race(2, off="19:00")], [run(2, 1, 1, 1), run(2, 2, 2, 2)])
    try:
        with pytest.raises(RuntimeError, match="qa.flag"):
            dblab_input.DBLabReader(con, mapping_dir=mapping_dir, screen=True)
    finally:
        con.close()
