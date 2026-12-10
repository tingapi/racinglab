"""LiveData JSON parsing (gbgb.load_livedata), including the field allowlist."""
import datetime as dt
import io
import json
import zipfile

import pytest

from gbgb import config, load_livedata as ld


def make_loop(loop, secs, valid=True, inplay=False, with_bd=False, utc_s=0):
    """A synthetic loop file. Includes non-allowlisted fields (trainer, form) that must never surface."""
    t = (dt.datetime(2024, 6, 1, 14, 54) + dt.timedelta(seconds=utc_s)).isoformat() + ".1234567+01:00"
    runs = []
    for trap in (1, 2):
        prices = []
        for mk in ("WIN", "PLACE"):
            for side in ("BACK", "LAY"):
                for lvl in (0, 1):
                    prices.append(dict(ex_exchange="EXCHBF", ex_pricetype=mk, ex_side=side, ex_marketposition=lvl,
                                       ex_price=round(3 + trap + secs / 100 + lvl / 10 + (side == "LAY") * 0.2, 2),
                                       ex_volume=10.0 * trap, ex_requestdate=t, ru_csr_runid=-32767))
        if with_bd:
            prices.append(dict(ex_exchange="EXCHBD", ex_pricetype="Win", ex_side="BACK", ex_marketposition=2,
                               ex_price=4.4, ex_volume=1.5))
        prices.append(dict(ex_exchange="EXCHBF", ex_pricetype="WIN", ex_side="BACK", ex_marketposition=0,
                           ex_price=-32767, ex_volume=-5) if trap == 2 and secs < -100 else {})
        runs.append(dict(ru_startingtrap=trap, rn_csr_runnerid=100 + trap, rn_runnername=f"DOG {trap}",
                         tn_trainername="SECRET TRAINER", ru_rn_comment="SECRET FORM", t_runnerexchangeprice=prices))
    re_ = [dict(re_exchange="EXCHBF", re_pricetype=mk, re_invalidflag=0 if valid else 1, re_isinplay=int(inplay),
                re_totalmatched=1000.0 + loop, re_requestdate=t, re_marketofftime="1900-01-01T00:00:00")
           for mk in ("WIN", "PLACE", "EXACTA")]
    if with_bd:
        re_.append(dict(re_exchange="EXCHBD", re_pricetype="Win", re_invalidflag=-32767, re_isinplay=-32767,
                        re_totalmatched=50.0, re_requestdate="1900-01-01T00:00:00"))
    ee = [dict(ee_exchange="EXCHBF", ee_pricetype="EXACTA", ee_side=s, ee_marketposition=0, ee_price=12.0,
               ee_volume=2.0, ee_r1=1, ee_r2=2, ee_r3=0, ee_r4=0) for s in ("BACK", "LAY")]
    return dict(ra_csr_raceid=555, me_csr_meetingid=77, ra_rawloopcount=loop, ra_secondstoofficialoff=secs,
                ra_uk_starttime="2024-06-01T14:54:00+01:00", ra_racenumber=9, ra_distance=480,
                tr_trackname="NEWCASTLE", ra_going="SECRET GOING", ra_racename="SECRET",
                t_run=runs, t_raceexchange=re_, t_exoticoutcomeexchange=ee)


def parse(loops, **kw):
    return ld.parse_race([ld._project(j) for j in loops], "rel", "NEWCASTLE.A.20240601.9", dt.date(2024, 6, 1), **kw)


SEQ = [(i + 1, s) for i, s in enumerate([240, 125, 118, 100, 88, 75, 61, 44, 31, 16, 2, -4, -9])]


def test_allowlist_projection_drops_everything_else():
    p = ld._project(make_loop(1, 100))
    flat = json.dumps(p)
    assert "SECRET" not in flat
    assert set(p) == set(ld.RACE_KEYS) | {"t_run", "t_raceexchange", "t_exoticoutcomeexchange"}
    assert set(p["t_run"][0]) == set(ld.RUN_KEYS) | {"t_runnerexchangeprice"}
    assert "ex_requestdate" not in p["t_run"][0]["t_runnerexchangeprice"][0]


def test_snapshots_off_and_points():
    loops = [make_loop(n, s, valid=(s > -9)) for n, s in SEQ]
    race, runners, markets, prices, exacta = parse(loops)
    assert race["off_secs"] == -4 and race["off_basis"] == "suspended" and race["n_invalid_loops"] == 1
    assert race["sched_utc"] == dt.datetime(2024, 6, 1, 13, 54) and race["sched_local"] == dt.datetime(2024, 6, 1, 14, 54)
    assert race["track_name"] == "NEWCASTLE" and race["csr_race_id"] == 555
    pts = {m["point"]: m["loop_secs"] for m in markets if m["exchange"] == "BF" and m["market"] == "WIN"}
    assert pts == {"off": -4, "sched": 2, "m015": 16, "m030": 31, "m060": 61, "m075": 75,  # m045: 61 is 16 s stale
                   "m090": 100, "m105": 118, "m120": 125}
    p = [x for x in prices if x["point"] == "m060" and x["market"] == "WIN" and x["trap"] == 1][0]
    assert p["back0"] == 4.61 and p["back1"] == 4.71 and p["lay0"] == 4.81 and p["back0_vol"] == 10.0
    assert p["back2"] is None
    assert [(r["trap"], r["dog_name"]) for r in runners] == [(1, "DOG 1"), (2, "DOG 2")]
    assert {(e["r1"], e["r2"]) for e in exacta} == {(1, 2)}
    off = [m for m in markets if m["point"] == "off" and m["market"] == "WIN"][0]
    assert off["loop_utc"] == dt.datetime(2024, 6, 1, 13, 54) + dt.timedelta(seconds=0, microseconds=123456)


