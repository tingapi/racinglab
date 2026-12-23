"""Dry run of the data-quality screens (varlab.quality, docs/DATA_QUALITY.md) on the store's canon.event and DBLab's
exchange prices, read-only (TEMP tables only): flag counts per rule and year, what each action touches, and the
market rules per point. Writes outputs/reports/quality/counts.csv and market.csv.
  python tools/quality/report.py"""
import sys
import time
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from varlab import config, quality as Q  # noqa: E402

OUT = ROOT / "outputs" / "reports" / "quality"


def main():
    t0 = time.time()
    con = duckdb.connect(str(config.VARLAB_DB), read_only=True)
    con.execute(f"ATTACH '{config.SRC_DB.as_posix()}' AS src (READ_ONLY)")
    src = "canon.event_raw" if con.execute("""SELECT count(*) FROM duckdb_tables() WHERE schema_name = 'canon'
                                              AND table_name = 'event_raw'""").fetchone()[0] else "canon.event"
    Q.flags(con, src, "qa_flag", temp=True)
    OUT.mkdir(parents=True, exist_ok=True)
    d = con.execute(f"""
        SELECT f.rule, year(r.race_date) AS year, any_value(r.race_kind) FILTER (WHERE TRUE) AS k,
               count(*) FILTER (WHERE r.race_kind = 'race') AS races_rows, count(*) FILTER (WHERE r.race_kind = 'trial') AS trial_rows
        FROM qa_flag f JOIN (SELECT DISTINCT race_id, race_date, race_kind FROM {src}) r USING (race_id)
        GROUP BY 1, 2 ORDER BY 1, 2""").df()
    piv = d.pivot_table(index="rule", columns="year", values="races_rows", aggfunc="sum", fill_value=0)
    tri = d.groupby("rule")[["races_rows", "trial_rows"]].sum()
    tot = con.execute(f"""SELECT count(*) FILTER (WHERE race_kind = 'race'), count(*) FILTER (WHERE race_kind = 'trial')
                          FROM {src} WHERE entry_status IN {Q.TOOK_PART}""").fetchone()
    print(f"runs that took part: races {tot[0]:,}, trials {tot[1]:,}  (flag rows: run rules per run, race rules per race)")
    print(tri.assign(desc=[Q.RULES[r][2][:70] for r in tri.index]).to_string())
    print("\nrace rows per year:\n" + piv.to_string())
    d.to_csv(OUT / "counts.csv", index=False)
    # what the screened table changes, races in 2017-2019 (the benchmark years)
    con.execute(f"CREATE TEMP TABLE scr AS {Q.screened_sql(src, 'qa_flag')}")
    print("\n2017-2019 races, runs that took part:")
    print(con.execute(f"""SELECT count(*) AS runs, count(*) FILTER (WHERE qa_time = 'invalid') AS times_invalid,
               count(*) FILTER (WHERE race_status = 'qa_excluded') AS race_excluded,
               count(*) FILTER (WHERE weight_kg IS NULL) AS weight_null, count(*) FILTER (WHERE born_month IS NULL) AS born_null,
               count(*) FILTER (WHERE distance_m IS NULL) AS dist_null
        FROM scr WHERE race_kind = 'race' AND entry_status IN {Q.TOOK_PART}
          AND race_date BETWEEN DATE '2017-01-01' AND DATE '2019-12-31'""").df().to_string(index=False))
    Q.market_screen(con, price="src.model.bf_price", out="qa_market", temp=True)
    m = con.execute("""SELECT exchange, market, point, count(*) AS snapshots, count(*) FILTER (WHERE fail = 'M1') AS m1,
                              count(*) FILTER (WHERE fail = 'M2') AS m2
                       FROM qa_market GROUP BY ALL ORDER BY 1, 2, 3""").df()
    m.to_csv(OUT / "market.csv", index=False)
    print("\nmarket snapshots failing (M1 book 2% per runner, M2 price sanity):\n" + m.to_string(index=False))
    print(con.execute("""SELECT year(race_date) AS year, count(*) AS bf_win_m060, count(*) FILTER (WHERE fail IS NOT NULL) AS fail
                         FROM qa_market JOIN (SELECT DISTINCT race_id, race_date FROM src.model.bf_price) USING (race_id)
                         WHERE exchange = 'BF' AND market = 'WIN' AND point = 'm060' GROUP BY 1 ORDER BY 1""").df().to_string(index=False))
    print(f"done in {time.time() - t0:,.0f}s")


if __name__ == "__main__":
    main()
