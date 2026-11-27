from typing import Any, Dict, Iterable

VALID_VERDICTS = {"REGRESSION", "PAR", "FASTER"}


def score(labels: Iterable[Dict[str, Any]], measured: Dict[str, str]) -> Dict[str, Any]:
    """Score measured A/B verdicts against ground-truth labels.

    Any labelled case absent from `measured` or marked INSUFFICIENT counts in
    `missing` and is never counted as caught (TP) or true negative (TN).
    """
    tp = 0
    tn = 0
    fp = 0
    fn = 0
    missing = 0
    total_pos = 0
    total_neg = 0

    for item in labels:
        name = item["name"]
        expected_reg = bool(item.get("expected_regression", False))
        if expected_reg:
            total_pos += 1
        else:
            total_neg += 1

        verdict = measured.get(name)
        if verdict not in VALID_VERDICTS:
            missing += 1
            continue

        flagged = verdict == "REGRESSION"
        if expected_reg and flagged:
            tp += 1
        elif expected_reg and not flagged:
            fn += 1
        elif not expected_reg and flagged:
            fp += 1
        else:
            tn += 1

    catch_rate_pct = (tp / total_pos) * 100.0 if total_pos > 0 else 0.0
    false_alarm_rate_pct = (fp / total_neg) * 100.0 if total_neg > 0 else 0.0

    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "missing": missing,
        "catch_rate_pct": catch_rate_pct,
        "false_alarm_rate_pct": false_alarm_rate_pct,
    }
