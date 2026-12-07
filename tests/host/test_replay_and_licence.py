"""Steering replay, architecture diagram and licence hygiene (brief 11, 2026-12-08).

Why:
  * The demo's lock waits are microseconds: invisible to a viewer. A slowed-down replay of two steering
    wheels (A = old code, B = new code), driven only by one run's real samples, makes the regression
    visible. The slow-down factor is always on screen, so nothing is faked.
  * action.yml still describes the pre-pivot product ("assert real-time latency budgets").
  * QNX ruled on section 4.6(i) of the non-commercial licence (Devpost discussion, ~2026-11-28):
    entries may publish performance of their own software, not evaluations of QNX-provided software.
    `qnx-flow bench` measures QNX's own IPC, so its results are local-only and never published.

Contract:
  examples/viz/steer_replay.py <log> [--case NAME] [--slow N] prints one self-contained HTML page:
    * deterministic; no external scripts, stylesheets or URLs;
    * a <script type="application/json" id="replay-data"> block holding case, slow, accel_label,
      a_us and b_us: every A and B sample of that case, in log order, converted with the agent's
      cps (us = cycles / cps * 1e6, rounded to 2 decimals);
    * visible text "Time slowed N×" (N with thousands separators), "A (old)", "B (new)", the case
      name and the accelerator label from <log>.env.json (tcg -> "QEMU (emulated)",
      kvm -> "QEMU KVM (nested virtualisation)"); no assumed deadline ("budget") anywhere;
    * defaults: --case steer_refactor_semaphore, --slow 2000; an unknown case exits non-zero.
  docs/replay/steer-replay-tcg.html is the committed output for examples/logs/2026-11-27-tcg.log,
    and README.md links it.
  docs/img/architecture.svg (copied from the approved draft) is shown in README.md.
  action.yml's top-level description talks about regressions, not budgets.
  README.md and JUDGE.md say bench results are "not published"; the codelab's sample report holds
    no measured microseconds; no doc states that one QNX primitive is slower than another.
"""
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402

TCG_LOG = "examples/logs/2026-11-27-tcg.log"
KVM_LOG = "examples/logs/kvm/run2/steer.log"
SCRIPT = "examples/viz/steer_replay.py"


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def replay(*args):
    return subprocess.run([sys.executable, SCRIPT, *args], cwd=ROOT, capture_output=True, text=True)


def data_block(html):
    m = re.search(r'<script type="application/json" id="replay-data">(.*?)</script>', html, re.S)
    return json.loads(m.group(1)) if m else None


def expected_us(log, case):
    with open(os.path.join(ROOT, log), encoding="utf-8", errors="replace") as f:
        rep = parse_serial(f)
    cps = float(rep["agent"]["cps"])
    s = rep["ab_samples"][case]
    return ([round(c / cps * 1e6, 2) for c in s["A"]], [round(c / cps * 1e6, 2) for c in s["B"]])


class ReplayTests(unittest.TestCase):
    def test_uses_the_logs_real_samples(self):
        proc = replay(TCG_LOG)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        d = data_block(proc.stdout)
        self.assertIsNotNone(d, "missing replay-data JSON block")
        a, b = expected_us(TCG_LOG, "steer_refactor_semaphore")
        self.assertEqual(d["case"], "steer_refactor_semaphore")
        self.assertEqual(d["slow"], 2000)
        self.assertEqual(d["a_us"], a)
        self.assertEqual(d["b_us"], b)
        self.assertEqual(len(a), 40)

    def test_visible_labels(self):
        html = replay(TCG_LOG).stdout
        for text in ("Time slowed 2,000×", "A (old)", "B (new)", "steer_refactor_semaphore", "QEMU (emulated)"):
            self.assertIn(text, html)
        self.assertNotIn("budget", html.lower())
        self.assertEqual(data_block(html)["accel_label"], "QEMU (emulated)")

    def test_kvm_label_case_and_slow_options(self):
        proc = replay(KVM_LOG, "--case", "steer_ctl_same", "--slow", "500")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        d = data_block(proc.stdout)
        a, b = expected_us(KVM_LOG, "steer_ctl_same")
        self.assertEqual((d["case"], d["slow"], d["a_us"], d["b_us"]), ("steer_ctl_same", 500, a, b))
        self.assertIn("QEMU KVM (nested virtualisation)", proc.stdout)
        self.assertIn("Time slowed 500×", proc.stdout)
        self.assertNotIn("QEMU (emulated)", proc.stdout)

    def test_self_contained_and_deterministic(self):
        html = replay(TCG_LOG).stdout
        self.assertEqual(html, replay(TCG_LOG).stdout)
        self.assertTrue(html.lstrip().lower().startswith("<!doctype html>"))
        self.assertNotRegex(html, r"https?://")
        self.assertNotRegex(html, r"<script[^>]*\bsrc=")
        self.assertNotRegex(html, r"<link[^>]*\bhref=")

    def test_unknown_case_fails(self):
        proc = replay(TCG_LOG, "--case", "no_such_case")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.strip(), "")

    def test_committed_page_matches_and_is_linked(self):
        self.assertEqual(read("docs/replay/steer-replay-tcg.html"), replay(TCG_LOG).stdout)
        self.assertIn("docs/replay/steer-replay-tcg.html", read("README.md"))


class ArchitectureDiagramTests(unittest.TestCase):
    def test_diagram_committed_and_shown(self):
        svg = read("docs/img/architecture.svg")
        self.assertTrue(svg.lstrip().startswith("<svg"))
        for text in ("exit 0 = merge", "exit 1 = blocked", "SCHED_FIFO 60", "MsgSend", "/dev/qnxflow"):
            self.assertIn(text, svg)
        self.assertNotIn("JUnit", svg)
        self.assertIn("docs/img/architecture.svg", read("README.md"))


class ActionDescriptionTests(unittest.TestCase):
    def test_describes_regressions_not_budgets(self):
        m = re.search(r"(?m)^description:\s*(.+)$", read("action.yml"))
        self.assertIsNotNone(m)
        desc = m.group(1).lower()
        self.assertNotIn("budget", desc)
        self.assertIn("regression", desc)


class LicenceHygieneTests(unittest.TestCase):
    def test_bench_results_marked_not_published(self):
        for doc in ("README.md", "JUDGE.md"):
            lines = [l.lower() for l in read(doc).splitlines()]
            self.assertTrue(any("bench" in l and "not published" in l for l in lines),
                            f"{doc}: no line says bench results are not published")

    def test_codelab_sample_has_no_measured_microseconds(self):
        self.assertNotRegex(read("codelab/README.md"), r"\d+\.\d+\s*µs")

    def test_no_claim_that_a_qnx_primitive_is_slower(self):
        bad = re.compile(r"semaphores? (is|are) slower|mutex(es)? (is|are) faster|"
                         r"slower than (a |the )?mutex|faster than (a |the )?semaphore", re.I)
        for doc in ("README.md", "JUDGE.md", "DEVPOST.md", "codelab/README.md"):
            for line in read(doc).splitlines():
                self.assertNotRegex(line, bad, f"{doc}: {line[:120]}")


if __name__ == "__main__":
    unittest.main()
