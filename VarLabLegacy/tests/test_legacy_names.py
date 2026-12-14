"""Gate V3b: the code reads DBLab only and refers to DBLab names only (docs/MAPPING.md, mapping/inputs.csv).

- No legacy MySQL source column name and no pre-rename input name appears in src/ (code, SQL, config CSVs).
- Nothing in src/ imports a MySQL driver or refers to the credentials folder.
"""
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _files():
    return [p for p in SRC.rglob("*") if p.suffix in (".py", ".csv", ".sql") and "__pycache__" not in p.parts]


def test_no_legacy_input_names_in_src():
    m = pd.read_csv(ROOT / "mapping" / "inputs.csv")
    m = m[m["class"] != "computed"]
    ren = json.loads((ROOT / "mapping" / "rename.json").read_text(encoding="utf-8"))
    new_of = dict(ren) | {s: n for s, n in zip(m.legacy_source, m.name_in_code)}
    old = {o: n for o, n in new_of.items() if o != n}      # code names that equal their source (ru_com_*) are fine
    pat = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(map(re.escape, sorted(old, key=len, reverse=True))) + r")(?![A-Za-z0-9])")
    hits = []
    for p in _files():
        t = p.read_text(encoding="utf-8")
        for mt in pat.finditer(t):
            if not t.startswith(old[mt.group(1)], mt.start()):   # 'ra_distance' inside 'ra_distance_m' is the new name
                hits.append(f"{p.relative_to(ROOT)}: {mt.group(1)}")
    assert hits == [], hits[:20]


def test_no_mysql_or_credentials_in_src():
    pat = re.compile(r"^\s*(import|from)\s+(mysql|pymysql|sqlalchemy|MySQLdb)\b|mysql\.connector|connect\(.*password"
                     r"|Claude[\\/]+Creds|local_db\.json|NEWCALC_DB_CREDS", re.I | re.M)
    hits = [f"{p.relative_to(ROOT)}: {m.group(0).strip()}" for p in _files() if p.suffix == ".py"
            for m in pat.finditer(p.read_text(encoding="utf-8"))]
    assert hits == [], hits
