"""Scoring rules of the P4 baseline benchmark (contract p4-baselines-v1). Pure Python.

Every method produces, per sample, one detection score and one score per candidate (the 13 graph
nodes of the export, devices then links). This module turns those scores into the contract's
numbers; it never sees features.

Tie policy (pessimistic): scores are rounded to ``ROUND`` decimals, then
    rank(target) = 1 + #{other candidates c : score[c] >= score[target]}
so a method gets no credit for a target it cannot separate from other candidates.
"""

from __future__ import annotations

import math

CONTRACT = "p4-baselines-v1"
ROUND = 9


def _r(x):
    return round(float(x), ROUND)


def pessimistic_rank(scores, target):
    """1-based rank of ``target`` among ``scores`` under the pessimistic tie policy."""
    s = [_r(v) for v in scores]
    st = s[target]
    return 1 + sum(1 for i, v in enumerate(s) if i != target and v >= st)


def top_set(scores):
    """Indices of every candidate tied at the highest (rounded) score."""
    s = [_r(v) for v in scores]
    best = max(s)
    return [i for i, v in enumerate(s) if v == best]


def ambiguity_hit(scores, allowed):
    """True if every candidate tied at the top is in ``allowed`` (a set of candidate indices)."""
    return set(top_set(scores)) <= set(allowed)


def localization_summary(ranks):
    """Top-1, Top-3 and MRR of a list of pessimistic ranks (None when the list is empty)."""
    n = len(ranks)
    if not n:
        return {"n": 0, "top1": None, "top3": None, "mrr": None}
    return {"n": n, "top1": sum(r == 1 for r in ranks) / n, "top3": sum(r <= 3 for r in ranks) / n,
            "mrr": sum(1.0 / r for r in ranks) / n}


def youden_threshold(scores, positive):
    """Threshold t for the alarm ``score >= t`` that maximises recall - false-alert rate.

    Candidate thresholds are the distinct rounded scores plus +inf (never alarm). Ties go to the
    highest threshold. ``positive`` holds 0/1 labels; both classes must be present.
    """
    s = [_r(v) for v in scores]
    pos = [bool(p) for p in positive]
    n_pos, n_neg = sum(pos), len(pos) - sum(pos)
    if not n_pos or not n_neg:
        raise ValueError("youden_threshold needs positive and negative samples")
    best_t, best_j = math.inf, 0.0
    for t in sorted(set(s), reverse=True):
        tp = sum(1 for v, p in zip(s, pos) if p and v >= t)
        fp = sum(1 for v, p in zip(s, pos) if not p and v >= t)
        j = tp / n_pos - fp / n_neg
        if j > best_j:                 # strict: equal J keeps the higher threshold found first
            best_t, best_j = t, j
    return best_t, best_j


def alarms(scores, threshold):
    return [int(_r(v) >= threshold) for v in scores]


def detection_summary(alarm, active, group):
    """Recall on active samples, false-alert rates per no-fault group, precision.

    ``group`` labels each sample "active", "NONE" or "recovered".
    """
    out = {}
    for g in ("active", "NONE", "recovered"):
        idx = [i for i, x in enumerate(group) if x == g]
        out[f"n_{g}"] = len(idx)
        rate = sum(alarm[i] for i in idx) / len(idx) if idx else None
        out["recall_active" if g == "active" else f"false_alert_rate_{g}"] = rate
    if any(bool(y) != (g == "active") for y, g in zip(active, group)):
        raise ValueError("group must be 'active' exactly for active samples")
    tp = sum(1 for a, y in zip(alarm, active) if a and y)
    fp = sum(1 for a, y in zip(alarm, active) if a and not y)
    out["precision"] = tp / (tp + fp) if tp + fp else None
    out["alarms"] = tp + fp
    return out


def mean_std(values):
    """Mean and sample standard deviation (ddof=1) of the non-None values."""
    v = [x for x in values if x is not None]
    if not v:
        return None, None
    m = sum(v) / len(v)
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0
    return m, sd
