#!/usr/bin/env python3
"""Compare a post-hoc fixed budget rule against qnx-flow on the committed v2 logs."""
import json
import math
import os
import sys
from typing import Dict, List, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402

RUNS: Tuple[Tuple[str, str, str], ...] = (
    ("TCG (emulated)", "eval/v2/logs/2026-11-27-tcg.log", "eval/v2/results.json"),
    ("KVM run 1", "eval/kvm/run1/v2.log", "eval/kvm/run1/v2-results.json"),
    ("KVM run 2", "eval/kvm/run2/v2.log", "eval/kvm/run2/v2-results.json"),
)


def load_labels() -> Dict[str, bool]:
    out: Dict[str, bool] = {}
    with open(os.path.join(ROOT, "eval", "v2", "labels.jsonl"), "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out[row["name"]] = bool(row["expected_regression"])
    return out


def eval_budget(log_rel: str, labels: Dict[str, bool]) -> Dict[str, str]:
    with open(os.path.join(ROOT, log_rel), "r", encoding="utf-8", errors="replace") as f:
        samples = parse_serial(f)["ab_samples"]
    outcomes: Dict[str, str] = {}
    for name in labels:
        s = samples[name]
        a = sorted(s["A"])
        b = sorted(s["B"])
        budget = a[-1]
        p99 = b[min(len(b) - 1, math.floor(0.99 * len(b)))]
        flagged = p99 > budget
        outcomes[name] = ("tp" if flagged else "fn") if labels[name] else ("fp" if flagged else "tn")
    return outcomes


def render_comparison() -> str:
    labels = load_labels()
    lines: List[str] = [
        "| Run | Method | TP | TN | FP | FN |",
        "|---|---|---:|---:|---:|---:|",
    ]
    error_lines: List[str] = []

    for label, log_rel, res_rel in RUNS:
        outcomes = eval_budget(log_rel, labels)
        b_scores = {k: sum(1 for v in outcomes.values() if v == k) for k in ("tp", "tn", "fp", "fn")}
        with open(os.path.join(ROOT, res_rel), "r", encoding="utf-8") as f:
            q_scores = json.load(f)["scores"]

        lines.append(
            f"| {label} | fixed budget | {b_scores['tp']} | {b_scores['tn']} | {b_scores['fp']} | {b_scores['fn']} |"
        )
        lines.append(
            f"| {label} | qnx-flow | {q_scores['tp']} | {q_scores['tn']} | {q_scores['fp']} | {q_scores['fn']} |"
        )

        fps = [f"`{n}`" for n, k in outcomes.items() if k == "fp"]
        fns = [f"`{n}`" for n, k in outcomes.items() if k == "fn"]
        parts: List[str] = []
        if fps:
            parts.append(f"FP: {', '.join(fps)}")
        if fns:
            parts.append(f"FN: {', '.join(fns)}")
        error_lines.append(f"- **{label} fixed-budget errors:** {'; '.join(parts)}")

    return "\n".join(lines) + "\n\n" + "\n".join(error_lines) + "\n"


def main() -> int:
    sys.stdout.write(render_comparison())
    return 0


if __name__ == "__main__":
    sys.exit(main())
