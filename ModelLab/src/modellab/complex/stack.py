"""SEG and REC (and the offset logit place2 uses): copied from VarLab tools/stack2/build.py at VarLab commit a2e1f56
(root docs/DECISIONS.md, 2026-12-26). The fitting code is unchanged; the store tables are passed in qualified (the
input layer's names) and the field is the runners who took part (store 0.9 holds no others).

  SEG  segment indices: per segment (sprint, middle, stayer; standard distances split into weak / middle / strong
       fields by the field's mean E9 rating, tercile cuts from 2015-2016), a conditional logit on PLW's inputs with
       PLW's index as a fixed offset, ridge-shrunk toward it (ridge chosen on 2015 -> 2016)
  REC  a learned recency index: the dog's last 10 runs on earlier days (races and trials, who took part), per lag:
       net speed_par (races; trials apart), early speed_par, finish (nfp), won, any trouble, ln days ago, same track,
       same distance, run present; a conditional logit on these 100 columns alone
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from . import place as PL

NLAG = 10
LAGV = ["spn", "spn_trl", "esp", "nfp", "won", "tr", "ln_days", "same_trk", "same_dst", "present"]
RIDGES = (1e-2, 3e-2, 0.1, 0.3, 1.0, 3.0)
Z_CLIP = 8.0                                 # standardised inputs clipped (a few run 50-90 s.d. out after 2016)
MAXITER = 2000

LAG_SQL = """
CREATE OR REPLACE TEMP TABLE hist AS
SELECT runner_id, race_date, venue_id, distance_m,
       row_number() OVER (PARTITION BY runner_id ORDER BY race_date, event_seq, race_id) AS rn,
       CASE WHEN race_kind = 'race' THEN speed_par_net END AS spn,
       CASE WHEN race_kind = 'trial' THEN speed_par END AS spn_trl,
       early_speed_par AS esp, CASE WHEN race_kind = 'race' THEN nfp END AS nfp,
       CASE WHEN race_kind = 'race' THEN (place = 1)::DOUBLE END AS won, tr_any::DOUBLE AS tr
FROM {meas} WHERE entry_status IN ('ran', 'dnf', 'disqualified');
CREATE OR REPLACE TEMP TABLE tgt AS
SELECT t.i, t.runner_id, e.race_date, e.venue_id, e.distance_m, h.rn AS n_before
FROM keys t JOIN {event} e ON e.race_id = t.race_id AND e.runner_id = t.runner_id
ASOF LEFT JOIN hist h ON h.runner_id = t.runner_id AND h.race_date < e.race_date;
"""


def standardiser(mu, sd):
    return lambda A: np.clip(np.where(np.isnan(A), 0.0, (A - mu) / sd), -Z_CLIP, Z_CLIP)


def lags(con, race, runner, event, meas):
    """(n x 100) lag matrix in the order of the keys (race, runner); event / meas: the qualified canon.event and
    meas.feat names."""
    con.register("keys_df", pd.DataFrame({"i": np.arange(len(race)), "race_id": race, "runner_id": runner}))
    con.execute("CREATE OR REPLACE TEMP TABLE keys AS SELECT * FROM keys_df")
    con.execute(LAG_SQL.format(meas=meas, event=event))
    sel, joins = [], []
    for k in range(1, NLAG + 1):
        a = f"l{k}"
        joins.append(f"LEFT JOIN hist {a} ON {a}.runner_id = t.runner_id AND {a}.rn = t.n_before - {k - 1}")
        sel += [f"{a}.spn", f"{a}.spn_trl", f"{a}.esp", f"{a}.nfp", f"{a}.won", f"{a}.tr",
                f"ln(1 + date_diff('day', {a}.race_date, t.race_date))",
                f"({a}.venue_id = t.venue_id)::DOUBLE", f"(abs({a}.distance_m - t.distance_m) <= 20)::DOUBLE",
                f"({a}.rn IS NOT NULL)::DOUBLE"]
    q = f"SELECT {', '.join(f'{s} AS c{j}' for j, s in enumerate(sel))} FROM tgt t {' '.join(joins)} ORDER BY t.i"
    d = con.execute(q).fetchnumpy()
    A = np.column_stack([np.asarray(d[f"c{j}"].filled(np.nan) if np.ma.isMaskedArray(d[f"c{j}"]) else d[f"c{j}"],
                                    np.float64) for j in range(len(sel))])
    A[:, LAGV.index("present")::len(LAGV)] = np.nan_to_num(A[:, LAGV.index("present")::len(LAGV)])
    return A, [f"lag{k}_{v}" for k in range(1, NLAG + 1) for v in LAGV]


def _starts(race):
    return np.flatnonzero(np.r_[True, race[1:] != race[:-1]])


def fit_offset(Z, off, y, race, lam):
    """k = 1 conditional logit with a fixed offset: P(i) ~ exp(off_i + z_i b); ridge lam x |b|^2 per race."""
    st = _starts(race)
    n_r = len(st)
    rid = np.repeat(np.arange(n_r), np.diff(np.append(st, len(race))))

    def f(b):
        eta = off + Z @ b
        m = np.maximum.reduceat(eta, st)
        e = np.exp(eta - m[rid])
        s = np.add.reduceat(e, st)
        p = e / s[rid]
        ll = (y * eta).sum() - (np.add.reduceat(y, st) * (np.log(s) + m)).sum()
        g = Z.T @ (y - p * np.add.reduceat(y, st)[rid])
        return -ll / n_r + lam * b @ b, -g / n_r + 2 * lam * b
    res = minimize(f, np.zeros(Z.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 1000})
    return res.x


def race_ll(eta, y, race):
    """Mean log P of the winner's share per race (k = 1)."""
    st = _starts(race)
    rid = np.repeat(np.arange(len(st)), np.diff(np.append(st, len(race))))
    m = np.maximum.reduceat(eta, st)
    lse = np.log(np.add.reduceat(np.exp(eta - m[rid]), st)) + m
    return float(((np.add.reduceat(y * eta, st)) - np.add.reduceat(y, st) * lse).mean())