def test_stale_invalid_and_inplay():
    seq = [(1, 240), (2, 200), (3, 140), (4, 50), (5, 3)]
    loops = [make_loop(n, s, valid=(n != 4), inplay=(n == 5)) for n, s in seq]
    race, _, markets, _, _ = parse(loops)
    pts = {m["point"] for m in markets if m["market"] == "WIN"}
    # m120: loop at 140 is 20 s stale -> empty; m045: loop at 50 invalid; sched: loop at 3 in play
    assert pts == {"off"}
    assert race["off_secs"] == 140 and race["off_basis"] == "suspended"


def test_log_end_duplicates_and_initial_load():
    loops = [make_loop(-32767, 350)] + [make_loop(n, s) for n, s in SEQ] + [make_loop(5, 88, utc_s=-1)]
    race, *_ = parse(loops)
    assert race["off_basis"] == "log_end" and race["off_secs"] == -9
    assert race["n_loops"] == len(SEQ) and race["n_dup_loops"] == 1


def test_betdaq_and_cleaning():
    loops = [make_loop(n, s, with_bd=True) for n, s in [(1, 30), (2, 16), (3, 1), (4, -120), (5, -130)]]
    race, _, markets, prices, _ = parse(loops)
    assert race["has_betdaq"]
    bd = [p for p in prices if p["exchange"] == "BD" and p["point"] == "sched"]
    assert bd and bd[0]["market"] == "WIN" and bd[0]["back2"] == 4.4 and bd[0]["back0"] is None
    bdm = [m for m in markets if m["exchange"] == "BD" and m["point"] == "sched"][0]
    assert bdm["valid"] is None and bdm["matched"] == 50.0
    off = [p for p in prices if p["point"] == "off" and p["exchange"] == "BF" and p["market"] == "WIN" and p["trap"] == 2][0]
    assert off["back0"] is None and off["back0_vol"] is None        # -32767 / negative volume cleaned


def test_iso():
    assert ld._iso("2017-06-01T18:56:07.4093114+01:00") == (dt.datetime(2017, 6, 1, 18, 56, 7, 409311),
                                                            dt.datetime(2017, 6, 1, 17, 56, 7, 409311))
    assert ld._iso("2026-12-05T12:59:00+00:00")[1] == dt.datetime(2026, 12, 5, 12, 59)
    assert ld._iso("1900-01-01T00:00:00") == (None, None)


def test_day_from_zip_named_rar(tmp_path):
    p = tmp_path / "20240601.rar"
    with zipfile.ZipFile(p, "w") as z:
        for n, s in SEQ:
            z.writestr(f"RaceLoops/NEWCASTLE.A.20240601.9/NEWCASTLE.A.20240601.9_loop{n}.json", json.dumps(make_loop(n, s)))
        z.writestr("RaceLoops/NEWCASTLE.A.20240601.9/NEWCASTLE.A.20240601.9_loop99.json", "{broken")
        z.writestr("InitialLoads/1-2/NEWCASTLE.A.1.json", "{}")
    rel, fmt, n_files, n_bad, (races, *_), err = ld._parse_day((str(p), "x", dt.date(2024, 6, 1)))
    assert err is None and fmt == "zip" and n_files == len(SEQ) + 1 and n_bad == 1 and len(races) == 1


def test_scan_picks_copy_with_more_races(tmp_path, monkeypatch):
    arch = tmp_path / "0. Archive"
    arch.mkdir()
    (arch / "20240601.rar").write_bytes(b"not an archive")
    with zipfile.ZipFile(arch / "20240601 (20240901).rar", "w") as z:
        z.writestr("RaceLoops/A.A.1.1/A_loop1.json", "{}")
    with zipfile.ZipFile(arch / "20240602.rar", "w") as z:
        z.writestr("RaceLoops/A.A.1.1/A_loop1.json", "{}")
    out = ld.scan(root=tmp_path)
    assert [(o[1], o[5]) for o in out] == [("0. Archive/20240601 (20240901).rar", "alternate"),
                                           ("0. Archive/20240602.rar", "archive")]


def test_stream_rar_splits_objects(monkeypatch):
    """unrar p output: loop files back to back, BOMs, one broken file; nothing written to disk."""
    docs = [make_loop(n, s) for n, s in SEQ[:4]]
    bom = bytes([0xEF, 0xBB, 0xBF])
    blob = b"".join(bom + json.dumps(d).encode() + bytes([13, 10]) for d in docs[:2])
    blob += b'{"ra_csr_raceid": 1, "broken'
    blob += b"".join(bom + json.dumps(d).encode() for d in docs[2:])

    class FakePopen:
        def __init__(self, args, **kw):
            assert args[1] == "p" and "-x*InitialLoads*" in args
            self.stdout = io.BytesIO(blob)

        def kill(self):
            pass

        def wait(self):
            pass

    monkeypatch.setattr(ld.subprocess, "Popen", FakePopen)
    out = list(ld._stream_rar("x.rar", chunk=97))          # tiny chunks: objects cut at chunk edges
    good = [d for _, bad, d in out if not bad]
    assert [d["ra_rawloopcount"] for d in good] == [1, 2, 3, 4]
    assert sum(bad for _, bad, _ in out) >= 1
    assert "SECRET" not in json.dumps(good)
