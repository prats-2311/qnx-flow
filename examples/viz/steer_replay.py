#!/usr/bin/env python3
"""Generate a self-contained HTML steering-wheel replay from a qnx-flow serial log."""
import argparse
import html
import json
import os
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402

_ACCEL_LABELS = {
    "tcg": "QEMU (emulated)",
    "kvm": "QEMU KVM (nested virtualisation)",
}


def _read_sidecar(log_path: str) -> Tuple[str, Optional[str]]:
    env_path = f"{log_path}.env.json"
    if not os.path.isfile(env_path):
        return "accelerator unknown", None
    try:
        with open(env_path, "r", encoding="utf-8") as f:
            env = json.load(f)
    except (OSError, json.JSONDecodeError):
        return "accelerator unknown", None
    accel = env.get("accel")
    label = _ACCEL_LABELS.get(accel, "accelerator unknown")
    git_commit = env.get("git_commit")
    return label, str(git_commit) if git_commit else None


def _rel_log_path(log_path: str) -> str:
    abs_log = os.path.abspath(log_path)
    try:
        rel = os.path.relpath(abs_log, ROOT)
    except ValueError:
        return os.path.basename(log_path)
    if rel.startswith(".."):
        return os.path.basename(log_path)
    return rel.replace("\\", "/")


def load_replay_data(log_path: str, case_name: str, slow: int) -> Dict[str, Any]:
    if slow <= 0:
        raise ValueError(f"--slow must be a positive integer, got {slow}")
    if not os.path.isfile(log_path):
        raise FileNotFoundError(f"Serial log not found: {log_path}")

    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        report = parse_serial(f)

    raw_cps = (report.get("agent") or {}).get("cps")
    try:
        cps = float(raw_cps) if raw_cps is not None else 0.0
    except ValueError:
        cps = 0.0
    if cps <= 0.0:
        raise ValueError(f"Missing positive cps in serial log: {log_path}")

    ab_samples = report.get("ab_samples") or {}
    if case_name not in ab_samples:
        available = ", ".join(sorted(ab_samples.keys())) or "(none)"
        raise KeyError(f"Unknown case {case_name!r} in {log_path}; available: {available}")

    case_data = ab_samples[case_name]
    raw_a: List[int] = case_data.get("A") or []
    raw_b: List[int] = case_data.get("B") or []
    if not raw_a or not raw_b:
        raise ValueError(f"Case {case_name!r} is missing A or B samples")

    a_us = [round(c / cps * 1e6, 2) for c in raw_a]
    b_us = [round(c / cps * 1e6, 2) for c in raw_b]

    accel_label, git_commit = _read_sidecar(log_path)
    payload: Dict[str, Any] = {
        "case": case_name,
        "slow": slow,
        "accel_label": accel_label,
        "a_us": a_us,
        "b_us": b_us,
        "source_log": _rel_log_path(log_path),
    }
    if git_commit:
        payload["git_commit"] = git_commit
    return payload


