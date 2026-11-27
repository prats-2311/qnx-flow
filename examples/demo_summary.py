#!/usr/bin/env python3
"""Print steer-by-wire A/B demo summary lines directly from a saved serial log."""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.abharness import verdicts_from_samples  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def summarize_demo_log(log_path: str) -> str:
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        report = parse_serial(f)

    if report.get("crashed"):
        raise RuntimeError(f"Guest crashed in log: {report.get('crash_reason')}")
    if not report.get("complete"):
        raise RuntimeError("Incomplete serial log: missing [QNX-FLOW-REPORT-END]")

    raw_cps = (report.get("agent") or {}).get("cps")
    cps = float(raw_cps) if raw_cps else 0.0
    if cps <= 0.0:
        raise RuntimeError("Missing positive cycles_per_sec (cps) in serial log")

    verdicts = verdicts_from_samples(report.get("ab_samples", {}))
    lines = []
    for name, res in verdicts.items():
        med_a_us = (res["baseline_median"] / cps) * 1e6
        med_b_us = (res["candidate_median"] / cps) * 1e6
        ratio = res["median_ratio"]
        p_val = res.get("p_value")
        p_str = f"{p_val:.2e}" if p_val is not None else "N/A"
        lines.append(
            f"- `{name}`: median `{med_a_us:.2f} µs` vs `{med_b_us:.2f} µs` "
            f"(`{ratio:.2f}x`, `p={p_str}`, QEMU (emulated)) -> **{res['verdict']}**"
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Format steer-by-wire demo results from a serial log.")
    parser.add_argument("log", help="Path to saved QNX serial log file")
    args = parser.parse_args()
    print(summarize_demo_log(args.log))
    return 0


if __name__ == "__main__":
    sys.exit(main())
