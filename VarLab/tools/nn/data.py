"""Data for the neural feature generator (tools/nn): every declared race entry 2015-2019 (the field = the declared
entries), with only earlier days' runs (race_date < D) and the race card. Today's weight and result are never inputs.
  short memory  the last NLAG runs (races and trials who took part, meas.feat), RUNF features each, by an ASOF join
  long memory   EMAs of EMAV over the dog's whole career at run and day half-lives (numba, earlier days only), plus
                counts and days since the first and last run
  GRU variant   the last LONGL runs (GRUF features each, oldest first, left-padded) for a GRU long memory in place of
                the EMAs (`--gru`: glags.npy); the same earlier-days rule (the ASOF join on race_date < D)
  card          trap, field size, distance; ids: dog, trainer, track
  outcomes      win share (dead heats shared), top half, bottom two (tools/place shares), led at the first bend
Arrays per build in outputs/reports/nn/data/. The builder reads `events` / `runs` table names so the as-at harness
can feed it blanked inputs.
  python tools/nn/data.py [--gru]"""
import argparse
import importlib.util
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from numba import njit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DB = ROOT / "outputs" / "varlab.duckdb"
OUTD = ROOT / "outputs" / "reports" / "nn" / "data"
NLAG = 8
RUNF = ["spn", "spt", "esp", "lsp", "nfp", "plc_frac", "behind", "led_early", "brk_quick", "brk_slow", "brk_missed",
        "line_pos", "tr_any", "tr_early", "tr_late", "tr_severe", "is_trial", "trap", "n_took", "ln_days", "same_trk",
        "same_dst", "dist_km", "present"]
EMAV = ["spn", "spt", "esp", "lsp", "nfp", "won", "tophalf", "tr_any", "led_early"]
HL_RUNS = (3.0, 10.0)
HL_DAYS = (60.0, 365.0)
NF = 999.0
LONGL = 64
GRUF = ["spn", "spt", "esp", "lsp", "nfp", "plc_frac", "led_early", "tr_any", "is_trial", "ln_days", "ln_gap",
        "same_dst", "present"]

_sp = importlib.util.spec_from_file_location("place_place", ROOT / "tools" / "place" / "place.py")
PL = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(PL)

HIST = """
CREATE OR REPLACE TEMP TABLE hist AS
SELECT runner_id, race_date, venue_id, distance_m,
       row_number() OVER (PARTITION BY runner_id ORDER BY race_date, event_seq, race_id) AS rn,
       CASE WHEN race_kind = 'race' THEN speed_par_net END AS spn,
       CASE WHEN race_kind = 'trial' THEN speed_par END AS spt,
       early_speed_par AS esp, late_speed_par AS lsp,
       CASE WHEN race_kind = 'race' THEN nfp END AS nfp,
       CASE WHEN race_kind = 'race' AND place IS NOT NULL THEN place::DOUBLE / greatest(n_took_part, 1) END AS plc_frac,
       CASE WHEN race_kind = 'race' THEN least(greatest(behind_s, 0), 20) END AS behind,
       led_early::DOUBLE AS led_early, break_quick::DOUBLE AS brk_quick, break_slow::DOUBLE AS brk_slow,
       break_missed::DOUBLE AS brk_missed, line_pos::DOUBLE AS line_pos, tr_any::DOUBLE AS tr_any,
       tr_early::DOUBLE AS tr_early, tr_late::DOUBLE AS tr_late, tr_severe::DOUBLE AS tr_severe,
       (race_kind = 'trial')::DOUBLE AS is_trial, start_pos::DOUBLE AS trap, n_took_part::DOUBLE AS n_took,
       CASE WHEN race_kind = 'race' THEN (place = 1)::DOUBLE END AS won,
       CASE WHEN race_kind = 'race' THEN (coalesce(place, 99) <= n_took_part / 2.0)::DOUBLE END AS tophalf
FROM {runs} WHERE entry_status IN ('ran', 'dnf', 'disqualified')"""


def _np(d, c):
    v = d[c]
    return np.asarray(v.astype(np.float64).filled(np.nan) if np.ma.isMaskedArray(v) else v, np.float64)


