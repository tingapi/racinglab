"""LightGBM with a softmax-within-race objective and a Betfair start, as VarLab's benchmark specifies it
(VarLab/docs/BENCHMARK.md section 9; written from the spec, not VarLab's code).

Rows must be sorted by race (each race contiguous), as for clogit. The start (init_score) is a 1-D conditional logit
on raw `bf` fitted on all training rows; the trees are fitted on the training rows less the validation races, and
stop 100 rounds after the best validation race log-likelihood. No refit.
"""
from dataclasses import dataclass

import lightgbm as lgb
import numpy as np

from . import clogit

PARAMS = {"learning_rate": 0.05, "num_leaves": 15, "min_data_in_leaf": 2000, "bagging_fraction": 0.8,
          "bagging_freq": 1, "feature_fraction": 0.5, "lambda_l2": 10.0, "max_bin": 63, "seed": 0,
          "metric": "None", "verbose": -1, "num_threads": 4}
MAX_ROUNDS = 4000
EARLY_STOP = 100
HESS_FLOOR = 1e-6


@dataclass
class Fit:
    booster: lgb.Booster
    bf_coef: float
    best_iteration: int
    rounds: int
    fit_races: int
    valid_races: int


def _softmax(F, starts):
    """Within-race probabilities of raw scores F (rows sorted by race, races starting at `starts`)."""
    m = np.maximum.reduceat(F, starts)
    n = np.diff(np.append(starts, len(F)))
    e = np.exp(F - np.repeat(m, n))
    return e / np.repeat(np.add.reduceat(e, starts), n)


def objective(starts):
    def f(preds, data):
        p = _softmax(preds, starts)
        y = data.get_label()
        return p - y, np.maximum(p * (1.0 - p), HESS_FLOOR)
    return f


def race_ll(F, won, starts):
    """Log P(winner) per race."""
    p = _softmax(F, starts)
    return np.log(p[clogit.winners_of(won, starts)])


def feval(starts, won):
    def f(preds, data):
        return "race_ll", -float(race_ll(preds, won, starts).mean()), False
    return f


def bf_start(bf, won, race_id):
    """The Betfair start: coefficient of a 1-D conditional logit on raw bf (section 5's fit)."""
    f = clogit.fit(bf.astype(np.float64)[:, None], won, clogit.starts_of(race_id))
    return float(f.coef[0])


def fit(X, won, race_id, bf, valid, params=None):
    """X: training rows (float, NaN = missing), sorted by race; bf: raw Betfair column of the same rows; valid: boolean
    mask of the validation rows (whole races). Returns a Fit; predict with `predict`."""
    params = {**PARAMS, **(params or {})}
    coef = bf_start(bf, won, race_id)
    init = coef * bf.astype(np.float64)
    ft = ~valid
    st_f, st_v = clogit.starts_of(race_id[ft]), clogit.starts_of(race_id[valid])
    dfit = lgb.Dataset(X[ft].astype(np.float64), label=won[ft].astype(np.float64), init_score=init[ft],
                       params={"max_bin": params["max_bin"], "verbose": -1})
    dval = lgb.Dataset(X[valid].astype(np.float64), label=won[valid].astype(np.float64), init_score=init[valid],
                       reference=dfit)
    hist = {}
    b = lgb.train({**params, "objective": objective(st_f)}, dfit, num_boost_round=MAX_ROUNDS, valid_sets=[dval],
                  valid_names=["valid"], feval=feval(st_v, won[valid]),
                  callbacks=[lgb.early_stopping(EARLY_STOP, verbose=False), lgb.record_evaluation(hist)])
    return Fit(b, coef, int(b.best_iteration), len(hist["valid"]["race_ll"]), len(st_f), len(st_v))


def predict(f: Fit, X, bf):
    """Raw scores (start + trees to the best iteration)."""
    return f.bf_coef * bf.astype(np.float64) + f.booster.predict(X.astype(np.float64), raw_score=True,
                                                                  num_iteration=f.best_iteration)
