"""Match legacy update-cell rows (a probed month) to DBLab runs: date + race time (HHMM) + trap, then track.

A mapping check only (V3), never a value comparison of variables. Writes outputs/mapping/matched_<yyyymm>.parquet:
legacy raw columns (prefix L_) next to DBLab model.run / model.race columns (prefix D_), one row per matched run.

    python tools/mapping/match.py 2019-06
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

OUT = Path(__file__).resolve().parents[2] / "outputs" / "mapping"
SRC_DB = r"E:/Claude/RacingLab/DBLab/data/gbgb.duckdb"


def dblab_month(y, m):
    con = duckdb.connect(SRC_DB, read_only=True)
    try:
        return con.execute(f"""
            SELECT r.*, x.* EXCLUDE (race_id, meeting_id, race_date, track_id, race_kind, status, file_id),
                   x.status AS race_status_db
            FROM model.run r JOIN model.race x USING (race_id)
            WHERE year(r.race_date) = {y} AND month(r.race_date) = {m}""").df()
    finally:
        con.close()


def main(ym):
    y, m = map(int, ym.split("-"))
    leg = pd.read_parquet(OUT / f"month_{y}{m:02d}.parquet")
    extra = OUT / f"run_extra_{y}{m:02d}.parquet"
    if extra.exists():
        leg = leg.merge(pd.read_parquet(extra), on="ru_csr_runid", how="left", validate="1:1")
    leg = leg.add_prefix("L_")
    leg["k_date"] = pd.to_datetime(leg.L_meetingDate).dt.date
    leg["k_time"] = leg.L_ra_racenumber.astype("int64")
    leg["k_trap"] = leg.L_ru_startingtrap.astype("int64")
    db = dblab_month(y, m).add_prefix("D_")
    db = db[db.D_race_kind == "race"]
    db["k_date"] = db.D_race_date.dt.date if hasattr(db.D_race_date, "dt") else db.D_race_date
    db["k_time"] = db.D_racetime_number.astype("Int64")
    db["k_trap"] = db.D_trap.astype("Int64")
    keys = ["k_date", "k_time", "k_trap"]
    first = leg.merge(db[keys + ["D_track_id"]], on=keys, how="inner")
    tmap = (first.groupby(["L_tr_csr_trackid", "D_track_id"]).size().reset_index(name="n")
            .sort_values("n", ascending=False).drop_duplicates("L_tr_csr_trackid"))
    leg = leg.merge(tmap[["L_tr_csr_trackid", "D_track_id"]], on="L_tr_csr_trackid", how="left")
    both = leg.merge(db, on=keys + ["D_track_id"], how="inner")
    dup = both.duplicated(["L_ru_csr_runid"], keep=False).sum()
    print(f"{ym}: legacy {len(leg):,}, DBLab race runs {len(db):,}, matched {len(both):,} "
          f"({len(both) / len(leg):.2%} of legacy), duplicate matches {dup}")
    print("track map (csr id -> DBLab track_id):", dict(zip(tmap.L_tr_csr_trackid.astype(int), tmap.D_track_id)))
    both.to_parquet(OUT / f"matched_{y}{m:02d}.parquet")


if __name__ == "__main__":
    main(sys.argv[1])