def targets(con, events, where):
    """Declared race entries (sorted by race, runner) with the card and the outcome keys."""
    return con.execute(f"""
        SELECT race_id, runner_id, race_date, year(race_date) AS year, venue_id, distance_m, trainer_id,
               start_pos::DOUBLE AS trap, count(*) OVER (PARTITION BY race_id)::DOUBLE AS n_decl,
               CASE WHEN entry_status = 'ran' AND finish_pos IS NOT NULL THEN finish_pos::DOUBLE ELSE {NF} END AS key,
               entry_status IN ('ran', 'dnf', 'disqualified') AS took, race_status = 'resulted' AS resulted
        FROM {events} WHERE race_kind = 'race' AND {where}
        ORDER BY race_id, runner_id""").df()


def lags(con, T):
    """(n, NLAG, len(RUNF)) earlier runs, lag 1 = the latest; and the lag runs' track ids (n, NLAG)."""
    con.register("t_df", T[["race_id", "runner_id", "race_date", "venue_id", "distance_m"]].assign(
        i=np.arange(len(T))))
    con.execute("CREATE OR REPLACE TEMP TABLE tg AS SELECT * FROM t_df")
    con.execute("""CREATE OR REPLACE TEMP TABLE tgt AS SELECT t.i, t.runner_id, t.race_date, t.venue_id, t.distance_m,
                   h.rn AS n_before FROM tg t ASOF LEFT JOIN hist h
                   ON h.runner_id = t.runner_id AND h.race_date < t.race_date""")
    cols = [c for c in RUNF if c not in ("ln_days", "same_trk", "same_dst", "dist_km", "present")]
    sel, joins = [], []
    for k in range(1, NLAG + 1):
        a = f"l{k}"
        joins.append(f"LEFT JOIN hist {a} ON {a}.runner_id = t.runner_id AND {a}.rn = t.n_before - {k - 1}")
        sel += [f"{a}.{c} AS {a}_{c}" for c in cols]
        sel += [f"ln(1 + date_diff('day', {a}.race_date, t.race_date)) AS {a}_ln_days",
                f"({a}.venue_id = t.venue_id)::DOUBLE AS {a}_same_trk",
                f"(abs({a}.distance_m - t.distance_m) <= 20)::DOUBLE AS {a}_same_dst",
                f"{a}.distance_m / 1000.0 AS {a}_dist_km", f"({a}.rn IS NOT NULL)::DOUBLE AS {a}_present",
                f"{a}.venue_id AS {a}_venue"]
    d = con.execute(f"SELECT {', '.join(sel)} FROM tgt t {' '.join(joins)} ORDER BY t.i").fetchnumpy()
    A = np.zeros((len(T), NLAG, len(RUNF)), np.float32)
    V = np.zeros((len(T), NLAG), np.int64)
    for k in range(NLAG):
        for j, c in enumerate(RUNF):
            A[:, k, j] = np.nan_to_num(_np(d, f"l{k + 1}_{c}"), nan=0.0) if c in ("present",) else _np(d, f"l{k + 1}_{c}")
        V[:, k] = np.nan_to_num(_np(d, f"l{k + 1}_venue"), nan=-1).astype(np.int64)
    return A, V


@njit(cache=True)
def _ema_kernel(dog, day, is_tgt, vals, hl_runs, hl_days, out):
    """Rows sorted by dog, day, targets first within a day. vals: (n, m) run values (NaN = missing). out per target
    row: per measure the EMA at each run half-life then each day half-life, then n_runs, n_trials, ln days since the
    first run, ln days since the last run. Only runs on EARLIER days than the target count."""
    n, m = vals.shape
    nr, nd = len(hl_runs), len(hl_days)
    S = np.zeros((m, nr + nd))
    W = np.zeros((m, nr + nd))
    ar = np.empty(nr)
    for h in range(nr):
        ar[h] = 0.5 ** (1.0 / hl_runs[h])
    cur = -1
    last_day = 0.0
    first_day = 0.0
    n_runs = 0
    n_tr = 0
    for i in range(n):
        if dog[i] != cur:
            cur = dog[i]
            S[:] = 0.0
            W[:] = 0.0
            n_runs = 0
            n_tr = 0
        if is_tgt[i] >= 0:
            t = is_tgt[i]
            for j in range(m):
                for h in range(nr + nd):
                    out[t, j * (nr + nd) + h] = S[j, h] / W[j, h] if W[j, h] > 0 else np.nan
            b = m * (nr + nd)
            out[t, b] = n_runs
            out[t, b + 1] = n_tr
            out[t, b + 2] = np.log1p(day[i] - first_day) if n_runs > 0 else np.nan
            out[t, b + 3] = np.log1p(day[i] - last_day) if n_runs > 0 else np.nan
            continue
        # a run: decay the day EMAs to this day, then add
        if n_runs > 0:
            dt = day[i] - last_day
            for h in range(nd):
                a = 0.5 ** (dt / hl_days[h])
                for j in range(m):
                    S[j, nr + h] *= a
                    W[j, nr + h] *= a
        else:
            first_day = day[i]
        for j in range(m):
            v = vals[i, j]
            if np.isnan(v):
                continue
            for h in range(nr):
                S[j, h] = S[j, h] * ar[h] + v
                W[j, h] = W[j, h] * ar[h] + 1.0
            for h in range(nd):
                S[j, nr + h] += v
                W[j, nr + h] += 1.0
        n_runs += 1
        if vals.shape[1] > 1 and not np.isnan(vals[i, 1]):
            n_tr += 1
        last_day = day[i]


