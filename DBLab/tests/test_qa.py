"""QA reports new items only for 'new' checks; known items are summarised (core.qa_known)."""
import duckdb

from gbgb import qa

CHECK = [("odd values", "SELECT v::VARCHAR, v FROM t WHERE v % 2 = 1", "WARN", "new")]
FAIL_CHECK = [("bad values", "SELECT v::VARCHAR FROM t WHERE v < 0", "FAIL", "all")]


def _con(values):
    con = duckdb.connect()
    con.execute("CREATE SCHEMA raw; CREATE SCHEMA core; CREATE TABLE raw.date_winner (day VARCHAR)")
    con.execute("CREATE TABLE t (v INTEGER)")
    con.executemany("INSERT INTO t VALUES (?)", [[v] for v in values])
    return con


def _run(con, monkeypatch, checks=CHECK):
    monkeypatch.setattr(qa, "INFO", [])
    lines = []
    fails = qa.run(con=con, log=lines.append, reload_date_pages=False, checks=checks)
    last = con.execute("SELECT status, n_problems, n_new, n_resolved FROM core.qa_result ORDER BY run_at DESC LIMIT 1").fetchone()
    return fails, last, "\n".join(lines)


def test_first_run_sets_baseline(monkeypatch):
    con = _con([1, 2, 3])
    _, last, out = _run(con, monkeypatch)
    assert last == ("KNOWN", 2, 0, 0) and "[BASE]" in out
    assert con.execute("SELECT count(*) FROM core.qa_known").fetchone()[0] == 2


def test_new_item_reported_known_summarised(monkeypatch):
    con = _con([1, 3])
    _run(con, monkeypatch)
    con.execute("INSERT INTO t VALUES (5)")
    _, last, out = _run(con, monkeypatch)
    assert last == ("WARN", 3, 1, 0)
    assert "1 new (2 known)" in out and '"5"' in out
    _, last, out = _run(con, monkeypatch)  # reported once; next run it is known
    assert last == ("KNOWN", 3, 0, 0) and "Known issues" in out and "odd values: 3" in out


def test_resolved_items_leave_known(monkeypatch):
    con = _con([1, 3])
    _run(con, monkeypatch)
    con.execute("DELETE FROM t WHERE v = 3")
    _, last, out = _run(con, monkeypatch)
    assert last == ("KNOWN", 1, 0, 1) and "1 resolved" in out
    assert con.execute("SELECT item_key FROM core.qa_known").fetchall() == [("1",)]


def test_all_mode_always_reports(monkeypatch):
    con = _con([-1])
    fails, _, out = _run(con, monkeypatch, FAIL_CHECK)
    fails2, last, out2 = _run(con, monkeypatch, FAIL_CHECK)
    assert fails == fails2 == 1 and last[0] == "FAIL" and "[FAIL] bad values: 1" in out2


def test_legacy_lists_known(monkeypatch):
    con = _con([1, 3])
    _run(con, monkeypatch)
    lines = []
    qa.legacy(con=con, log=lines.append)
    assert lines[0].startswith("odd values: 2 known") and len(lines) == 3
