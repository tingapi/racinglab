"""Writes mapping/inputs.csv (documentation, not read at run time) from outputs/mapping/inputs_used.csv + the rules
found in V3 (docs/MAPPING.md). One row per stage-1 column at least one of the 818 UK variables needs."""
import csv
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
EX = "model.bf_price / model.bf_market via varlablegacy.market"
CHK = "2019-06, 29,595 matched resulted race runs"
# legacy stage-1 name -> (dblab source or derivation, class, proposed name in code, check, notes)
M = {
    "me_local_meetingdateid": ("model.run.race_date as Excel serial (days since 1899-12-30)", "derived", "race_date_id", f"{CHK}: equal 100%", "legacy V034 date id; kept numeric as the kernels expect"),
    "ra_csr_raceid": ("model.run.race_id", "direct", "race_id", f"{CHK}: 1:1 except 1 legacy id", "group key only"),
    "ru_startingtrap": ("model.run.trap", "direct", "trap", f"{CHK}: equal 100%", ""),
    "rn_csr_runnerid": ("model.run.dog_id", "direct", "dog_id", f"{CHK}: 9,289 ids, 6 not 1:1", "DBLab merges re-issued dogIds (DATA_NOTES D1)"),
    "ra_distance": ("model.race.distance_m", "direct", "distance_m", f"{CHK}: equal 100%", ""),
    "tr_csr_trackid": ("model.run.track_id", "direct", "track_id", "21 tracks, 1:1", "group key only"),
    "ru_finishingposition": ("model.run.position", "direct", "position", f"{CHK}: equal 100% incl. disqualified / dnf", ""),
    "ru_secondstofinish": ("model.run.run_time", "direct", "run_time", f"{CHK}: equal 100% (null 1.4% both)", ""),
    "ra_grade": ("lookup of model.race.class_raw -> legacy grade group (mapping/grade_groups.csv)", "derived", "grade_group", "class_raw = legacy ra_racegrade 100%; 95 grades, each one group", "grades without a group (OR2, D6, HD1, ...) and unseen grades -> NULL, as legacy"),
    "tn_csr_trainerid": ("model.run.trainer_id", "direct", "trainer_id", f"{CHK}: DBLab finer (19 legacy ids split)", "race-day trainer (DATA_NOTES S6)"),
    "ru_awaytime": ("model.run.sectional", "direct", "sectional", f"{CHK}: equal 100% (null 19.2% both)", "DATA_NOTES F3"),
    "ra_cou_ru_startingtrap": ("computed by the copied batch-row step (starters per race)", "computed", "(code name)", "", "not an input"),
    "ra_numplacespaid": ("computed by the copied batch-row step (places paid)", "computed", "(code name)", "", "not an input"),
    "dm_csr_damid": ("model.run.dam_id", "direct", "dam_id", f"{CHK}: near 1:1 (DBLab merges 94)", "DATA_NOTES D3"),
    "si_csr_sireid": ("model.run.sire_id", "direct", "sire_id", f"{CHK}: near 1:1 (DBLab merges 37)", "DATA_NOTES D3"),
    "ra_total_prizemoney": ("model.race.prize_total_stated", "direct", "prize_total_stated", f"{CHK}: equal 100% (prize_total_calc 95.9%)", ""),
    "ow_csr_ownerid": ("model.run.owner_group_id", "direct", "owner_group_id", f"{CHK}: DBLab finer (400 legacy ids split)", "group key only"),
    "ru_runnerweight": ("model.run.weight_kg", "direct", "weight_kg", f"{CHK}: equal 100%", ""),
    "ru_csr_runid": ("dense rank of (event order, race_id, trap) over model.run", "derived", "run_id", "", "legacy id orders a dog's runs (days-since, last run); any increasing id in run order works"),
    "ru_runnerdob": ("model.run.dog_born_month as Excel serial", "derived", "dog_born_month_id", f"{CHK}: same month 99.97%", "legacy dob is also the 1st of the month"),
}
FLAGS = {"ru_com_tvn": "trouble_very_negative", "ru_com_tbl": "trouble_negative", "ru_com_lam": "lame",
         "ru_com_stn": "start_negative", "ru_com_atp": "attributes_positive", "ru_com_mid": "middle",
         "ru_com_fip": "finish_positive", "ru_com_rai": "rails", "ru_com_clr": "clear_run",
         "ru_com_stp": "start_positive", "ru_com_wid": "wide", "ru_com_atn": "attributes_negative"}
for c, f in FLAGS.items():
    M[c] = (f"flag from upper(model.run.comment_raw): legacy comment lookup, else token rule (docs/MAPPING.md)",
            "derived", f"cmt_{f}", "lookup covers 99.86% of DBLab race-run comments; flags = f(comment) for 99.999% of legacy runs",
            "no comment -> 0, as legacy")
PRICE = {"ra_exc_one_inc_liv_win_pool": ("bf_market WIN matched", "bf_win_matched"),
         "ru_exc_one_inc_liv_win_bac_pri_0": ("bf_price WIN back0", "bf_win_back0"),
         "ru_exc_one_inc_liv_win_lay_pri_0": ("bf_price WIN lay0", "bf_win_lay0"),
         "ru_exc_one_inc_liv_win_bac_vol_0": ("bf_price WIN back0_vol", "bf_win_back0_vol"),
         "ru_exc_one_inc_liv_win_lay_vol_0": ("bf_price WIN lay0_vol", "bf_win_lay0_vol"),
         "ra_exc_one_inc_liv_pla_pool": ("bf_market PLACE matched", "bf_place_matched"),
         "ru_exc_one_inc_liv_pla_bac_pri_0": ("bf_price PLACE back0", "bf_place_back0"),
         "ru_exc_one_inc_liv_pla_lay_pri_0": ("bf_price PLACE lay0", "bf_place_lay0")}
for c, (src, name) in PRICE.items():
    M[c] = (f"{src} (exchange BF) at the point decided at gate V3a; {EX}", "exchange", name,
            "legacy = DBLab 'off' point (back0 equal 99.6%, 2019-06)", "not allowed for the current race at 'off' (as-at rule): see docs/MAPPING.md")

used = pd.read_csv(ROOT / "outputs/mapping/inputs_used.csv")
used = used[used.n_variables > 0]
missing = set(used.column) - set(M)
assert not missing, missing
rows = [{"legacy_column": r.column, "legacy_source": r.raw_name, "n_variables": int(r.n_variables),
         "dblab": M[r.column][0], "class": M[r.column][1], "name_in_code": M[r.column][2],
         "check": M[r.column][3], "notes": M[r.column][4]} for r in used.itertuples()]
out = ROOT / "mapping/inputs.csv"
with open(out, "w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
print(len(rows), "rows ->", out)
print(pd.DataFrame(rows)["class"].value_counts().to_dict())
