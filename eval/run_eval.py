#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import sys
import time
from typing import Any, Dict, List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.evalscore import score  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_labels(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Score a real QNX serial log against labelled regression/control cases."
    )
    parser.add_argument(
        "--log",
        required=True,
        help="Path to raw QNX serial log file (required).",
    )
    parser.add_argument(
        "--labels",
        default=os.path.join("eval", "labels.jsonl"),
        help="Path to ground-truth JSONL labels file (default: eval/labels.jsonl).",
    )
    parser.add_argument(
        "--out",
        default=os.path.join("eval", "results.json"),
        help="Path to write scored JSON output (default: eval/results.json).",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.log):
        print(f"[qnx-flow-eval] Serial log file not found: {args.log}", file=sys.stderr)
        return 1
    if not os.path.isfile(args.labels):
        print(f"[qnx-flow-eval] Labels file not found: {args.labels}", file=sys.stderr)
        return 1

    with open(args.log, "r", encoding="utf-8", errors="replace") as f:
        report = parse_serial(f)

    if report["crashed"]:
        print(
            f"[qnx-flow-eval] Kernel crash detected in serial log: {report['crash_reason']}",
            file=sys.stderr,
        )
        return 1
    if not report["complete"]:
        print(
            "[qnx-flow-eval] Incomplete serial log: [QNX-FLOW-REPORT-END] was not seen.",
            file=sys.stderr,
        )
        return 1

    labels = load_labels(args.labels)
    measured = dict(report.get("ab_verdicts", {}))
    scores = score(labels, measured)

    out_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "log_path": args.log,
        "log_sha256": sha256_file(args.log),
        "labels_path": args.labels,
        "labels_sha256": sha256_file(args.labels),
        "complete": report["complete"],
        "crashed": report["crashed"],
        "scores": scores,
        "measured": measured,
        "labels": labels,
    }

    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out_data, f, indent=2)

    print(
        f"[qnx-flow-eval] tp={scores['tp']} tn={scores['tn']} fp={scores['fp']} "
        f"fn={scores['fn']} missing={scores['missing']} "
        f"catch_rate={scores['catch_rate_pct']:.1f}% "
        f"false_alarm_rate={scores['false_alarm_rate_pct']:.1f}%"
    )
    print(f"[qnx-flow-eval] Wrote {args.out}")
    return 0 if (scores["missing"] == 0 and scores["fn"] == 0 and scores["fp"] == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
