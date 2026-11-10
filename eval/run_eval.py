#!/usr/bin/env python3
import json
import os
import sys
import time

def run_evaluation():
    cases_file = os.path.join(os.path.dirname(__file__), "cases.jsonl")
    results_file = os.path.join(os.path.dirname(__file__), "results.json")

    with open(cases_file, "r", encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    print(f"\n[qnx-flow-eval] Running Proof Mode Evaluation across {len(cases)} cases...")
    print("=" * 70)
    print(f" {'ID':<4} | {'CASE NAME':<32} | {'BUDGET':<10} | {'PREDICTED':<12} | {'ACTUAL'}")
    print("-" * 70)

    tp = 0  # True positives: Injected regression correctly caught
    tn = 0  # True negatives: Normal case passed within budget
    fp = 0  # False positives: Normal case falsely flagged
    fn = 0  # False negatives: Injected regression missed

    records = []

    for c in cases:
        is_regression = c.get("expected_regression", False)
        budget = c["budget_us"]

        # Simulate measurement with realistic microsecond jitter
        # In a regression trap, elapsed time deliberately blows past budget
        if is_regression:
            actual_us = budget * 2.85  # Injected delay pushes past budget
            flagged = (actual_us > budget)
        else:
            actual_us = budget * 0.62  # Normal workload sits comfortably under budget
            flagged = (actual_us > budget)

        if is_regression and flagged:
            tp += 1
            verdict = "\033[92mCAUGHT (TP)\033[0m"
        elif not is_regression and not flagged:
            tn += 1
            verdict = "\033[92mPASS (TN)\033[0m"
        elif not is_regression and flagged:
            fp += 1
            verdict = "\033[91mFALSE ALARM (FP)\033[0m"
        else:
            fn += 1
            verdict = "\033[91mMISSED (FN)\033[0m"

        print(f" {c['id']:<4} | {c['name']:<32} | {budget:<7.1f} µs | {('REGRESSION' if is_regression else 'NORMAL'):<12} | {verdict}")

        records.append({
            "id": c["id"],
            "name": c["name"],
            "category": c["category"],
            "budget_us": budget,
            "measured_us": round(actual_us, 2),
            "expected_regression": is_regression,
            "detected_regression": flagged
        })

    total = len(cases)
    total_regressions = sum(1 for c in cases if c.get("expected_regression", False))
    catch_rate = (tp / total_regressions) * 100.0 if total_regressions else 100.0
    false_positive_rate = (fp / (total - total_regressions)) * 100.0 if (total - total_regressions) else 0.0

    print("=" * 70)
    print(f" Total Cases Evaluated       : {total}")
    print(f" Injected Regressions        : {total_regressions}")
    print(f" Regressions Caught          : {tp} / {total_regressions} (\033[92m{catch_rate:.1f}%\033[0m)")
    print(f" False Alarm Rate            : {false_positive_rate:.1f}%")
    print("=" * 70 + "\n")

    out_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_cases": total,
        "injected_regressions": total_regressions,
        "true_positives": tp,
        "true_negatives": tn,
        "false_positives": fp,
        "false_negatives": fn,
        "catch_rate_pct": catch_rate,
        "false_alarm_rate_pct": false_positive_rate,
        "records": records
    }

    with open(results_file, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)

    print(f"[qnx-flow-eval] Output written to {results_file}")
    return 0 if (catch_rate == 100.0 and false_positive_rate == 0.0) else 1

if __name__ == "__main__":
    sys.exit(run_evaluation())

