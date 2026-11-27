#!/usr/bin/env python3
"""Render an A/B terminal report directly from a saved QNX serial log (no SDP required)."""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def render_log(log_path: str) -> int:
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        report = parse_serial(f)

    report["exit_code"] = 0 if (report.get("complete") and not report.get("crashed")) else 1
    payload = cli.build_ab_payload(report, require_os=False)
    cli._print_ab_report(payload, report)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Render an A/B report table from a saved QNX serial log.")
    parser.add_argument("log", help="Path to saved QNX serial log file")
    args = parser.parse_args()
    return render_log(args.log)


if __name__ == "__main__":
    sys.exit(main())
