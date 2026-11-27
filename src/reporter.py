import os
import sys
from typing import Dict, Any, List
from .serial_parser import overall_passed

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
    if overall_passed(report, report.get("exit_code", 0)):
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

    all_passed = overall_passed(report, report.get("exit_code", 0))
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
        print(f"[qnx-flow] Warning: Could not write GitHub step summary: {e}", file=sys.stderr)

def export_html_report(report: Dict[str, Any], output_path: str, quiet: bool = False):
    tests = report.get("tests", [])
    summary = report.get("summary", {"total": 0, "passed": 0, "failed": 0})
    crashed = report.get("crashed", False)
    crash_reason = report.get("crash_reason", "")

    all_passed = overall_passed(report, report.get("exit_code", 0))
    status_color = "#10b981" if all_passed else "#ef4444"
    status_text = "ALL TESTS PASSED" if all_passed else "FAILURES DETECTED"

    max_latency = max([t.get("us", 0.0) for t in tests] or [0.0])
    avg_latency = (sum([t.get("us", 0.0) for t in tests]) / len(tests)) if tests else 0.0

    # Build SVG Bar Chart
    svg_bars = []
    chart_width = 700
    chart_height = 200
    margin_left = 180
    bar_height = 24
    spacing = 10
    total_chart_height = max(chart_height, len(tests) * (bar_height + spacing) + 40)
    scale = (chart_width - margin_left - 80) / max(max_latency, 1.0)

    for i, t in enumerate(tests):
        y = 30 + i * (bar_height + spacing)
        us = t.get("us", 0.0)
        bw = max(int(us * scale), 4)
        bcolor = "#10b981" if t["status"] == "PASS" else "#ef4444"
        name = t["name"] if len(t["name"]) <= 22 else t["name"][:20] + ".."
        svg_bars.append(f'<text x="10" y="{y + 16}" fill="#94a3b8" font-size="12" font-family="monospace">{name}</text>')
        svg_bars.append(f'<rect x="{margin_left}" y="{y}" width="{bw}" height="{bar_height}" rx="4" fill="{bcolor}" />')
        svg_bars.append(f'<text x="{margin_left + bw + 8}" y="{y + 16}" fill="#f1f5f9" font-size="11" font-family="monospace">{us:.2f} µs</text>')

    svg_content = f"""<svg width="100%" height="{total_chart_height}" viewBox="0 0 {chart_width} {total_chart_height}" xmlns="http://www.w3.org/2000/svg">
      <line x1="{margin_left}" y1="20" x2="{margin_left}" y2="{total_chart_height - 10}" stroke="#334155" stroke-width="1" />
      {''.join(svg_bars)}
    </svg>"""

    # Build Table Rows
    table_rows = []
    for t in tests:
        badge = '<span class="badge pass">PASS</span>' if t["status"] == "PASS" else '<span class="badge fail">FAIL</span>'
        us_str = f"{t['us']:.2f} µs" if t["us"] > 0 else "N/A"
        cycles_str = f"{t['cycles']:,}" if t["cycles"] > 0 else "N/A"
        reason = t.get("reason", "—")
        table_rows.append(f"""<tr>
          <td class="mono">{t['name']}</td>
          <td>{badge}</td>
          <td class="mono">{us_str}</td>
          <td class="mono">{cycles_str}</td>
          <td class="diag">{reason}</td>
        </tr>""")

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>QNX Flow: Verification Report</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: #0f172a; color: #f8fafc; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; padding: 32px 16px; }}
    .container {{ max-width: 960px; margin: 0 auto; }}
    header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #1e293b; padding-bottom: 20px; margin-bottom: 24px; }}
    .logo {{ display: flex; align-items: center; gap: 12px; }}
    .logo-badge {{ background: linear-gradient(135deg, #3b82f6, #06b6d4); color: #fff; font-weight: 800; font-size: 14px; padding: 6px 12px; border-radius: 6px; letter-spacing: 0.5px; }}
    h1 {{ font-size: 24px; font-weight: 700; color: #f8fafc; }}
    .subtitle {{ color: #94a3b8; font-size: 13px; margin-top: 4px; }}
    .status-banner {{ padding: 12px 20px; border-radius: 8px; font-weight: 700; font-size: 14px; text-transform: uppercase; letter-spacing: 0.5px; border: 1px solid {status_color}; background: rgba(16, 185, 129, 0.1); color: {status_color}; }}
    .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 28px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 16px; }}
    .card-title {{ font-size: 11px; text-transform: uppercase; color: #94a3b8; font-weight: 600; letter-spacing: 0.5px; }}
    .card-value {{ font-size: 26px; font-weight: 700; margin-top: 6px; color: #f8fafc; font-family: 'JetBrains Mono', monospace; }}
    .chart-container {{ background: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 20px; margin-bottom: 28px; }}
    .section-title {{ font-size: 15px; font-weight: 600; margin-bottom: 16px; color: #e2e8f0; }}
    table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 8px; overflow: hidden; border: 1px solid #334155; }}
    th {{ background: #0f172a; text-align: left; padding: 12px 16px; font-size: 12px; font-weight: 600; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.5px; border-bottom: 1px solid #334155; }}
    td {{ padding: 12px 16px; font-size: 13px; border-bottom: 1px solid #283548; color: #e2e8f0; }}
    tr:last-child td {{ border-bottom: none; }}
    .mono {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; letter-spacing: 0.5px; text-transform: uppercase; }}
    .badge.pass {{ background: rgba(16, 185, 129, 0.15); color: #10b981; border: 1px solid #10b981; }}
    .badge.fail {{ background: rgba(239, 68, 68, 0.15); color: #ef4444; border: 1px solid #ef4444; }}
    .diag {{ color: #94a3b8; font-size: 12px; }}
    footer {{ margin-top: 32px; text-align: center; font-size: 12px; color: #64748b; }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="logo">
        <div class="logo-badge">QNX FLOW</div>
        <div>
          <h1>Real-Time Verification Dashboard</h1>
          <div class="subtitle">Target: QNX Neutrino RTOS 8.0 (x86_64 procnto-smp-instr) &bull; ClockCycles() Hardware Counter</div>
        </div>
      </div>
      <div class="status-banner">{status_text}</div>
    </header>

    <div class="grid">
      <div class="card">
        <div class="card-title">Total Tests</div>
        <div class="card-value">{summary['total']}</div>
      </div>
      <div class="card">
        <div class="card-title">Passed</div>
        <div class="card-value" style="color: #10b981;">{summary['passed']}</div>
      </div>
      <div class="card">
        <div class="card-title">Failed / Regressions</div>
        <div class="card-value" style="color: {'#ef4444' if summary['failed'] > 0 else '#94a3b8'};">{summary['failed']}</div>
      </div>
      <div class="card">
        <div class="card-title">Max Latency</div>
        <div class="card-value">{max_latency:.2f} µs</div>
      </div>
    </div>

    <div class="chart-container">
      <div class="section-title">Execution Latency Distribution (Microseconds)</div>
      {svg_content}
    </div>

    <div class="section-title">Detailed Microkernel Test Assertions</div>
    <table>
      <thead>
        <tr>
          <th>Test Name</th>
          <th>Status</th>
          <th>Measured Latency</th>
          <th>Clock Cycles</th>
          <th>Diagnostics / Failure Context</th>
        </tr>
      </thead>
      <tbody>
        {''.join(table_rows)}
      </tbody>
    </table>

    <footer>
      Generated by <strong>qnx-flow</strong> &bull; QNX Global Hackathon 2026
    </footer>
  </div>
</body>
</html>"""

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)
    if not quiet:
        print(f"[qnx-flow] Exported interactive HTML report to {output_path}")

