"""DBLab -> the legacy code's stage-1 input (V3 step 5b; docs/MAPPING.md, mapping/inputs.csv).

`DBLabReader.update_cell(start, end)` returns the runs of races dated start..end in the raw update-cell shape the copied
code post-processes (`varlablegacy.legacy.families.inputs.UpdateCellSource`): `meetingDate` (timestamp), the date
column `me_race_date` (Excel serial; post-processing turns it into the date id), then one float column per input
under the code's own names. Every value comes from DBLab's `model.*` views (read only), the mapping files in
`mapping/`, and `varlablegacy.market` for prices.

Row set (MAPPING section 2): race_kind 'race', race status 'resulted', run status ran / dnf / disqualified.
Prices: `price_lead=None` gives the 'off' point (legacy's), usable only as past-race data; `price_lead=L` gives each
race's own snapshot at decision lead L. The build takes current-race price variables from an L pass and everything
else from an 'off' pass (DECISIONS 2026-12-14, gate V3a 1(a)).
"""
import re
from datetime import date

import numpy as np
import pandas as pd

from . import config, market, quality

EXCEL_EPOCH = "DATE '1899-12-30'"
FLAGS = ("ru_com_mid", "ru_com_rai", "ru_com_lam", "ru_com_wid", "ru_com_clr", "ru_com_tbl", "ru_com_tvn",
         "ru_com_stp", "ru_com_stn", "ru_com_atp", "ru_com_atn", "ru_com_fip")
# mapping/comment_*.{parquet,csv} use the readable names (cmt_*); the code uses the legacy grammar names (ru_com_*)
FLAG_SOURCE = {"ru_com_mid": "cmt_middle", "ru_com_rai": "cmt_rails", "ru_com_lam": "cmt_lame", "ru_com_wid": "cmt_wide",
               "ru_com_clr": "cmt_clear_run", "ru_com_tbl": "cmt_trouble_negative",
               "ru_com_tvn": "cmt_trouble_very_negative", "ru_com_stp": "cmt_start_positive",
               "ru_com_stn": "cmt_start_negative", "ru_com_atp": "cmt_attributes_positive",
               "ru_com_atn": "cmt_attributes_negative", "ru_com_fip": "cmt_finish_positive"}

# Data-quality screens (VarLab's rules, forked in varlablegacy.quality; store 0.2, the human 2026-12-23): each rule's
# action on the legacy inputs. A blanked canonical field blanks its input; 'times' (the run's times are not credible)
# blanks both the finish time and the sectional, the place stays; 'race' drops the race (Q6: legacy has no "target
# but not history" row, and already drops races of under 2 runners); 'flag' and fields legacy does not read: nothing.
SCREEN_INPUTS = {"weight_kg": ["r.weight_kg"], "distance_m": ["x.distance_m"], "born_month": ["r.dog_born_month"],
                 "early_time_s": ["r.sectional"], "finish_time_s": ["r.run_time"],
                 "times": ["r.run_time", "r.sectional"], "going_value": [], "race": [], "flag": []}


def _rules_blanking(col):
    return sorted(r for r, (_, act, _) in quality.RULES.items() if col in SCREEN_INPUTS[act])


def _screened(col):
    """SQL: the DBLab column `col` with the screened value (NULL where a rule blanks it), from vll_qa's rule list."""
    rules = _rules_blanking(col)
    return f"CASE WHEN list_has_any(q.q, {rules!r}) THEN NULL ELSE {col} END" if rules else col


EXCLUDED_RACES = sorted(r for r, (_, act, _) in quality.RULES.items() if act == "race")

ROWS_SQL = f"""
SELECT r.race_date::TIMESTAMP AS meetingDate,
       date_diff('day', {EXCEL_EPOCH}, r.race_date)::DOUBLE AS me_race_date,
       i.run_id::DOUBLE AS ru_run_id,
       r.track_id::DOUBLE AS tr_track_id,
       r.race_id::DOUBLE AS ra_race_id,
       {_screened("x.distance_m")}::DOUBLE AS ra_distance_m,
       x.prize_total_stated::DOUBLE AS ra_prize_total_stated,
       g.grade_group::DOUBLE AS ra_grade_group,
       r.trainer_id::DOUBLE AS tn_trainer_id,
       r.trap::DOUBLE AS ru_trap,
       {_screened("r.weight_kg")}::DOUBLE AS ru_weight_kg,
       r.dog_id::DOUBLE AS rn_dog_id,
       date_diff('day', {EXCEL_EPOCH}, {_screened("r.dog_born_month")})::DOUBLE AS ru_dog_born_month_id,
       r.sire_id::DOUBLE AS si_sire_id,
       r.dam_id::DOUBLE AS dm_dam_id,
       r.owner_group_id::DOUBLE AS ow_owner_group_id,
       {_screened("r.sectional")}::DOUBLE AS ru_sectional,
       r.position::DOUBLE AS ru_position,
       {_screened("r.run_time")}::DOUBLE AS ru_run_time,
       upper(r.comment_raw) AS _comment
FROM src.model.run r
JOIN src.model.race x USING (race_id)
JOIN vll_run_id i ON i.race_id = r.race_id AND i.dog_id = r.dog_id
LEFT JOIN vll_grade_group g ON g.class_raw = x.class_raw
LEFT JOIN vll_qa q ON q.race_id = r.race_id AND q.dog_id = r.dog_id
WHERE r.race_date BETWEEN ? AND ?
  AND r.race_kind = 'race' AND x.status = 'resulted' AND r.status IN ('ran', 'dnf', 'disqualified')
ORDER BY i.run_id
"""

