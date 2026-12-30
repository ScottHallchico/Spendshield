"""Statistical utilities: seeded bootstrap 95% CIs, paired Wilcoxon tests, Holm-Bonferroni correction."""

from __future__ import annotations

from typing import Sequence

import numpy as np
from scipy.stats import wilcoxon


def bootstrap_ci(
    values: Sequence[float],
    *,
    n_resamples: int = 10_000,
    ci: float = 0.95,
    seed: int = 2026,
) -> dict[str, float | int]:
    """Compute percentile bootstrap confidence interval for the mean."""
    arr = np.asarray(list(values), dtype=float)
    n = len(arr)
    if n == 0:
        return {"mean": 0.0, "lo": 0.0, "hi": 0.0, "n": 0}
    mean_val = float(np.mean(arr))
    if n == 1 or float(np.std(arr)) == 0.0:
        return {"mean": round(mean_val, 6), "lo": round(mean_val, 6), "hi": round(mean_val, 6), "n": n}

    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(n_resamples, n))
    means = arr[idx].mean(axis=1)
    alpha = (1.0 - ci) / 2.0
    lo, hi = np.quantile(means, [alpha, 1.0 - alpha])
    return {
        "mean": round(mean_val, 6),
        "lo": round(float(lo), 6),
        "hi": round(float(hi), 6),
        "n": n,
    }


def paired_wilcoxon(x: Sequence[float], y: Sequence[float]) -> dict[str, float]:
    """Two-sided paired Wilcoxon signed-rank test on (x - y), handling identical pairs cleanly."""
    ax = np.asarray(list(x), dtype=float)
    ay = np.asarray(list(y), dtype=float)
    if len(ax) != len(ay) or len(ax) == 0:
        return {"stat": 0.0, "p_value": 1.0, "median_diff": 0.0}
    diffs = ax - ay
    med = float(np.median(diffs))
    if np.allclose(diffs, 0.0, atol=1e-12):
        return {"stat": 0.0, "p_value": 1.0, "median_diff": round(med, 6)}
    res = wilcoxon(diffs, zero_method="wilcox", alternative="two-sided")
    return {
        "stat": round(float(res.statistic), 4),
        "p_value": float(res.pvalue),
        "median_diff": round(med, 6),
    }


def holm_bonferroni(p_values: Sequence[float]) -> list[float]:
    """Step-down Holm-Bonferroni multiple-comparison adjustment."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda kv: kv[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, float(p) * (m - rank))
        running_max = max(running_max, val)
        adjusted[orig_idx] = round(running_max, 6)
    return adjusted