def emas(con, T):
    """(n, len(EMAV) x 4 + 4) long-memory features for the targets T."""
    h = con.execute(f"SELECT runner_id, date_diff('day', DATE '2000-01-01', race_date)::DOUBLE AS day, "
                    f"{', '.join(EMAV)} FROM hist ORDER BY runner_id, rn").fetchnumpy()
    n_h, n_t = len(h["runner_id"]), len(T)
    dog = np.concatenate([np.asarray(h["runner_id"], np.int64), T["runner_id"].to_numpy(np.int64)])
    day = np.concatenate([np.asarray(h["day"], np.float64),
                          (pd.to_datetime(T["race_date"]) - pd.Timestamp("2000-01-01")).dt.days.to_numpy(np.float64)])
    tgt = np.concatenate([np.full(n_h, -1, np.int64), np.arange(n_t, dtype=np.int64)])
    vals = np.vstack([np.column_stack([_np(h, c) for c in EMAV]), np.full((n_t, len(EMAV)), np.nan)])
    order = np.lexsort((tgt < 0, day, dog))          # by dog, day, targets (tgt >= 0) before runs on the same day
    out = np.full((n_t, len(EMAV) * (len(HL_RUNS) + len(HL_DAYS)) + 4), np.nan)
    _ema_kernel(dog[order], day[order], tgt[order], vals[order], np.array(HL_RUNS), np.array(HL_DAYS), out)
    return out.astype(np.float32)


def ema_names():
    return [f"{v}_{t}" for v in EMAV for t in [f"r{int(h)}" for h in HL_RUNS] + [f"d{int(h)}" for h in HL_DAYS]] + [
        "n_runs", "n_trials", "ln_since_first", "ln_since_last"]


def glags(con, T, L=LONGL):
    """(n, L, len(GRUF)) the last L earlier runs, OLDEST first (position L-1 = the latest), left-padded with
    present = 0. Needs the hist temp table. Earlier days only: the latest run is the ASOF match on race_date < D."""
    con.register("g_df", T[["runner_id", "race_date"]].assign(i=np.arange(len(T))))
    nb = con.execute("""SELECT coalesce(h.rn, 0) AS nb FROM g_df t ASOF LEFT JOIN hist h
                        ON h.runner_id = t.runner_id AND h.race_date < t.race_date ORDER BY t.i""").fetchnumpy()
    nb = np.asarray(nb["nb"], np.int64)
    vc = [c for c in GRUF if c not in ("ln_days", "ln_gap", "same_dst", "present")]
    h = con.execute(f"SELECT runner_id, rn, date_diff('day', DATE '2000-01-01', race_date)::DOUBLE AS day, distance_m, "
                    f"{', '.join(vc)} FROM hist ORDER BY runner_id, rn").fetchnumpy()
    hdog = np.asarray(h["runner_id"], np.int64)
    hday = np.asarray(h["day"], np.float64)
    hdist = _np(h, "distance_m")
    first = np.flatnonzero(np.r_[True, hdog[1:] != hdog[:-1]])
    udog = hdog[first]
    tdog = T["runner_id"].to_numpy(np.int64)
    pos = np.searchsorted(udog, tdog)
    pos_c = np.minimum(pos, len(udog) - 1)
    has = (udog[pos_c] == tdog) & (nb > 0)
    start = np.where(has, first[pos_c], 0)
    tday = (pd.to_datetime(T["race_date"]) - pd.Timestamp("2000-01-01")).dt.days.to_numpy(np.float64)
    tdist = T["distance_m"].to_numpy(np.float64)
    G = np.full((len(T), L, len(GRUF)), np.nan, np.float32)
    G[:, :, GRUF.index("present")] = 0.0
    hv = {c: _np(h, c) for c in vc}
    for j in range(L):                     # position j holds lag k = L - j (k = 1 the latest)
        k = L - j
        ok = has & (nb >= k)
        r = start[ok] + nb[ok] - k        # hist row of lag k (rn is 1-based: row start + rn - 1)
        assert (hday[r] < tday[ok]).all(), "a lag run on or after the target day"
        for c in vc:
            G[ok, j, GRUF.index(c)] = hv[c][r]
        G[ok, j, GRUF.index("ln_days")] = np.log1p(tday[ok] - hday[r])
        prev = np.where(nb[ok] >= k + 1, r - 1, -1)
        gap = np.where(prev >= 0, hday[r] - hday[np.maximum(prev, 0)], np.nan)
        G[ok, j, GRUF.index("ln_gap")] = np.log1p(gap)
        G[ok, j, GRUF.index("same_dst")] = (np.abs(hdist[r] - tdist[ok]) <= 20).astype(np.float32)
        G[ok, j, GRUF.index("present")] = 1.0
    return G


