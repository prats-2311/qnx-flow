"""Host-side tests that the evaluation scores real QNX output and cannot fabricate results.

Contract:
  src/evalscore.py exposes score(labels, measured) -> dict
      labels:   list of {"name": str, "expected_regression": bool}
      measured: dict name -> "REGRESSION" | "PAR" | "FASTER" | "INSUFFICIENT"
      returns {"tp","tn","fp","fn","missing","catch_rate_pct","false_alarm_rate_pct"}
      A labelled case absent from `measured` (or INSUFFICIENT) counts in "missing",
      never as caught or as a true negative.
  eval/run_eval.py requires --log <file of real serial output>; without it, it exits non-zero.
"""
import os
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.evalscore import score  # noqa: E402


class ScoreTests(unittest.TestCase):
    LABELS = [
        {"name": "reg_busy_loop_25pct", "expected_regression": True},
        {"name": "reg_prio_inversion", "expected_regression": True},
        {"name": "ctl_unchanged_1", "expected_regression": False},
        {"name": "ctl_unchanged_2", "expected_regression": False},
    ]

    def test_counts_from_measured_verdicts(self):
        measured = {
            "reg_busy_loop_25pct": "REGRESSION",
            "reg_prio_inversion": "PAR",          # missed
            "ctl_unchanged_1": "PAR",
            "ctl_unchanged_2": "REGRESSION",      # false alarm
        }
        s = score(self.LABELS, measured)
        self.assertEqual((s["tp"], s["fn"], s["tn"], s["fp"]), (1, 1, 1, 1))
        self.assertAlmostEqual(s["catch_rate_pct"], 50.0)
        self.assertAlmostEqual(s["false_alarm_rate_pct"], 50.0)

    def test_missing_cases_are_not_counted_as_success(self):
        s = score(self.LABELS, {"ctl_unchanged_1": "PAR"})
        self.assertEqual(s["missing"], 3)
        self.assertEqual(s["tp"], 0)
        self.assertEqual(s["tn"], 1)

    def test_insufficient_counts_as_missing(self):
        s = score(self.LABELS, {"reg_busy_loop_25pct": "INSUFFICIENT"})
        self.assertEqual(s["tp"], 0)
        self.assertGreaterEqual(s["missing"], 1)


class RunEvalCliTests(unittest.TestCase):
    def test_refuses_to_run_without_a_real_log(self):
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "eval", "run_eval.py")],
                              capture_output=True, text=True, cwd=ROOT)
        self.assertNotEqual(proc.returncode, 0)

    def test_no_simulated_measurements_in_source(self):
        src = open(os.path.join(ROOT, "eval", "run_eval.py"), encoding="utf-8").read()
        for marker in ("budget * 2.85", "budget * 0.62", "Simulate measurement"):
            self.assertNotIn(marker, src)


if __name__ == "__main__":
    unittest.main()