def _panel_svg(prefix: str, accent: str) -> str:
    return f"""<svg class="rig-svg" viewBox="0 0 520 360" aria-label="Steering wheel and top-down road wheels">
  <defs>
    <marker id="{prefix}-arrow" viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0,1 L9,5 L0,9 z" fill="{accent}"/>
    </marker>
  </defs>

  <!-- Driver steering wheel -->
  <text x="260" y="20" text-anchor="middle" font-size="12" font-weight="600" fill="#8b949e" letter-spacing="0.08em">STEERING WHEEL (SHARED DRIVER INPUT)</text>
  <path d="M 192 94 A 68 68 0 0 1 328 94" fill="none" stroke="#30363d" stroke-width="2" stroke-dasharray="4 4"/>
  <line x1="260" y1="22" x2="260" y2="30" stroke="#484f58" stroke-width="2"/>
  <text x="184" y="98" text-anchor="end" font-size="11" fill="#6e7681">-30°</text>
  <text x="336" y="98" text-anchor="start" font-size="11" fill="#6e7681">+30°</text>

  <g id="{prefix}-wheel" transform="translate(260 94) rotate(0)">
    <circle cx="0" cy="0" r="52" fill="#0d1117" stroke="#30363d" stroke-width="10"/>
    <circle cx="0" cy="0" r="52" fill="none" stroke="#c9d1d9" stroke-width="2"/>
    <rect x="-5" y="-57" width="10" height="12" rx="3" fill="#58a6ff"/>
    <line x1="-47" y1="-6" x2="47" y2="-6" stroke="#8b949e" stroke-width="7" stroke-linecap="round"/>
    <line x1="0" y1="4" x2="0" y2="47" stroke="#8b949e" stroke-width="7" stroke-linecap="round"/>
    <circle cx="0" cy="0" r="14" fill="#21262d" stroke="#58a6ff" stroke-width="2"/>
  </g>
  <text id="{prefix}-wheel-deg" x="396" y="99" text-anchor="start" font-size="16" font-weight="700" fill="#f0f6fc" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">0.0°</text>

  <!-- Steering column + replay wait indicator -->
  <clipPath id="{prefix}-wait-clip">
    <rect x="150" y="168" width="220" height="26" rx="13"/>
  </clipPath>
  <line x1="260" y1="150" x2="260" y2="203" stroke="#30363d" stroke-width="3" stroke-dasharray="5 4"/>
  <rect x="148" y="166" width="224" height="30" rx="15" fill="#0d1117" stroke="#30363d" stroke-width="1.5"/>
  <rect id="{prefix}-wait-fill" x="150" y="168" width="0" height="26" fill="{accent}" opacity="0.32" clip-path="url(#{prefix}-wait-clip)"/>
  <text id="{prefix}-wait-text" x="260" y="185" text-anchor="middle" font-size="12" font-weight="600" fill="#c9d1d9" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">lock wait: 0.0 ms</text>

  <!-- Top-down road wheels -->
  <text x="260" y="218" text-anchor="middle" font-size="12" font-weight="600" fill="#8b949e" letter-spacing="0.08em">ROAD WHEELS (TOP-DOWN VIEW)</text>
  <rect x="122" y="232" width="276" height="114" rx="22" fill="#0d1117" stroke="#21262d" stroke-width="2"/>
  <line x1="175" y1="289" x2="345" y2="289" stroke="#484f58" stroke-width="6" stroke-linecap="round"/>
  <circle cx="260" cy="289" r="6" fill="#6e7681"/>

  <!-- Left wheel (ghost target + actual) -->
  <g id="{prefix}-ghost-l" transform="translate(175 289) rotate(0)" opacity="0.32">
    <rect x="-15" y="-36" width="30" height="72" rx="7" fill="none" stroke="#58a6ff" stroke-width="2" stroke-dasharray="4 3"/>
  </g>
  <g id="{prefix}-road-l" transform="translate(175 289) rotate(0)">
    <rect x="-15" y="-36" width="30" height="72" rx="7" fill="#21262d" stroke="{accent}" stroke-width="2.5"/>
    <line x1="0" y1="24" x2="0" y2="-28" stroke="{accent}" stroke-width="3" marker-end="url(#{prefix}-arrow)"/>
  </g>

  <!-- Right wheel (ghost target + actual) -->
  <g id="{prefix}-ghost-r" transform="translate(345 289) rotate(0)" opacity="0.32">
    <rect x="-15" y="-36" width="30" height="72" rx="7" fill="none" stroke="#58a6ff" stroke-width="2" stroke-dasharray="4 3"/>
  </g>
  <g id="{prefix}-road-r" transform="translate(345 289) rotate(0)">
    <rect x="-15" y="-36" width="30" height="72" rx="7" fill="#21262d" stroke="{accent}" stroke-width="2.5"/>
    <line x1="0" y1="24" x2="0" y2="-28" stroke="{accent}" stroke-width="3" marker-end="url(#{prefix}-arrow)"/>
  </g>

  <text id="{prefix}-road-deg" x="260" y="334" text-anchor="middle" font-size="14" font-weight="700" fill="{accent}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">wheels: 0.0°</text>
</svg>"""


