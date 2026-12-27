"""Exact second place (place2): pure functions. A copy of VarLab tools/place2/place2.py at VarLab commit a2e1f56
(root docs/DECISIONS.md, 2026-12-26), unchanged.
Stage 2 of Plackett-Luce: given the winner j, P(i 2nd | j won) = exp(e_i) / sum over k != j of exp(e_k), where e is
the stage-2 strength (Harville: e = the win index). Rows of a race are contiguous (sorted by race)."""
import numpy as np


def starts(race):
    race = np.asarray(race)
    return np.flatnonzero(np.r_[True, race[1:] != race[:-1]])


def _rid(race):
    st = starts(race)
    return st, np.repeat(np.arange(len(st)), np.diff(np.append(st, len(race))))


def softmax(eta, race):
    st, rid = _rid(race)
    m = np.maximum.reduceat(eta, st)
    e = np.exp(eta - m[rid])
    return e / np.add.reduceat(e, st)[rid]


def p_second(p1, eta2, race):
    """P(i finishes 2nd) = sum over j != i of P1(j) x exp(e_i) / (S - exp(e_j)), per row; S = sum of exp(e) in the
    race. O(n) per race: with T = sum_j P1_j / (S - E_j), P(2nd)_i = E_i (T - P1_i / (S - E_i))."""
    st, rid = _rid(race)
    m = np.maximum.reduceat(eta2, st)
    E = np.exp(eta2 - m[rid])
    S = np.add.reduceat(E, st)[rid]
    rest = np.where(S - E > 0, S - E, np.nan)
    T = np.add.reduceat(np.nan_to_num(p1 / rest), st)[rid]
    return np.where(np.isfinite(rest), E * (T - p1 / rest), 0.0)


def stage2_rows(race, key, took, resulted):
    """Races usable for stage 2 (resulted, one winner, one 2nd, 3+ runners who took part) and, per row, whether it is
    in the stage-2 field (took part, not the winner) and whether it came 2nd."""
    race, key = np.asarray(race), np.asarray(key, np.float64)
    st, rid = _rid(race)
    t = np.asarray(took, bool) & np.asarray(resulted, bool)
    n = np.add.reduceat(t.astype(int), st)
    w1 = np.add.reduceat((t & (key == 1)).astype(int), st)
    w2 = np.add.reduceat((t & (key == 2)).astype(int), st)
    ok = ((n >= 3) & (w1 == 1) & (w2 == 1))[rid]
    field = ok & t & (key != 1)
    return ok, field, (field & (key == 2)).astype(np.float64)


def ll_per_race(eta, y, race):
    """log P(the row with y = 1) under a softmax of eta over each race's rows (one success per race)."""
    st, rid = _rid(race)
    m = np.maximum.reduceat(eta, st)
    lse = np.log(np.add.reduceat(np.exp(eta - m[rid]), st)) + m
    return np.add.reduceat(y * eta, st) - lse
