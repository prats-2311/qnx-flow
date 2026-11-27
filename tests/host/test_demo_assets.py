"""Video assets for the pitch must be real runs and real files, not staged screens.

From the pitch storyboard (brain hackathons/qnx/pitch.md, 2026-11-27) and its cold-viewer test:
  Broken   = a real diff (mutex -> semaphore) that passes a real functional test
  Verified = the A/B gate fails on it (exists: examples/logs/2026-11-27-tcg.log)
  Fixed    = the mutex version passes the gate, exit 0
  plus readable table headers, and a designed-vs-measured chart generated from eval/v2/results.json.

Contract:
  examples/steer/torque_mutex.c and examples/steer/torque_sem.c: the two lock strategies, textually
    parallel; `diff -u` between them changes at most 12 lines and shows pthread_mutex_* vs sem_*.
    examples/steer_by_wire_ab.c #includes both (the A/B demo uses them).
  examples/steer_by_wire_functional.c: QNX_RUN_TEST(test_torque_mutex_version) and
    QNX_RUN_TEST(test_torque_semaphore_version), checking the torque result, not timing;
    exactly one committed log in examples/logs/functional/ where both PASS and the report is complete.
  examples/steer_by_wire_fixed_ab.c: exactly one QNX_AB_CASE, steer_fix_mutex_restored (both arms mutex);
    exactly one committed log in examples/logs/fixed/ whose samples give PAR and whose agent check passes.
  The ab table header says "A (old)" and "B (new)" and prints "PAR = no significant change".
  eval/sweep_chart.py <results.json> prints an SVG identical to the committed docs/img/v2-sweep.svg,
    which shows each designed v2 cpu_sweep effect and its measured median ratio (3 decimals).
"""
import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.abharness import verdicts_from_samples  # noqa: E402
from src.agentcheck import agent_failures  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402

EX = os.path.join(ROOT, "examples")
LIVE = os.environ.get("QNX_FLOW_LIVE") == "1"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def one_log(sub):
    logs = glob.glob(os.path.join(EX, "logs", sub, "*.log"))
    assert len(logs) == 1, f"expected exactly one log in examples/logs/{sub}/, found {logs}"
    with open(logs[0], encoding="utf-8", errors="replace") as f:
        return parse_serial(f)


class RealDiffTests(unittest.TestCase):
    def test_diff_is_small_and_shows_the_swap(self):
        a, b = os.path.join(EX, "steer", "torque_mutex.c"), os.path.join(EX, "steer", "torque_sem.c")
        out = subprocess.run(["diff", "-u", a, b], capture_output=True, text=True).stdout
        changed = [l for l in out.splitlines() if l[:1] in "+-" and not l.startswith(("+++", "---"))]
        self.assertTrue(changed)
        self.assertLessEqual(len(changed), 12, "\n".join(changed))
        self.assertTrue(any("pthread_mutex" in l for l in changed if l.startswith("-")))
        self.assertTrue(any("sem_" in l for l in changed if l.startswith("+")))

    def test_ab_demo_uses_both_files(self):
        src = read(os.path.join(EX, "steer_by_wire_ab.c"))
        self.assertIn('steer/torque_mutex.c"', src)
        self.assertIn('steer/torque_sem.c"', src)


class FunctionalTestAsset(unittest.TestCase):
    def test_suite_tests_both_versions_functionally(self):
        src = read(os.path.join(EX, "steer_by_wire_functional.c"))
        for name in ("test_torque_mutex_version", "test_torque_semaphore_version"):
            self.assertRegex(src, rf"QNX_RUN_TEST\s*\([^,]+,\s*{name}\s*,")
        self.assertIn('steer/torque_mutex.c"', src)
        self.assertIn('steer/torque_sem.c"', src)

    def test_committed_log_shows_both_pass(self):
        r = one_log("functional")
        self.assertTrue(r["complete"])
        self.assertFalse(r["crashed"])
        status = {t["name"]: t["status"] for t in r["tests"]}
        self.assertEqual(status.get("test_torque_mutex_version"), "PASS")
        self.assertEqual(status.get("test_torque_semaphore_version"), "PASS")
        self.assertEqual(r["summary"]["failed"], 0)


class FixedRunAsset(unittest.TestCase):
    def test_fixed_suite_has_one_case(self):
        src = re.sub(r"#define[^\n]*", "", read(os.path.join(EX, "steer_by_wire_fixed_ab.c")))
        self.assertEqual(re.findall(r"QNX_AB_CASE(?:_HOOKS)?\s*\(\s*[^,]+,\s*(\w+)\s*,", src), ["steer_fix_mutex_restored"])

    def test_committed_log_is_par_with_good_agent(self):
        r = one_log("fixed")
        v = verdicts_from_samples(r["ab_samples"])
        self.assertEqual(v["steer_fix_mutex_restored"]["verdict"], "PAR")
        self.assertEqual(agent_failures(r, expected_cases=1), [])


class ReadableTableTests(unittest.TestCase):
    def test_header_names_old_and_new(self):
        payload = {"verdicts": {"c": {"verdict": "PAR", "baseline_median": 100.0, "candidate_median": 100.0,
                                      "median_ratio": 1.0, "p_value": 0.5}},
                   "agent": {}, "agent_failures": [], "exit_code": 0}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._print_ab_report(payload, {})
        text = out.getvalue()
        self.assertIn("A (old)", text)
        self.assertIn("B (new)", text)
        self.assertIn("PAR = no significant change", text)


class SweepChartTests(unittest.TestCase):
    def test_chart_is_generated_from_results(self):
        results = os.path.join(ROOT, "eval", "v2", "results.json")
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "eval", "sweep_chart.py"), results],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, read(os.path.join(ROOT, "docs", "img", "v2-sweep.svg")))
        self.assertTrue(proc.stdout.lstrip().startswith("<svg"))
        data = json.load(open(results))
        ratios = {}
        for name, res in data.get("verdicts", {}).items():
            if name.startswith("v2_cpu_") and name.endswith("pct"):
                ratios[name] = res["median_ratio"]
        self.assertGreaterEqual(len(ratios), 6)
        for name, ratio in ratios.items():
            self.assertIn(f"{ratio:.3f}", proc.stdout, name)


@unittest.skipUnless(LIVE, "set QNX_FLOW_LIVE=1 to boot QNX")
class LiveDemoAssetTests(unittest.TestCase):
    def run_flow(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "qnx-flow"), *args],
                              cwd=ROOT, capture_output=True, text=True, timeout=900)

    def test_functional_suite_passes(self):
        self.assertEqual(self.run_flow("test", "--suite", "examples/steer_by_wire_functional.c").returncode, 0)

    def test_fixed_version_passes_the_gate(self):
        self.assertEqual(self.run_flow("ab", "--suite", "examples/steer_by_wire_fixed_ab.c").returncode, 0)


if __name__ == "__main__":
    unittest.main()