def outcomes(con, T, runs):
    race, key = T["race_id"].to_numpy(), T["key"].to_numpy(np.float64)
    took = T["took"].fillna(False).to_numpy(bool) & T["resulted"].fillna(False).to_numpy(bool)  # NULL on a blank card
    win, top_half, bot2 = (np.full(len(T), np.nan) for _ in range(3))
    if took.any():
        w, _, b = PL.shares(race[took], key[took])
        win[took], bot2[took] = w, b
        n = pd.Series(took.astype(int)).groupby(race).transform("sum").to_numpy()
        top_half[took] = (key[took] <= n[took] / 2).astype(float)
    er = T[["race_id", "runner_id"]].merge(con.execute(
        f"SELECT race_id, runner_id, early_rank FROM {runs} WHERE race_kind = 'race'").df(),
        on=["race_id", "runner_id"], how="left")["early_rank"].to_numpy(np.float64)
    lead = np.where(took & np.isfinite(er), (er == 1).astype(float), np.nan)
    ok = pd.Series(np.nan_to_num(lead)).groupby(race).transform("sum").to_numpy() == 1   # exactly one leader
    lead = np.where(ok, lead, np.nan)
    return np.column_stack([win, top_half, bot2, lead]).astype(np.float32)


def build(con, events="canon.event", runs="meas.feat", where="year(race_date) BETWEEN 2015 AND 2019", log=print,
          gru=False):
    t0 = time.time()
    con.execute(HIST.format(runs=runs))
    T = targets(con, events, where)
    log(f"  {len(T):,} targets ({time.time() - t0:.0f} s)")
    A, V = lags(con, T)
    log(f"  lags {A.shape} ({time.time() - t0:.0f} s)")
    E = emas(con, T)
    log(f"  emas {E.shape} ({time.time() - t0:.0f} s)")
    Y = outcomes(con, T, runs)
    if gru:
        G = glags(con, T)
        log(f"  GRU lags {G.shape} ({time.time() - t0:.0f} s)")
        return T, A, V, E, Y, G
    return T, A, V, E, Y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gru", action="store_true", help="only add glags.npy for the targets already saved")
    a = ap.parse_args()
    OUTD.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB), read_only=True)
    if a.gru:
        t0 = time.time()
        con.execute(HIST.format(runs="meas.feat"))
        T = pd.read_parquet(OUTD / "targets.parquet")
        G = glags(con, T)
        np.save(OUTD / "glags.npy", G)
        n = G[:, :, GRUF.index("present")].sum(1)
        print(f"glags {G.shape} ({time.time() - t0:.0f} s); runs per entry: median {np.median(n):.0f}, "
              f"full {(n == LONGL).mean():.3f}")
        return
    T, A, V, E, Y = build(con)
    T.to_parquet(OUTD / "targets.parquet", index=False)
    np.save(OUTD / "lags.npy", A)
    np.save(OUTD / "lag_venue.npy", V)
    np.save(OUTD / "emas.npy", E)
    np.save(OUTD / "outcomes.npy", Y)
    print(f"saved: missing share of EMAs {np.isnan(E).mean():.3f}; outcome cover " +
          ", ".join(f"{n} {np.isfinite(Y[:, j]).mean():.3f}" for j, n in enumerate(("win", "top_half", "bot2", "lead"))))


if __name__ == "__main__":
    main()
