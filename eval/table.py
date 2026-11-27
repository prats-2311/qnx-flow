#!/usr/bin/env python3
"""Generate a Markdown per-case table from an evaluation results.json file."""
import argparse
import json
import os
import sys


def format_markdown_table(results: dict) -> str:
    verdicts = results.get("verdicts", {})
    labels = results.get("labels", [])
    has_tail = any("tail" in v for v in verdicts.values())

    if has_tail:
        lines = [
            "| Case | Category | Expected | Median Ratio | Median p-value | Tail Ratio (p95) | Tail Rule | Combined Verdict | Outcome |",
            "|---|---|---|---:|---:|---:|---|---|---|",
        ]
    else:
        lines = [
            "| Case | Category | Expected | Median Ratio | Median p-value | Verdict | Outcome |",
            "|---|---|---|---:|---:|---|---|",
        ]

    for lbl in labels:
        name = lbl["name"]
        expected_reg = bool(lbl["expected_regression"])
        expected_str = "REGRESSION" if expected_reg else "PAR / FASTER"
        category = lbl.get("category", "")
        res = verdicts.get(name)
        if not res:
            verdict = "MISSING"
            outcome = "MISSING"
            med_ratio_str = "N/A"
            med_p_str = "N/A"
            tail_ratio_str = "N/A"
            tail_v = "N/A"
        else:
            verdict = res.get("verdict", "INSUFFICIENT")
            is_pos = verdict == "REGRESSION"
            if verdict == "INSUFFICIENT":
                outcome = "MISSING"
            elif expected_reg and is_pos:
                outcome = "TP"
            elif expected_reg and not is_pos:
                outcome = "FN"
            elif not expected_reg and is_pos:
                outcome = "FP"
            else:
                outcome = "TN"
            mr = res.get("median_ratio")
            med_ratio_str = f"{mr:.2f}x" if isinstance(mr, (int, float)) else "N/A"
            mp = res.get("p_value")
            med_p_str = f"{mp:.2e}" if isinstance(mp, (int, float)) else "N/A"
            t = res.get("tail") or {}
            tr = t.get("tail_ratio")
            tail_ratio_str = f"{tr:.2f}x" if isinstance(tr, (int, float)) else "N/A"
            tail_v = t.get("verdict", "N/A")

        if has_tail:
            lines.append(
                f"| `{name}` | `{category}` | {expected_str} | {med_ratio_str} | {med_p_str} | "
                f"{tail_ratio_str} | {tail_v} | **{verdict}** | {outcome} |"
            )
        else:
            lines.append(
                f"| `{name}` | `{category}` | {expected_str} | {med_ratio_str} | {med_p_str} | **{verdict}** | {outcome} |"
            )

    return "\n".join(lines)


def main() -> int:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    default_path = os.path.join(root, "eval", "v2", "results.json")
    parser = argparse.ArgumentParser(description="Generate per-case Markdown table from eval results.json.")
    parser.add_argument("--results", default=default_path, help="Path to results.json (default: eval/v2/results.json)")
    args = parser.parse_args()

    with open(args.results, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(format_markdown_table(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