# Run id (the legacy run id only orders a dog's runs): every run of the row set, numbered in event order.
RUN_ID_SQL = f"""
CREATE OR REPLACE TEMP TABLE vll_run_id AS
SELECT r.race_id, r.dog_id,
       row_number() OVER (ORDER BY r.race_date, x.off_datetime_utc NULLS LAST, x.race_no, r.race_id, r.trap,
                                   r.dog_id) AS run_id
FROM src.model.run r JOIN src.model.race x USING (race_id)
WHERE r.race_kind = 'race' AND x.status = 'resulted' AND r.status IN ('ran', 'dnf', 'disqualified')
  AND r.race_id NOT IN (SELECT race_id FROM vll_qa_race WHERE list_has_any(q, {EXCLUDED_RACES!r}))
"""

# vll_qa: per DBLab run (race_id, dog_id) the rules that hit it, its own and its race's; from qa.flag (built by
# build-canon, varlablegacy.quality.screen). Without qa.flag (synthetic tests, screen=False): no rule hits.
QA_SQL = """
CREATE OR REPLACE TEMP TABLE vll_qa_race AS
SELECT race_id, list(rule) AS q FROM {flags} WHERE runner_id IS NULL GROUP BY 1;
CREATE OR REPLACE TEMP TABLE vll_qa AS
WITH fr AS (SELECT race_id, runner_id AS dog_id, list(rule) AS q FROM {flags} WHERE runner_id IS NOT NULL GROUP BY 1, 2),
     k AS (SELECT race_id, dog_id FROM fr UNION SELECT r.race_id, r.dog_id FROM src.model.run r
           JOIN vll_qa_race USING (race_id))
SELECT k.race_id, k.dog_id, coalesce(fr.q, []::VARCHAR[]) || coalesce(c.q, []::VARCHAR[]) AS q
FROM k LEFT JOIN fr USING (race_id, dog_id) LEFT JOIN vll_qa_race c USING (race_id);
"""
EMPTY_FLAGS = "(SELECT NULL::BIGINT AS race_id, NULL::BIGINT AS runner_id, NULL::VARCHAR AS rule WHERE FALSE)"


def has_flags(con):
    return con.execute("""SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'qa' AND table_name = 'flag'
                          AND database_name = current_database()""").fetchone()[0] > 0


def _token(piece):
    return re.sub(r"\d+/\d+|\d+", "", piece).strip()


class DBLabReader:
    """`varlablegacy.legacy.adapters.input_reader.InputReader` over DBLab (connection with DBLab attached as `src`)."""

    def __init__(self, con, price_lead=None, mapping_dir=None, screen=None):
        """screen: True = qa.flag is required (the build), False = no screens, None = use qa.flag if it exists."""
        self.con, self.price_lead = con, price_lead
        d = mapping_dir or config.MAPPING_DIR
        flags = has_flags(con)
        if screen and not flags:
            raise RuntimeError("qa.flag is missing: run build-canon first (it screens canon.event)")
        con.execute(QA_SQL.format(flags="qa.flag" if flags and screen is not False else EMPTY_FLAGS))
        con.execute(RUN_ID_SQL)
        con.execute(f"""CREATE OR REPLACE TEMP TABLE vll_grade_group AS
                        SELECT class_raw, grade_group FROM read_csv('{(d / 'grade_groups.csv').as_posix()}', header=true,
                        columns={{'class_raw': 'VARCHAR', 'grade_group': 'INTEGER', 'races': 'BIGINT',
                                  'first': 'VARCHAR', 'last': 'VARCHAR'}}) WHERE class_raw IS NOT NULL""")
        look = pd.read_parquet(d / "comment_flags.parquet")
        self.lookup = look.set_index("comment")[[FLAG_SOURCE[f] for f in FLAGS]]
        self.lookup.columns = list(FLAGS)
        tok = pd.read_csv(d / "comment_tokens.csv", keep_default_na=False)
        self.tokens = tok.set_index("token")[[FLAG_SOURCE[f] for f in FLAGS]].astype(bool)
        self.tokens.columns = list(FLAGS)

    def comment_flags(self, comments: pd.Series) -> pd.DataFrame:
        """12 flags per comment: the legacy lookup, else the token rule (OR over known comma pieces); no comment -> 0."""
        out = pd.DataFrame(0.0, index=comments.index, columns=list(FLAGS))
        has = comments.notna()
        hit = has & comments.isin(self.lookup.index)
        if hit.any():
            out.loc[hit, list(FLAGS)] = self.lookup.loc[comments[hit]].to_numpy(dtype=float)
        miss = has & ~hit
        for c in comments[miss].unique():
            toks = [t for t in (_token(p) for p in c.split(",")) if t in self.tokens.index]
            if toks:
                out.loc[miss & (comments == c), list(FLAGS)] = self.tokens.loc[toks].any().to_numpy(dtype=float)
        return out

    def update_cell(self, start: date, end: date) -> pd.DataFrame:
        df = self.con.execute(ROWS_SQL, [start, end]).df()
        flags = self.comment_flags(df.pop("_comment"))
        prices = market.legacy_prices(self.con, start, end, self.price_lead)
        key = pd.DataFrame({"race_id": df.ra_race_id.astype("int64"), "dog_id": df.rn_dog_id.astype("int64")})
        prices = key.merge(prices, on=["race_id", "dog_id"], how="left").drop(columns=["race_id", "dog_id"])
        df = pd.concat([df, flags, prices.set_index(df.index)], axis=1)
        cols = [c for c in df.columns if c not in ("meetingDate",)]
        df[cols[1:]] = df[cols[1:]].astype(np.float64)   # the update-cell table holds doubles (V173 casts later)
        if df.empty:
            # a month without racing (April 2020): legacy's MySQL reader gave an empty cursor, i.e. object columns,
            # which the code's empty-month path casts to float32 (a datetime64 column cannot be)
            return df.astype(object)
        return df
