import os
from typing import Dict, Any, List

def print_terminal_report(report: Dict[str, Any]):
    tests = report.get("tests", [])
    summary = report.get("summary", {"total": 0, "passed": 0, "failed": 0})
    crashed = report.get("crashed", False)
    crash_reason = report.get("crash_reason", "")
    
    print("\n" + "=" * 68)
    print("                  QNX 8.0 TEST & BENCHMARK REPORT                   ")
    print("=" * 68)
    print(f" {'TEST NAME':<32} | {'STATUS':<8} | {'CYCLES':<10} | {'LATENCY':<8}")
    print("-" * 68)

    for t in tests:
        status_str = "\033[92mPASS\033[0m" if t["status"] == "PASS" else "\033[91mFAIL\033[0m"
        us_str = f"{t['us']:.2f} µs" if t["us"] > 0 else "N/A"
        cycles_str = f"{t['cycles']:,}" if t["cycles"] > 0 else "N/A"
        print(f" {t['name']:<32} | {status_str:<17} | {cycles_str:<10} | {us_str:<8}")
        if t["status"] == "FAIL" and t.get("reason"):
            print(f"   └── \033[91mError: {t['reason']}\033[0m")

    if crashed:
        print("-" * 68)
        print(f" \033[91m[CRASH DETECTED] Microkernel Trap / Signal: {crash_reason}\033[0m")

    print("-" * 68)
    if summary["failed"] == 0 and summary["total"] > 0 and not crashed:
        print(f" \033[92mOVERALL: ALL {summary['total']} TESTS PASSED\033[0m")
    else:
        print(f" \033[91mOVERALL: {summary['failed']} FAILED / {summary['total']} TOTAL\033[0m")
    print("=" * 68 + "\n")

def export_junit_xml(report: Dict[str, Any], output_path: str):
    tests = report.get("tests", [])
    summary = report.get("summary", {"total": 0, "passed": 0, "failed": 0})
    
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append(f'<testsuite name="qnx-flow" tests="{summary["total"]}" failures="{summary["failed"]}">' )
    
    for t in tests:
        time_sec = t["us"] / 1000000.0
        lines.append(f'  <testcase name="{t["name"]}" classname="qnx.tests" time="{time_sec:.6f}">')
        if t["status"] == "FAIL":
            reason = t.get("reason", "Assertion or budget failure")
            lines.append(f'    <failure message="{reason}">{reason}</failure>')
        lines.append('  </testcase>')
        
    lines.append('</testsuite>')
    
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

def export_github_summary(report: Dict[str, Any], output_path: str = None):
    target_path = output_path or os.environ.get("GITHUB_STEP_SUMMARY")
    if not target_path:
        return

    tests = report.get("tests", [])
    summary = report.get("summary", {"total": 0, "passed": 0, "failed": 0})
    crashed = report.get("crashed", False)
    crash_reason = report.get("crash_reason", "")

    all_passed = (summary["failed"] == 0 and summary["total"] > 0 and not crashed)
    status_badge = "🟢 **PASS**" if all_passed else "🔴 **FAIL**"

    lines = [
        "### ⚡ QNX Neutrino 8.0 Real-Time Verification Report",
        "",
        f"**Status:** {status_badge} &nbsp;|&nbsp; **Total:** {summary['total']} &nbsp;|&nbsp; **Passed:** {summary['passed']} &nbsp;|&nbsp; **Failed:** {summary['failed']}",
        "",
        "| Test Name | Status | Latency | Clock Cycles | Diagnostics |",
        "| :--- | :---: | :---: | :---: | :--- |"
    ]

    for t in tests:
        icon = "✅ Pass" if t["status"] == "PASS" else "❌ Fail"
        us_str = f"`{t['us']:.2f} µs`" if t["us"] > 0 else "N/A"
        cycles_str = f"`{t['cycles']:,}`" if t["cycles"] > 0 else "N/A"
        reason = t.get("reason", "—")
        lines.append(f"| `{t['name']}` | {icon} | {us_str} | {cycles_str} | {reason} |")

    if crashed:
        lines.extend([
            "",
            "> [!CAUTION]",
            f"> **Fatal Kernel Trap / Signal:** `{crash_reason}`"
        ])

    lines.append("")

    try:
        os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
        with open(target_path, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    except Exception as e:
        print(f"[qnx-flow] Warning: Could not write GitHub step summary: {e}")
