"""Automatic new-name decisions (update --mode lite) and their confirmation by a person."""
import csv

from gbgb import config, resolve


def _row(kind, a_key, a_n, b_key, b_n, suggested, a_id=1, b_id=2):
    # REVIEW_COLS order: entity_type, a_id, a_name, a_key, a_entries, b_id, b_name, b_key, b_entries,
    # string_score, suggested, evidence, decision, notes
    return [kind, a_id, a_key.title(), a_key, a_n, b_id, b_key.title(), b_key, b_n, 95.0, suggested, "", "", ""]


def _decisions(tmp_path):
    with open(tmp_path / "alias_decisions.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _setup(tmp_path, monkeypatch, rows=()):
    monkeypatch.setattr(config, "REF_DIR", tmp_path)
    monkeypatch.setattr(config, "REVIEW_DIR", tmp_path)
    with open(tmp_path / "alias_decisions.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=resolve.DECISION_COLS[:-1])  # an older file: no decided_by column
        w.writeheader()
        w.writerows(rows)


def test_clear_pairs_decided_unclear_left(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    rows = [_row("parent", "RURALSUPRISE", 1, "RURALSURPRISE", 4, "likely same (littermates listed under both names)"),
            _row("owner_group", "MRJRSMITH", 3, "MRJGSMITH", 99, "likely different (both active)"),
            _row("owner_group", "MRABLOGGS", 2, "MRBBLOGGS", 5, "unclear (different initials)")]
    new = {("parent", "RURALSUPRISE"), ("owner_group", "MRJRSMITH"), ("owner_group", "MRABLOGGS")}
    assert resolve.auto_decide(rows, new, log=lambda *_: None) == 1
    d = {(r["from_name_key"], r["to_name_key"]): r for r in _decisions(tmp_path)}
    assert d[("RURALSUPRISE", "RURALSURPRISE")]["decision"] == "same"
    assert d[("MRJRSMITH", "MRJGSMITH")]["decision"] == "different"
    assert all(r["decided_by"] == "auto" for r in d.values()) and len(d) == 2


def test_never_overrides_a_person(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, [{"entity_type": "parent", "from_name_key": "RURALSUPRISE",
                                    "to_name_key": "RURALSURPRISE", "decision": "different",
                                    "decided_on": "2026-12-01", "notes": "", "from_entries": 1, "to_entries": 4}])
    rows = [_row("parent", "RURALSUPRISE", 1, "RURALSURPRISE", 4, "likely same (littermates)")]
    assert resolve.auto_decide(rows, {("parent", "RURALSUPRISE")}, log=lambda *_: None) == 0
    (r,) = _decisions(tmp_path)
    assert r["decision"] == "different" and r.get("decided_by") in (None, "", "human")


def test_merge_that_moves_an_existing_name_is_held(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    # the new spelling has more entries than the existing one: the existing name would move
    rows = [_row("parent", "NEWBIG", 50, "OLDSMALL", 3, "likely same (littermates)")]
    msgs = []
    assert resolve.auto_decide(rows, {("parent", "NEWBIG")}, log=msgs.append) == 0
    assert _decisions(tmp_path) == [] and any("left for review" in m for m in msgs)


def test_person_confirms_or_changes_auto(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    rows = [_row("parent", "RURALSUPRISE", 1, "RURALSURPRISE", 4, "likely same (littermates)"),
            _row("owner_group", "MRJRSMITH", 3, "MRJGSMITH", 99, "likely different (both active)")]
    resolve.auto_decide(rows, {("parent", "RURALSUPRISE"), ("owner_group", "MRJRSMITH")}, log=lambda *_: None)
    rows[0][12] = "same"        # confirmed as it is
    rows[1][12] = "same"        # changed
    with open(tmp_path / "candidates_new.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(resolve.REVIEW_COLS)
        w.writerows(rows)
    resolve.apply_decisions(log=lambda *_: None)
    d = {r["from_name_key"]: r for r in _decisions(tmp_path)}
    assert d["RURALSUPRISE"]["decision"] == "same" and d["RURALSUPRISE"]["decided_by"] == "human"
    assert d["MRJRSMITH"]["decision"] == "same" and d["MRJRSMITH"]["decided_by"] == "human"

def test_refresh_pending_drops_pairs_decided_by_a_person(tmp_path, monkeypatch):
    import duckdb
    _setup(tmp_path, monkeypatch, [
        {"entity_type": "parent", "from_name_key": "HAWKFIELDOZARD", "to_name_key": "HAWKFIELDOZARK",
         "decision": "same", "decided_on": "2026-12-23", "notes": "", "from_entries": 1, "to_entries": 38}])
    rows = [_row("parent", "HAWKFIELDOZARD", 1, "HAWKFIELDOZARK", 38, "unclear"),           # decided by a person
            _row("parent", "RURALSUPRISE", 1, "RURALSURPRISE", 4, "likely same (littermates)"),  # automatic
            _row("owner_group", "MRKOROBINSON", 1, "MRKBROBINSON", 329, "unclear")]          # still waiting
    resolve.auto_decide(rows[1:2], {("parent", "RURALSUPRISE")}, log=lambda *_: None)
    with open(tmp_path / "candidates_new.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(resolve.REVIEW_COLS)
        w.writerows(rows)
    con = duckdb.connect()
    con.execute("CREATE SCHEMA core")
    assert resolve.refresh_pending(con, log=lambda *_: None) == 1
    got = sorted(con.execute("SELECT a_name, auto_decision FROM core.name_review_pending").fetchall(),
                 key=lambda r: r[0])
    assert got == [("Mrkorobinson", None), ("Ruralsuprise", "same")]
    assert len(list(csv.reader(open(tmp_path / "candidates_new.csv", encoding="utf-8-sig")))) == 4  # CSV untouched
