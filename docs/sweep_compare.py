#!/usr/bin/env python3
"""Generate a deterministic 1280x720 SVG comparing TCG and KVM v2 CPU sensitivity sweeps."""
import argparse
import json
import re
import sys
from xml.sax.saxutils import escape

SERIES_COLORS = ("#2563eb", "#dc2626", "#059669", "#7c3aed", "#0891b2")


def _series_label(results: dict, path: str) -> str:
    env = results.get("environment") or {}
    accel = (env.get("accelerator") or "").lower()
    log_path = (results.get("log_path") or "").lower()
    src = f"{path.lower()} {log_path}"
    if "tcg" in accel or "emulated" in accel:
        return "TCG (emulated)"
    if "kvm" in accel:
        if "run1" in src or env.get("git_commit") == "unknown":
            return "KVM run 1"
        if "run2" in src:
            return "KVM run 2"
        return "KVM"
    if "run1" in src:
        return "KVM run 1"
    if "run2" in src:
        return "KVM run 2"
    return "TCG (emulated)"


def _short_tag(label: str) -> str:
    if label == "TCG (emulated)":
        return "TCG"
    if label == "KVM run 1":
        return "KVM1"
    if label == "KVM run 2":
        return "KVM2"
    return label


def generate_compare_svg(series_inputs) -> str:
    width, height = 1280, 720
    left, top, right, bottom = 140, 120, 1140, 600
    plot_w = right - left
    plot_h = bottom - top

    v_min, v_max = 1.00, 1.30
    span = v_max - v_min

    def px(val: float) -> float:
        return left + ((val - v_min) / span) * plot_w

    def py(val: float) -> float:
        return bottom - ((val - v_min) / span) * plot_h

    parsed_series = []
    for idx, (path, data) in enumerate(series_inputs):
        label = _series_label(data, path)
        pts = {}
        for name, res in (data.get("verdicts") or {}).items():
            m = re.match(r"^v2_cpu_(\d+)pct$", name)
            if m:
                pct = int(m.group(1))
                pts[pct] = (1.0 + pct / 100.0, float(res["median_ratio"]))
        if not pts:
            raise ValueError(f"No v2_cpu_*pct cases found in {path}")
        parsed_series.append((idx, label, SERIES_COLORS[idx % len(SERIES_COLORS)], pts))

    all_pcts = sorted({pct for _, _, _, pts in parsed_series for pct in pts})

    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
        f'  <rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'  <rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" fill="#f8fafc" stroke="#cbd5e1" stroke-width="1.5"/>',
        '  <text x="640" y="52" text-anchor="middle" font-size="25" font-weight="700" fill="#0f172a">v2 CPU Sensitivity Sweep: TCG (emulated) vs. KVM (nested virtualisation)</text>',
        '  <text x="640" y="84" text-anchor="middle" font-size="15" fill="#475569">Same-boot A/B on QNX Neutrino 8.0, n = 200 pairs per case (designed vs. measured median ratio)</text>',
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

    y_thresh = py(1.10)
    lines.append(f'  <line x1="{left}" y1="{y_thresh:.1f}" x2="{right}" y2="{y_thresh:.1f}" stroke="#d97706" stroke-width="2" stroke-dasharray="8 6"/>')
    lines.append(f'  <text x="{right - 10}" y="{y_thresh - 10:.1f}" text-anchor="end" font-size="14" font-weight="600" fill="#b45309">10% regression threshold (1.100x)</text>')

    lines.append(f'  <line x1="{px(1.00):.1f}" y1="{py(1.00):.1f}" x2="{px(1.30):.1f}" y2="{py(1.30):.1f}" stroke="#64748b" stroke-width="2" stroke-dasharray="5 5"/>')
    lines.append(f'  <text x="{px(1.275):.1f}" y="{py(1.292):.1f}" text-anchor="middle" font-size="13" font-weight="600" fill="#475569">y = x (ideal)</text>')

    n_series = len(parsed_series)
    for idx, label, color, pts in parsed_series:
        x_off = (idx - (n_series - 1) / 2.0) * 6.0
        ordered = [pts[p] for p in sorted(pts)]
        poly_pts = " ".join(f"{px(d) + x_off:.1f},{py(m):.1f}" for d, m in ordered)
        lines.append(f'  <polyline fill="none" stroke="{color}" stroke-width="2.2" opacity="0.85" points="{poly_pts}"/>')

    for pct in all_pcts:
        designed = 1.0 + pct / 100.0
        cx_base = px(designed)
        cys = [py(pts[pct][1]) for _, _, _, pts in parsed_series if pct in pts]
        min_cy, max_cy = min(cys), max(cys)

        # Place label stack cleanly above or below each designed point to avoid collisions
        above_set = {5, 12, 20}
        place_above = pct in above_set

        for idx, label, color, pts in parsed_series:
            if pct not in pts:
                continue
            _, measured = pts[pct]
            x_off = (idx - (n_series - 1) / 2.0) * 6.0
            cx = cx_base + x_off
            cy = py(measured)
            lines.append(f'  <circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.5" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')

        # Stack text rows in series order
        stack_items = [
            (idx, label, color, pts[pct][1])
            for idx, label, color, pts in parsed_series
            if pct in pts
        ]
        line_h = 17.0
        if place_above:
            start_y = min_cy - 18.0 - (len(stack_items) - 1) * line_h
        else:
            start_y = max_cy + 24.0

        for row_i, (_, label, color, measured) in enumerate(stack_items):
            ly = start_y + row_i * line_h
            tag = _short_tag(label)
            anchor = "end" if place_above else "start"
            lx = cx_base - 8.0 if place_above else cx_base + 10.0
            lines.append(
                f'  <text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" font-size="13" font-weight="600" fill="{color}">'
                f'{escape(tag)}: {measured:.3f}x</text>'
            )

    # Axis titles & Legend
    lines.append(f'  <text x="{(left + right) / 2:.1f}" y="672" text-anchor="middle" font-size="17" font-weight="600" fill="#0f172a">Designed CPU Work Multiplier (baseline = 20,000 loop iterations)</text>')
    lines.append(f'  <text x="42" y="{(top + bottom) / 2:.1f}" text-anchor="middle" font-size="17" font-weight="600" fill="#0f172a" transform="rotate(-90 42 {(top + bottom) / 2:.1f})">Measured Median Ratio (B / A)</text>')

    lines.append(f'  <rect x="160" y="136" width="230" height="{24 + 26 * n_series}" rx="6" fill="#ffffff" fill-opacity="0.92" stroke="#cbd5e1" stroke-width="1"/>')
    for idx, label, color, _ in parsed_series:
        ly = 160 + idx * 26
        lines.append(f'  <line x1="176" y1="{ly - 4}" x2="202" y2="{ly - 4}" stroke="{color}" stroke-width="2.5"/>')
        lines.append(f'  <circle cx="189" cy="{ly - 4}" r="5" fill="{color}" stroke="#ffffff" stroke-width="1.5"/>')
        lines.append(f'  <text x="212" y="{ly}" font-size="14" font-weight="600" fill="#0f172a">{escape(label)}</text>')

    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare TCG and KVM v2 CPU sensitivity sweeps in an SVG chart.")
    parser.add_argument("results", nargs="+", help="Paths to results.json files")
    args = parser.parse_args()

    series_inputs = []
    for path in args.results:
        with open(path, "r", encoding="utf-8") as f:
            series_inputs.append((path, json.load(f)))

    sys.stdout.write(generate_compare_svg(series_inputs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
