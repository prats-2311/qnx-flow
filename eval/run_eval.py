#!/usr/bin/env python3
import argparse
import glob
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import time
from typing import Any, Dict, List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.abharness import verdicts_from_samples  # noqa: E402
from src.agentcheck import agent_failures  # noqa: E402
from src.evalscore import score  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402

THRESHOLD = 0.10
ALPHA = 0.01
MIN_N = 10


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_labels(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _detect_host() -> str:
    cpu = ""
    if sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            if res.returncode == 0:
                cpu = res.stdout.strip()
        except Exception:
            pass
    os_info = f"{platform.system()} {platform.release()} {platform.machine()}"
    return f"{cpu} ({os_info})" if cpu else os_info


def _detect_sdp_version() -> str:
    pattern = os.path.join(
        ROOT, "qnx", "sdp800", ".packages", "metadata", "com.qnx.qnx800", "*", "ResourceDescriptor.afd"
    )
    for path in sorted(glob.glob(pattern)):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            mv = (data.get("properties") or {}).get("com.qnx.marketingVersion")
            ver = data.get("version")
            if mv and ver:
                return f"{ver} ({mv})"
            if ver:
                return str(ver)
        except Exception:
            pass
    return "unknown"


def _detect_git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def _detect_qemu_version() -> str:
    try:
        res = subprocess.run(
            ["docker", "run", "--rm", "--platform", "linux/amd64", "qnx-dev", "qemu-system-x86_64", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip().splitlines()[0]
    except Exception:
        pass
    return "unknown"


ACCEL_LABELS = {
    "tcg": "QEMU TCG (emulated)",
    "kvm": "QEMU/KVM",
}


def _read_env_sidecar(log_path: str) -> Dict[str, Any]:
    sidecar_path = log_path + ".env.json"
    if not os.path.isfile(sidecar_path):
        return {}
    try:
        with open(sidecar_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _parse_prereg(path: str) -> Dict[str, str]:
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    keys = (
        "labels_sha256",
        "threshold",
        "alpha",
        "min_n",
        "tail_q",
        "tail_threshold",
        "tail_alpha",
        "tail_min_n",
    )
    out: Dict[str, str] = {}
    for key in keys:
        m = re.search(rf"^{key}:\s*(\S+)\s*$", text, re.M)
        if m:
            out[key] = m.group(1)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Score a real QNX serial log against pre-registered labels using raw A/B samples."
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
        "--prereg",
        default=None,
        help="Optional PREREGISTRATION.md file fixing labels_sha256, median rule, and optional tail rule.",
    )
    parser.add_argument(
        "--out",
        default=os.path.join("eval", "results.json"),
        help="Path to write scored JSON output (default: eval/results.json).",
    )
    parser.add_argument(
        "--qemu-version",
        default=None,
        help="QEMU version string override (otherwise detected if Docker is accessible).",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.log):
        print(f"[qnx-flow-eval] Serial log file not found: {args.log}", file=sys.stderr)
        return 1
    if not os.path.isfile(args.labels):
        print(f"[qnx-flow-eval] Labels file not found: {args.labels}", file=sys.stderr)
        return 1

    labels_digest = sha256_file(args.labels)
    threshold = THRESHOLD
    alpha = ALPHA
    min_n = MIN_N
    tail = None

    if args.prereg is not None:
        if not os.path.isfile(args.prereg):
            print(f"[qnx-flow-eval] Pre-registration file not found: {args.prereg}", file=sys.stderr)
            return 1
        prereg = _parse_prereg(args.prereg)
        for req_key in ("labels_sha256", "threshold", "alpha", "min_n"):
            if req_key not in prereg:
                print(
                    f"[qnx-flow-eval] Pre-registration missing required key '{req_key}' (check labels_sha256).",
                    file=sys.stderr,
                )
                return 1
        if labels_digest != prereg["labels_sha256"]:
            print(
                f"[qnx-flow-eval] Refusing to score: --labels SHA-256 ({labels_digest}) "
                f"does not match labels_sha256 ({prereg['labels_sha256']}) in {args.prereg}.",
                file=sys.stderr,
            )
            return 1
        threshold = float(prereg["threshold"])
        alpha = float(prereg["alpha"])
        min_n = int(prereg["min_n"])
        tail_keys = ("tail_q", "tail_threshold", "tail_alpha", "tail_min_n")
        present_tail = [k for k in tail_keys if k in prereg]
        if len(present_tail) == len(tail_keys):
            tail = {
                "q": float(prereg["tail_q"]),
                "threshold": float(prereg["tail_threshold"]),
                "alpha": float(prereg["tail_alpha"]),
                "min_n": int(prereg["tail_min_n"]),
            }
        elif present_tail:
            missing_tail = [k for k in tail_keys if k not in prereg]
            print(
                f"[qnx-flow-eval] Incomplete tail rule keys in {args.prereg}; missing: {', '.join(missing_tail)}",
                file=sys.stderr,
            )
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
    ab_samples = report.get("ab_samples", {})
    verdicts = verdicts_from_samples(ab_samples, threshold, alpha, min_n, tail=tail)
    measured = {name: res["verdict"] for name, res in verdicts.items()}
    scores = score(labels, measured)
    failures = agent_failures(report, expected_cases=len(ab_samples))

    sidecar = _read_env_sidecar(args.log)
    accelerator = ACCEL_LABELS.get(sidecar.get("accel"), "unknown")
    git_commit = sidecar.get("git_commit") or "unknown"

    environment = {
        "accelerator": accelerator,
        "host": _detect_host(),
        "qemu_version": args.qemu_version if args.qemu_version is not None else _detect_qemu_version(),
        "sdp_version": _detect_sdp_version(),
        "git_commit": git_commit,
    }

    decision_rule: Dict[str, Any] = {
        "threshold": threshold,
        "alpha": alpha,
        "min_n": min_n,
    }
    if tail is not None:
        decision_rule["tail"] = tail

    out_data = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "log_path": args.log,
        "log_sha256": sha256_file(args.log),
        "labels_path": args.labels,
        "labels_sha256": labels_digest,
        "decision_rule": decision_rule,
        "environment": environment,
        "complete": report["complete"],
        "crashed": report["crashed"],
        "agent": report.get("agent", {}),
        "agent_failures": failures,
        "scores": scores,
        "measured": measured,
        "verdicts": verdicts,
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