def render_html(payload: Dict[str, Any]) -> str:
    case_escaped = html.escape(payload["case"])
    slow_str = f"{payload['slow']:,}"
    accel_escaped = html.escape(payload["accel_label"])
    emulated_note = ""
    if payload["accel_label"] == "QEMU (emulated)":
        emulated_note = '<div class="emulated-note">emulated timing: compare A with B, not absolute times</div>'

    json_str = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    svg_a = _panel_svg("a", "#3fb950")
    svg_b = _panel_svg("b", "#f85149")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>qnx-flow steering replay · {case_escaped}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    height: 100%;
    background: #0d1117;
    color: #f0f6fc;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
    overflow: hidden;
  }}
  .page {{
    height: 100vh;
    max-width: 1280px;
    margin: 0 auto;
    padding: 14px 22px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 10px 18px;
  }}
  .title-block {{
    display: flex;
    flex-direction: column;
    gap: 3px;
  }}
  .slow-banner {{
    font-size: 28px;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #ffa657;
    line-height: 1.1;
  }}
  .meta-line {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    font-size: 14px;
    color: #c9d1d9;
  }}
  .pill {{
    background: #21262d;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 2px 8px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 13px;
    color: #79c0ff;
  }}
  .accel-pill {{
    color: #f0f6fc;
    font-family: inherit;
    font-weight: 600;
  }}
  .emulated-note {{
    font-size: 12px;
    color: #8b949e;
  }}
  .controls {{
    display: flex;
    align-items: center;
    gap: 10px;
    flex-shrink: 0;
  }}
  button {{
    background: #21262d;
    color: #f0f6fc;
    border: 1px solid #30363d;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }}
  button:hover {{
    background: #30363d;
    border-color: #8b949e;
  }}
  button.primary {{
    background: #1f6feb;
    border-color: #388bfd;
  }}
  button.primary:hover {{
    background: #388bfd;
  }}
  .shortcut-hint {{
    font-size: 12px;
    color: #8b949e;
    margin-left: 4px;
  }}
  .driver-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 10px;
    padding: 7px 16px;
    font-size: 14px;
    color: #c9d1d9;
  }}
  .driver-bar strong {{
    color: #58a6ff;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  .panels {{
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18px;
  }}
  .panel {{
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 12px 16px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-height: 0;
  }}
  .panel-a {{ border-top: 3px solid #3fb950; }}
  .panel-b {{ border-top: 3px solid #f85149; }}
  .panel-head {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
  }}
  .panel-title {{
    font-size: 22px;
    font-weight: 800;
  }}
  .panel-a .panel-title {{ color: #3fb950; }}
  .panel-b .panel-title {{ color: #f85149; }}
  .state-badge {{
    font-size: 13px;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 999px;
    background: #21262d;
    color: #8b949e;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  .state-badge.synced {{
    background: rgba(63, 185, 80, 0.16);
    color: #3fb950;
  }}
  .state-badge.lagging {{
    background: rgba(248, 81, 73, 0.2);
    color: #ff7b72;
  }}
  .rig-wrap {{
    flex: 1;
    min-height: 0;
    display: flex;
    align-items: center;
    justify-content: center;
  }}
  .rig-svg {{
    width: 100%;
    height: 100%;
    max-height: 400px;
  }}
  .panel-foot {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    border-top: 1px solid #21262d;
    padding-top: 10px;
    gap: 12px;
  }}
  .sample-idx {{
    font-size: 16px;
    font-weight: 600;
    color: #c9d1d9;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  .sample-us {{
    font-size: 26px;
    font-weight: 800;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
  .panel-a .sample-us {{ color: #3fb950; }}
  .panel-b .sample-us {{ color: #ff7b72; }}
  .sample-replay {{
    font-size: 13px;
    color: #8b949e;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  }}
</style>
</head>
<body>
<div class="page">
  <header class="header">
    <div class="title-block">
      <div class="slow-banner">Time slowed {slow_str}×</div>
      <div class="meta-line">
        <span class="pill">{case_escaped}</span>
        <span class="pill accel-pill">{accel_escaped}</span>
      </div>
      {emulated_note}
    </div>
    <div class="controls">
      <button id="btn-play" class="primary" type="button">Pause</button>
      <button id="btn-restart" type="button">Restart</button>
      <span class="shortcut-hint">Space: Play/Pause · R: Restart</span>
    </div>
  </header>

  <div class="driver-bar">
    <span>Shared driver command: <strong id="driver-target">+30°</strong></span>
    <span>Same input sent to A and B; road wheels respond after each run's measured lock wait × {slow_str}</span>
  </div>

  <main class="panels">
    <section class="panel panel-a">
      <div class="panel-head">
        <h2 class="panel-title">A (old)</h2>
        <span id="a-badge" class="state-badge synced">SYNCED</span>
      </div>
      <div class="rig-wrap">{svg_a}</div>
      <div class="panel-foot">
        <span id="a-sample" class="sample-idx">Sample 1 / {len(payload['a_us'])}</span>
        <span id="a-us" class="sample-us">{payload['a_us'][0]:.2f} µs</span>
        <span id="a-replay" class="sample-replay">wait {payload['a_us'][0] * payload['slow'] / 1000:.1f} ms</span>
      </div>
    </section>

    <section class="panel panel-b">
      <div class="panel-head">
        <h2 class="panel-title">B (new)</h2>
        <span id="b-badge" class="state-badge synced">SYNCED</span>
      </div>
      <div class="rig-wrap">{svg_b}</div>
      <div class="panel-foot">
        <span id="b-sample" class="sample-idx">Sample 1 / {len(payload['b_us'])}</span>
        <span id="b-us" class="sample-us">{payload['b_us'][0]:.2f} µs</span>
        <span id="b-replay" class="sample-replay">wait {payload['b_us'][0] * payload['slow'] / 1000:.1f} ms</span>
      </div>
    </section>
  </main>
</div>

<script type="application/json" id="replay-data">{json_str}</script>
<script>
(function () {{
  const data = JSON.parse(document.getElementById("replay-data").textContent);
  const count = Math.min(data.a_us.length, data.b_us.length);
  const aDelaysMs = data.a_us.map(function (us) {{ return us * data.slow / 1000; }});
  const bDelaysMs = data.b_us.map(function (us) {{ return us * data.slow / 1000; }});
  const rampMs = 180;
  const maxDelayMs = Math.max.apply(null, aDelaysMs.concat(bDelaysMs).concat([0]));
  const stepMs = Math.max(1050, Math.ceil(maxDelayMs) + rampMs + 260);

  let playing = true;
  let elapsedMs = 0;
  let lastFrameTs = null;

  const btnPlay = document.getElementById("btn-play");
  const btnRestart = document.getElementById("btn-restart");
  const driverTargetEl = document.getElementById("driver-target");

  function easeInOut(u) {{
    return u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
  }}

  function moveTarget(moveIdx) {{
    return (moveIdx % 2 === 0) ? 30 : -30;
  }}

  function moveFrom(moveIdx) {{
    return (moveIdx === 0) ? 0 : moveTarget(moveIdx - 1);
  }}

  function fmtDeg(deg) {{
    const sign = deg > 0.05 ? "+" : "";
    return sign + deg.toFixed(1) + "°";
  }}

  function evalArm(delaysMs, usArr, moveIdx, stepLocalMs) {{
    const sampleIdx = moveIdx % count;
    const delayMs = delaysMs[sampleIdx];
    const fromDeg = moveFrom(moveIdx);
    const toDeg = moveTarget(moveIdx);
    let roadDeg = toDeg;
    let waitFrac = 1;
    let waiting = false;

    if (stepLocalMs < delayMs) {{
      roadDeg = fromDeg;
      waitFrac = delayMs > 0 ? Math.min(1, stepLocalMs / delayMs) : 1;
      waiting = true;
    }} else if (stepLocalMs < delayMs + rampMs) {{
      const u = (stepLocalMs - delayMs) / rampMs;
      roadDeg = fromDeg + (toDeg - fromDeg) * easeInOut(u);
      waitFrac = 1;
    }}

    return {{
      sampleIdx: sampleIdx,
      us: usArr[sampleIdx],
      delayMs: delayMs,
      roadDeg: roadDeg,
      waitFrac: waitFrac,
      waiting: waiting
    }};
  }}

  function updatePanel(prefix, arm, driverDeg) {{
    document.getElementById(prefix + "-wheel").setAttribute(
      "transform", "translate(260 94) rotate(" + driverDeg.toFixed(2) + ")"
    );
    document.getElementById(prefix + "-wheel-deg").textContent = fmtDeg(driverDeg);

    document.getElementById(prefix + "-ghost-l").setAttribute(
      "transform", "translate(175 289) rotate(" + driverDeg.toFixed(2) + ")"
    );
    document.getElementById(prefix + "-ghost-r").setAttribute(
      "transform", "translate(345 289) rotate(" + driverDeg.toFixed(2) + ")"
    );
    document.getElementById(prefix + "-road-l").setAttribute(
      "transform", "translate(175 289) rotate(" + arm.roadDeg.toFixed(2) + ")"
    );
    document.getElementById(prefix + "-road-r").setAttribute(
      "transform", "translate(345 289) rotate(" + arm.roadDeg.toFixed(2) + ")"
    );
    document.getElementById(prefix + "-road-deg").textContent = "wheels: " + fmtDeg(arm.roadDeg);

    document.getElementById(prefix + "-wait-fill").setAttribute(
      "width", (220 * arm.waitFrac).toFixed(1)
    );
    document.getElementById(prefix + "-wait-text").textContent =
      "lock wait: " + arm.delayMs.toFixed(1) + " ms";

    document.getElementById(prefix + "-sample").textContent =
      "Sample " + (arm.sampleIdx + 1) + " / " + count;
    document.getElementById(prefix + "-us").textContent = arm.us.toFixed(2) + " µs";
    document.getElementById(prefix + "-replay").textContent =
      "wait " + arm.delayMs.toFixed(1) + " ms";

    const diff = Math.abs(driverDeg - arm.roadDeg);
    const badge = document.getElementById(prefix + "-badge");
    if (diff > 1.5 || arm.waiting) {{
      badge.textContent = "LAG " + diff.toFixed(0) + "°";
      badge.className = "state-badge lagging";
    }} else {{
      badge.textContent = "SYNCED";
      badge.className = "state-badge synced";
    }}
  }}

  function render() {{
    const moveIdx = Math.floor(elapsedMs / stepMs);
    const stepLocalMs = elapsedMs - moveIdx * stepMs;
    const fromDeg = moveFrom(moveIdx);
    const toDeg = moveTarget(moveIdx);
    const driverDeg = stepLocalMs < rampMs
      ? fromDeg + (toDeg - fromDeg) * easeInOut(stepLocalMs / rampMs)
      : toDeg;

    driverTargetEl.textContent = (toDeg > 0 ? "+30°" : "-30°") +
      " (move " + ((moveIdx % count) + 1) + "/" + count + ")";

    updatePanel("a", evalArm(aDelaysMs, data.a_us, moveIdx, stepLocalMs), driverDeg);
    updatePanel("b", evalArm(bDelaysMs, data.b_us, moveIdx, stepLocalMs), driverDeg);
  }}

  function tick(ts) {{
    if (lastFrameTs !== null && playing) {{
      elapsedMs += Math.min(100, ts - lastFrameTs);
    }}
    lastFrameTs = ts;
    render();
    window.requestAnimationFrame(tick);
  }}

  function togglePlay() {{
    playing = !playing;
    btnPlay.textContent = playing ? "Pause" : "Play";
  }}

  function restart() {{
    elapsedMs = 0;
    lastFrameTs = null;
    render();
  }}

  btnPlay.addEventListener("click", togglePlay);
  btnRestart.addEventListener("click", restart);

  window.addEventListener("keydown", function (e) {{
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.code === "Space") {{
      e.preventDefault();
      togglePlay();
    }} else if (e.key === "r" || e.key === "R") {{
      e.preventDefault();
      restart();
    }}
  }});

  render();
  window.requestAnimationFrame(tick);
}})();
</script>
</body>
</html>
"""


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render a self-contained HTML steering-wheel replay from a qnx-flow serial log."
    )
    parser.add_argument("log", help="Path to saved QNX serial log")
    parser.add_argument("--case", default="steer_refactor_semaphore", help="A/B case name (default: steer_refactor_semaphore)")
    parser.add_argument("--slow", type=int, default=2000, help="Slow-motion multiplier (default: 2000)")
    args = parser.parse_args(argv)

    try:
        payload = load_replay_data(args.log, args.case, args.slow)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    sys.stdout.write(render_html(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
