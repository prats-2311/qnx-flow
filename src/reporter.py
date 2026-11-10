import os
from typing import Dict, Any, List

def print_terminal_report(report: Dict[str, Any]):
    tests = report.get("tests", [])
    summary = report.get("summary", {"total": 0, "passed": 0, "failed": 0})
    
    print("\n" + "=" * 68)
    print("                  QNX 8.0 TEST & BENCHMARK REPORT                   ")
    print("=" * 68)
    print(f" {'TEST NAME':<32} | {'STATUS':<8} | {'CYCLES':<10} | {'LATENCY':<8}")
    print("-" * 68)

    for t in tests:
        status_str = "\033[92mPASS\033[0m" if t["status"] == "PASS" else "\033[91mFAIL\033[0m"
        us_str = f"{t['us']:.2f} µs"
        cycles_str = f"{t['cycles']:,}"
        print(f" {t['name']:<32} | {status_str:<17} | {cycles_str:<10} | {us_str:<8}")
        if t["status"] == "FAIL" and t.get("reason"):
            print(f"   └── \033[91mError: {t['reason']}\033[0m")

    print("-" * 68)
    if summary["failed"] == 0 and summary["total"] > 0:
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
