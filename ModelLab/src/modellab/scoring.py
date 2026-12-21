"""Win-model scores: the gain per race over a uniform pick, pooled over races, and paired comparisons."""
import numpy as np


def gain(ll, n_runners):
    """log P(winner) + ln(field size): nats per race over picking uniformly at random."""
    return np.asarray(ll) + np.log(np.asarray(n_runners))


def score(gains):
    """The score of a set of test races: the mean gain, pooled over races (not the mean of year means)."""
    return float(np.mean(gains))


def compare(gain_new, gain_base, years=None):
    """Paired comparison over the same races: mean difference, its 95% interval (normal, sd ddof 1), and in how many
    years the new model's year score is higher."""
    d = np.asarray(gain_new) - np.asarray(gain_base)
    half = 1.96 * d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else np.nan
    out = {"diff": float(d.mean()), "lo": float(d.mean() - half), "hi": float(d.mean() + half), "races": len(d)}
    if years is not None:
        years = np.asarray(years)
        ys = np.unique(years)
        out["better_years"] = int(sum(d[years == y].mean() > 0 for y in ys))
        out["years"] = len(ys)
    return out
