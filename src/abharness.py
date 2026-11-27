from typing import Any, Dict, List
from .abstats import compare_samples


def verdicts_from_samples(
    ab_samples: Dict[str, Dict[str, List[int]]],
    threshold: float = 0.10,
    alpha: float = 0.01,
    min_n: int = 10,
) -> Dict[str, Dict[str, Any]]:
    """Compute statistical A/B verdicts from raw guest cycle samples."""
    verdicts: Dict[str, Dict[str, Any]] = {}
    for name, arms in ab_samples.items():
        arm_a = arms.get("A") or []
        arm_b = arms.get("B") or []
        verdicts[name] = compare_samples(
            arm_a,
            arm_b,
            threshold=threshold,
            alpha=alpha,
            min_n=min_n,
        )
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
