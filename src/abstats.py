import math
import statistics
from typing import Any, Dict, Iterable, List, Optional, Tuple


def _mann_whitney_u_p_value(baseline: List[float], candidate: List[float]) -> float:
    """Compute a two-sided Mann-Whitney U p-value via normal approximation with tie correction."""
    n1 = len(baseline)
    n2 = len(candidate)
    n_total = n1 + n2

    tagged: List[Tuple[float, int]] = [(float(x), 0) for x in baseline]
    tagged.extend((float(x), 1) for x in candidate)
    tagged.sort(key=lambda item: item[0])

    rank_sum_1 = 0.0
    tie_term = 0.0
    i = 0
    while i < n_total:
        j = i + 1
        while j < n_total and tagged[j][0] == tagged[i][0]:
            j += 1
        count = j - i
        avg_rank = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            if tagged[k][1] == 0:
                rank_sum_1 += avg_rank
        if count > 1:
            tie_term += count * (count * count - 1)
        i = j

    u1 = rank_sum_1 - (n1 * (n1 + 1)) / 2.0
    mu = (n1 * n2) / 2.0
    variance = (n1 * n2 / 12.0) * ((n_total + 1) - (tie_term / (n_total * (n_total - 1))))

    if variance <= 0.0:
        return 1.0

    sigma = math.sqrt(variance)
    diff = abs(u1 - mu)
    # Continuity correction matching standard asymptotic Mann-Whitney U
    z = max(0.0, diff - 0.5) / sigma
    p_value = math.erfc(z / math.sqrt(2.0))
    return min(1.0, max(0.0, p_value))


def compare_samples(
    baseline: Iterable[float],
    candidate: Iterable[float],
    threshold: float = 0.10,
    alpha: float = 0.01,
    min_n: int = 10,
) -> Dict[str, Any]:
    """Compare baseline vs candidate timing samples with medians and Mann-Whitney U.

    Returns dict with keys: verdict, median_ratio, p_value, baseline_median,
    candidate_median, n_baseline, n_candidate.
    """
    base = [float(x) for x in baseline]
    cand = [float(x) for x in candidate]
    n_base = len(base)
    n_cand = len(cand)

    base_med = statistics.median(base) if n_base > 0 else 0.0
    cand_med = statistics.median(cand) if n_cand > 0 else 0.0
    if base_med == 0.0:
        median_ratio = 1.0 if cand_med == 0.0 else float("inf")
    else:
        median_ratio = cand_med / base_med

    if n_base < min_n or n_cand < min_n:
        return {
            "verdict": "INSUFFICIENT",
            "median_ratio": median_ratio,
            "p_value": None,
            "baseline_median": base_med,
            "candidate_median": cand_med,
            "n_baseline": n_base,
            "n_candidate": n_cand,
        }

    p_value: Optional[float] = _mann_whitney_u_p_value(base, cand)

    if median_ratio > 1.0 + threshold and p_value < alpha:
        verdict = "REGRESSION"
    elif median_ratio < 1.0 - threshold and p_value < alpha:
        verdict = "FASTER"
    else:
        verdict = "PAR"

    return {
        "verdict": verdict,
        "median_ratio": median_ratio,
        "p_value": p_value,
        "baseline_median": base_med,
        "candidate_median": cand_med,
        "n_baseline": n_base,
        "n_candidate": n_cand,
    }
