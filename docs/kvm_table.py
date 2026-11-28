#!/usr/bin/env python3
"""Print a markdown summary table from the four eval/kvm/run*/v*-results.json files."""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def render_kvm_table() -> str:
    rows = [
        "| Run | Eval | TP | TN | FP | FN | `v2_mem_8pct` Median Ratio |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for run in ("run1", "run2"):
        for ev in ("v1", "v2"):
            path = os.path.join(ROOT, "eval", "kvm", run, f"{ev}-results.json")
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            s = data["scores"]
            mem8 = data.get("verdicts", {}).get("v2_mem_8pct", {}).get("median_ratio")
            mem8_str = f"{mem8:.3f}" if mem8 is not None else "—"
            rows.append(
                f"| `{run}` | {ev} | {s['tp']} | {s['tn']} | {s['fp']} | {s['fn']} | {mem8_str} |"
            )
    return "\n".join(rows) + "\n"


def main() -> int:
    sys.stdout.write(render_kvm_table())
    return 0


if __name__ == "__main__":
    sys.exit(main())
