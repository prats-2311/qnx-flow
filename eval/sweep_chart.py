#!/usr/bin/env python3
"""Generate a deterministic 1280x720 SVG chart of the v2 CPU sensitivity sweep."""
import argparse
import json
import os
import re
import sys
from xml.sax.saxutils import escape


def generate_sweep_svg(results: dict) -> str:
    verdicts = results.get("verdicts", {})
    points = []
    for name, res in verdicts.items():
        m = re.match(r"^v2_cpu_(\d+)pct$", name)
        if not m:
            continue
        pct = int(m.group(1))
        designed = 1.0 + pct / 100.0
        measured = float(res["median_ratio"])
        verdict = res.get("verdict", "PAR")
        points.append((pct, designed, measured, verdict, name))

    points.sort(key=lambda item: item[0])
    if not points:
        raise ValueError("No v2_cpu_*pct cases found in verdicts")

    width, height = 1280, 720
    left, top, right, bottom = 140, 120, 1140, 600
    plot_w = right - left
    plot_h = bottom - top

    v_min = 1.00
    v_max = 1.30
    span = v_max - v_min

    def px(val: float) -> float:
        return left + ((val - v_min) / span) * plot_w

    def py(val: float) -> float:
        return bottom - ((val - v_min) / span) * plot_h

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
        f'  <rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'  <rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
        '  <text x="640" y="52" text-anchor="middle" font-size="26" font-weight="700" fill="#0f172a">v2 CPU Sensitivity Sweep: Designed vs. Measured Median Ratio</text>',
        '  <text x="640" y="84" text-anchor="middle" font-size="16" fill="#475569">Same-boot A/B on QNX Neutrino 8.0 under QEMU TCG (emulated), n = 200 pairs per case</text>',
    ]

    ticks = [1.00, 1.05, 1.10, 1.15, 1.20, 1.25, 1.30]
    for tv in ticks:
        tx = px(tv)
        ty = py(tv)
        pct_lbl = int(round((tv - 1.0) * 100))
        lines.append(f'  <line x1="{tx:.1f}" y1="{top}" x2="{tx:.1f}" y2="{bottom}" stroke="#e2e8f0" stroke-width="1"/>')
        lines.append(f'  <line x1="{left}" y1="{ty:.1f}" x2="{right}" y2="{ty:.1f}" stroke="#e2e8f0" stroke-width="1"/>')
        lines.append(f'  <text x="{tx:.1f}" y="{bottom + 26}" text-anchor="middle" font-size="14" fill="#334155">+{pct_lbl}% ({tv:.2f}x)</text>')
        lines.append(f'  <text x="{left - 14}" y="{ty + 5:.1f}" text-anchor="end" font-size="14" fill="#334155">{tv:.2f}x</text>')

    # Threshold line (10% = 1.10x)
    y_thresh = py(1.10)
    lines.append(f'  <line x1="{left}" y1="{y_thresh:.1f}" x2="{right}" y2="{y_thresh:.1f}" stroke="#d97706" stroke-width="2" stroke-dasharray="8 6"/>')
    lines.append(f'  <text x="{right - 10}" y="{y_thresh - 10:.1f}" text-anchor="end" font-size="14" font-weight="600" fill="#b45309">10% regression threshold (1.100x)</text>')

    # y = x ideal reference line
    lines.append(f'  <line x1="{px(1.00):.1f}" y1="{py(1.00):.1f}" x2="{px(1.30):.1f}" y2="{py(1.30):.1f}" stroke="#64748b" stroke-width="2" stroke-dasharray="5 5"/>')
    lines.append(f'  <text x="{px(1.27):.1f}" y="{py(1.285):.1f}" text-anchor="middle" font-size="14" font-weight="600" fill="#475569">y = x (ideal)</text>')

    # Connecting polyline
    poly_pts = " ".join(f"{px(d):.1f},{py(m):.1f}" for _, d, m, _, _ in points)
    lines.append(f'  <polyline fill="none" stroke="#1e293b" stroke-width="2.5" points="{poly_pts}"/>')

    # Plotted data points + 3-decimal labels
    for pct, d, m, verdict, name in points:
        cx = px(d)
        cy = py(m)
        color = "#dc2626" if verdict == "REGRESSION" else "#2563eb"
        dy_lbl = -16 if pct % 2 == 0 else 26
        lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="7" fill="{color}" stroke="#ffffff" stroke-width="2"/>')
        lines.append(
            f'  <text x="{cx:.1f}" y="{cy + dy_lbl:.1f}" text-anchor="middle" font-size="14" font-weight="600" fill="#0f172a">'
            f'{escape(name)}: {m:.3f}x</text>'
        )

    # Axis titles & Legend
    lines.append(f'  <text x="{(left + right) / 2:.1f}" y="672" text-anchor="middle" font-size="17" font-weight="600" fill="#0f172a">Designed CPU Work Multiplier (baseline = 20,000 loop iterations)</text>')
    lines.append(f'  <text x="42" y="{(top + bottom) / 2:.1f}" text-anchor="middle" font-size="17" font-weight="600" fill="#0f172a" transform="rotate(-90 42 {(top + bottom) / 2:.1f})">Measured Median Ratio (B / A)</text>')
    lines.append('  <circle cx="170" cy="152" r="6" fill="#2563eb"/><text x="184" y="157" font-size="14" fill="#0f172a">PAR (below 10% threshold)</text>')
    lines.append('  <circle cx="170" cy="180" r="6" fill="#dc2626"/><text x="184" y="185" font-size="14" fill="#0f172a">REGRESSION (caught above 10% threshold)</text>')
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def main() -> int:
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    default_results = os.path.join(root, "eval", "v2", "results.json")
    parser = argparse.ArgumentParser(description="Generate v2 CPU sensitivity sweep SVG chart.")
    parser.add_argument("results", nargs="?", default=default_results, help="Path to eval v2 results.json")
    args = parser.parse_args()

    with open(args.results, "r", encoding="utf-8") as f:
        data = json.load(f)

    sys.stdout.write(generate_sweep_svg(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
