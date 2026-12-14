"""V3 step 5a: rename the 18 legacy input names in the copied code to DBLab names inside the code's grammar
(DECISIONS 2026-12-14). Whole-name matches only (no letter or digit on either side; `_` allowed, so names built
from inputs follow, e.g. `..._by_ra_total_prizemoney`). `adapters/db.py` (MySQL SQL, removed next) is left out.
Updates the config checksums the loader verifies. Writes mapping/rename.json and the name_in_code column of
mapping/inputs.csv.
"""
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "src" / "varlablegacy" / "legacy"
REN = {"me_local_meetingdateid": "me_race_date_id", "ra_csr_raceid": "ra_race_id", "ru_startingtrap": "ru_trap",
       "rn_csr_runnerid": "rn_dog_id", "ra_distance": "ra_distance_m", "tr_csr_trackid": "tr_track_id",
       "ru_finishingposition": "ru_position", "ru_secondstofinish": "ru_run_time", "ra_grade": "ra_grade_group",
       "tn_csr_trainerid": "tn_trainer_id", "ru_awaytime": "ru_sectional", "dm_csr_damid": "dm_dam_id",
       "si_csr_sireid": "si_sire_id", "ow_csr_ownerid": "ow_owner_group_id",
       "ra_total_prizemoney": "ra_prize_total_stated", "ru_runnerweight": "ru_weight_kg", "ru_csr_runid": "ru_run_id",
       "ru_runnerdob": "ru_dog_born_month_id", "me_local_meetingdate": "me_race_date"}
PAT = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, sorted(REN, key=len, reverse=True))) + r")(?![A-Za-z0-9])")


def main():
    files = [p for p in PKG.rglob("*") if p.suffix in (".py", ".csv") and p.name != "db.py"
             and "__pycache__" not in p.parts]
    counts = {}
    for p in files:
        t = p.read_bytes().decode("utf-8")
        # idempotent: skip a match that already reads as its new name (ra_distance inside ra_distance_m)
        new, n = PAT.subn(lambda m: m.group(1) if m.string.startswith(REN[m.group(1)], m.start()) else REN[m.group(1)], t)
        n = sum(1 for m in PAT.finditer(t) if not t.startswith(REN[m.group(1)], m.start()))
        if new != t:
            with open(p, "w", encoding="utf-8", newline="") as fh:
                fh.write(new)
            counts[str(p.relative_to(PKG))] = n
    consts = PKG / "constants.py"
    t = consts.read_bytes().decode("utf-8")
    for name, key in [("MetricList.csv", None), ("MasterVariableLists/UKGreyhoundRacing.csv", "UKGreyhoundRacing")]:
        sha = hashlib.sha256((PKG / "config" / name).read_bytes()).hexdigest()
        if key is None:
            t, n = re.subn(r'(METRIC_LIST_SHA256: str = ")[0-9a-f]{64}(")', rf"\g<1>{sha}\g<2>", t)
        else:
            t, n = re.subn(rf'("{key}": ")[0-9a-f]{{64}}(")', rf"\g<1>{sha}\g<2>", t)
        assert n == 1, name
    with open(consts, "w", encoding="utf-8", newline="") as fh:
        fh.write(t)
    with open(ROOT / "mapping" / "rename.json", "w", encoding="utf-8", newline="") as fh:
        json.dump(REN, fh, indent=2)
        fh.write("\n")
    path = ROOT / "mapping" / "inputs.csv"
    rows = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
    for r in rows:
        r["name_in_code"] = REN.get(r["legacy_column"], r["legacy_column"] if r["class"] != "computed" else "(code name)")
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"{sum(counts.values())} replacements in {len(counts)} files:", counts)


if __name__ == "__main__":
    main()
