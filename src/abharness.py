from typing import Any, Dict, List, Optional
from .abstats import compare_samples, compare_tails


def verdicts_from_samples(
    ab_samples: Dict[str, Dict[str, List[int]]],
    threshold: float = 0.10,
    alpha: float = 0.01,
    min_n: int = 10,
    tail: Optional[Dict[str, Any]] = None,
) -> Dict[str, Dict[str, Any]]:
    """Compute statistical A/B verdicts from raw guest cycle samples."""
    verdicts: Dict[str, Dict[str, Any]] = {}
    for name, arms in ab_samples.items():
        arm_a = arms.get("A") or []
        arm_b = arms.get("B") or []
        med_res = compare_samples(
            arm_a,
            arm_b,
            threshold=threshold,
            alpha=alpha,
            min_n=min_n,
        )
        if tail is None:
            verdicts[name] = med_res
            continue

        tail_res = compare_tails(
            arm_a,
            arm_b,
            q=float(tail.get("q", 0.95)),
            threshold=float(tail.get("threshold", 0.25)),
            alpha=float(tail.get("alpha", 0.01)),
            min_n=int(tail.get("min_n", 100)),
        )
        med_v = med_res["verdict"]
        tail_v = tail_res["verdict"]
        if med_v == "INSUFFICIENT" or tail_v == "INSUFFICIENT":
            combined = "INSUFFICIENT"
        elif med_v == "REGRESSION" or tail_v == "TAIL_REGRESSION":
            combined = "REGRESSION"
        else:
            combined = med_v

        combined_res = dict(med_res)
        combined_res["median_verdict"] = med_v
        combined_res["tail"] = tail_res
        combined_res["verdict"] = combined
        verdicts[name] = combined_res
    return verdicts


def ab_passed(
    report: Dict[str, Any],
    exit_code: int,
    verdicts: Dict[str, Dict[str, Any]],
) -> bool:
    """Return True only if QEMU exited 0, report completed cleanly with no crash,
    at least one verdict exists, and no verdict is REGRESSION or INSUFFICIENT."""
    if exit_code != 0:
        return False
    if not report.get("complete", False):
        return False
    if report.get("crashed", False):
        return False
    if not verdicts:
        return False
    for res in verdicts.values():
        if res.get("verdict") not in ("PAR", "FASTER"):
            return False
    return True