def seg_index(X, std, race, year, key, band, mu9, w, fitm, ridge_fit, ridge_score, log=print):
    """SEG: per segment (distance band; standard distances split into weak / middle / strong fields by the field's
    mean E9 rating, tercile cuts from the fit rows) a k = 1 conditional logit on X (standardised by std) with w as a
    fixed offset, ridge-shrunk toward it: the ridge chosen by fitting on the fit rows of years ridge_fit and scoring
    on those of ridge_score; refitted on every fit row (zero if no ridge gains). Returns (eta, info)."""
    fld = pd.Series(mu9).groupby(race).transform("mean").to_numpy()
    fm_std = fitm & (band == "standard")
    cuts = np.nanquantile(pd.Series(fld[fm_std]).groupby(race[fm_std]).first().to_numpy(), [1 / 3, 2 / 3])
    tier = np.where(np.isnan(fld), 1, np.searchsorted(cuts, fld))
    seg = np.where(band == "standard", np.array(["std_weak", "std_mid", "std_strong"])[tier], band)
    y_all = np.zeros(len(race))
    y_all[fitm], _, _ = PL.shares(race[fitm], key[fitm])
    seg_eta = w.copy()
    info = {"cuts_field_mu9": cuts.tolist(), "segments": {}}
    for sg in np.unique(seg):
        m = fitm & (seg == sg)
        Zs = std(np.asarray(X[m], np.float64))
        r_s = race[m]
        nr = len(np.unique(r_s))
        a15, a16 = np.isin(year[m], ridge_fit), np.isin(year[m], ridge_score)
        sc = {}
        for lam in RIDGES:
            bb = fit_offset(Zs[a15], w[m][a15], y_all[m][a15], r_s[a15], lam)
            sc[lam] = race_ll(w[m][a16] + Zs[a16] @ bb, y_all[m][a16], r_s[a16]) - race_ll(
                w[m][a16], y_all[m][a16], r_s[a16])
        lam = max(sc, key=sc.get)
        bb = fit_offset(Zs, w[m], y_all[m], r_s, lam) if sc[lam] > 0 else np.zeros(Zs.shape[1])
        a = seg == sg
        for lo in range(0, int(a.sum()), 200_000):          # every entry of the segment, in chunks
            ix = np.flatnonzero(a)[lo:lo + 200_000]
            seg_eta[ix] = w[ix] + std(np.asarray(X[ix], np.float64)) @ bb
        info["segments"][str(sg)] = {"fit_races": nr, "ridge": lam, "gain_by_ridge": {
            str(k): v for k, v in sc.items()}, "used": bool(sc[lam] > 0)}
        log(f"  segment {sg:10s} {nr:7,} fit races, ridge {lam:g}, gain over PLW {sc[lam]:+.5f} per race")
    return seg_eta, info


def rec_index(A, race, key, fitm):
    """REC: a k = 1 conditional logit on the lag matrix alone, standardised on the fit rows. Returns (eta, b, info)."""
    l_mu, l_sd = np.nanmean(A[fitm], 0), np.nanstd(A[fitm], 0)
    lstd = standardiser(l_mu, np.where(l_sd > 0, l_sd, 1.0))
    yw, _, _ = PL.shares(race[fitm], key[fitm])
    b_rec, info = PL.fit(lstd(A[fitm]), yw, race[fitm], 1, maxiter=MAXITER)
    return lstd(A) @ b_rec, b_rec, info
