"""Offline tests for the fetcher: write guard, file naming, save-if-changed."""
import pytest

from gbgb import config, fetch


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    src = tmp_path / "source"
    out = tmp_path / "fetched"
    (src / "MeetingPages" / "2026-12-01").mkdir(parents=True)
    (src / "DatePages").mkdir(parents=True)
    monkeypatch.setattr(config, "FETCH_DIR", out)
    monkeypatch.setattr(config, "MEETING_DIRS", [src / "MeetingPages", out / "MeetingPages"])
    monkeypatch.setattr(config, "DATE_DIRS", [src / "DatePages", out / "DatePages"])
    monkeypatch.setattr(config, "READ_ONLY_DIRS", [src])
    return src, out


def test_refuses_source_and_outside(dirs, tmp_path):
    src, out = dirs
    with pytest.raises(fetch.FetchError):
        fetch._check_target(src / "MeetingPages" / "x.json")
    with pytest.raises(fetch.FetchError):
        fetch._check_target(tmp_path / "elsewhere.json")
    fetch._check_target(out / "MeetingPages" / "2026-12-01" / "x.json")  # allowed


def test_refuses_fetch_dir_inside_source(tmp_path, monkeypatch):
    src = tmp_path / "source"
    monkeypatch.setattr(config, "FETCH_DIR", src / "sub")
    monkeypatch.setattr(config, "READ_ONLY_DIRS", [src])
    with pytest.raises(fetch.FetchError):
        fetch._check_target(src / "sub" / "MeetingPages" / "x.json")


def test_name_from_json_and_label_map(dirs):
    m = {"meetingDate": "02/12/2026", "meetingId": 1, "trackName": "Star Pelaw"}
    assert fetch.meeting_file_name(m) == ("2026-12-02", "2026-12-02.PELAW GRANGE.1.json")
    m = {"meetingDate": "02/12/2026", "meetingId": 2, "trackName": "Central Park"}
    assert fetch.meeting_file_name(m) == ("2026-12-02", "2026-12-02.CENTRAL PARK.2.json")


def test_existing_name_reused(dirs):
    src, _ = dirs
    (src / "MeetingPages" / "2026-12-01" / "2026-12-01.BRIGHTON & HOVE.7.json").write_bytes(b"[]\r\n")
    m = {"meetingDate": "01/12/2026", "meetingId": 7, "trackName": "Hove"}
    assert fetch.meeting_file_name(m) == ("2026-12-01", "2026-12-01.BRIGHTON & HOVE.7.json")


def test_save_only_when_changed(dirs):
    src, out = dirs
    rel = "2026-12-01/2026-12-01.MONMORE.5.json"
    (src / "MeetingPages" / rel).write_bytes(b'[{"a":1}]\r\n')
    assert fetch._save("meeting", rel, b'[{"a":1}]', dry_run=False) == "unchanged"
    assert not (out / "MeetingPages" / rel).exists()
    assert fetch._save("meeting", rel, b'[{"a":2}]', dry_run=False) == "changed"
    assert (out / "MeetingPages" / rel).read_bytes() == b'[{"a":2}]\r\n'
    assert (src / "MeetingPages" / rel).read_bytes() == b'[{"a":1}]\r\n'  # source untouched
    assert fetch._save("meeting", rel, b'[{"a":2}]', dry_run=False) == "unchanged"
    assert fetch._save("date", "2026-12-03.json", b'{"items":[]}', dry_run=True) == "new"
    assert not (out / "DatePages" / "2026-12-03.json").exists()


def test_replaced_copy_kept_in_revisions(dirs):
    src, out = dirs
    rel = "2026-12-02/2026-12-02.ROMFORD.9.json"
    assert fetch._save("meeting", rel, b'[{"t":"A"}]', dry_run=False) == "new"
    assert fetch._save("meeting", rel, b'[{"t":"B"}]', dry_run=False) == "changed"
    assert (out / "MeetingPages" / rel).read_bytes() == b'[{"t":"B"}]\r\n'
    kept = list((out / "Revisions" / "MeetingPages" / "2026-12-02").glob("2026-12-02.ROMFORD.9.*.json"))
    assert len(kept) == 1 and kept[0].read_bytes() == b'[{"t":"A"}]\r\n'
