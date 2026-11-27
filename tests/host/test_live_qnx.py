"""Live end-to-end checks on a real QNX 8.0 guest. Skipped unless QNX_FLOW_LIVE=1.

Needs the SDP, licence and Docker image (or a native SDP). Run:
  QNX_FLOW_LIVE=1 python3 -m unittest tests.host.test_live_qnx -v

tests/live_ab_smoke.c contract: exactly two QNX_AB_CASEs on the in-guest agent,
  ctl_same     baseline and candidate are the same function   -> must be PAR
  reg_double   candidate does the baseline's work twice        -> must be REGRESSION
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIVE = os.environ.get("QNX_FLOW_LIVE") == "1"


@unittest.skipUnless(LIVE, "set QNX_FLOW_LIVE=1 to boot QNX")
class LiveAbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        jp = os.path.join(cls.tmp.name, "ab.json")
        cls.proc = subprocess.run([sys.executable, os.path.join(ROOT, "qnx-flow"), "ab",
                                   "--suite", "tests/live_ab_smoke.c", "--json", jp],
                                  cwd=ROOT, capture_output=True, text=True, timeout=600)
        cls.data = json.load(open(jp)) if os.path.exists(jp) else None

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_json_written(self):
        self.assertIsNotNone(self.data, self.proc.stdout + self.proc.stderr)

    def test_agent_proved_itself(self):
        self.assertEqual(self.data["agent_failures"], [], self.data.get("agent"))

    def test_identical_arms_par(self):
        self.assertEqual(self.data["verdicts"]["ctl_same"]["verdict"], "PAR")

    def test_doubled_work_is_regression_and_gate_fails(self):
        self.assertEqual(self.data["verdicts"]["reg_double"]["verdict"], "REGRESSION")
        self.assertEqual(self.proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
