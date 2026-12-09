"""Configurable decision rule: threshold and alpha in qnx-flow.json (2026-12-09).

Why: the median rule (over 10% slower at p < 0.01) was fixed in code. Teams differ: a hard real-time loop
may want to block at 5%, and a noisy suite may want a stricter alpha. The defaults stay 0.10 / 0.01, so
every committed log, report and pre-registered eval reads exactly as before.

Contract:
  QnxConfig has threshold=0.10 and alpha=0.01. load_config reads "threshold" and "alpha" from
    qnx-flow.json; each must be a number (not a bool or string) with 0 < value < 1, else ValueError.
  build_ab_payload(report, ..., threshold=0.10, alpha=0.01) applies them to the median rule and records
    payload["decision_rule"] = {"threshold", "alpha", "min_n"}.
  run_ab_pipeline passes cfg.threshold / cfg.alpha (so `ab --json` and the MCP tool use the config).
  The terminal report prints a "DECISION RULE:" line only when the rule differs from the default.
  README.md documents "threshold" and "alpha" as qnx-flow.json keys.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.config import QnxConfig, load_config  # noqa: E402

# B is 7% slower with almost no noise: PAR at the default 10%, REGRESSION at 5%.
A7 = [1000 + (i % 7) for i in range(40)]
B7 = [1070 + (i % 7) for i in range(40)]
# B is 14% slower with p ~ 1.8e-4: REGRESSION at alpha 0.01, PAR at alpha 1e-4.
A14 = [100 + i for i in range(10)]
B14 = [115 + i for i in range(10)]


def report(a, b):
    return {"ab_samples": {"case": {"A": a, "B": b}}, "agent": {}, "exit_code": 0,
            "complete": True, "crashed": False}


def write_cfg(d, data):
    with open(os.path.join(d, "qnx-flow.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = load_config(d)
        self.assertEqual((cfg.threshold, cfg.alpha), (0.10, 0.01))
        self.assertEqual((QnxConfig().threshold, QnxConfig().alpha), (0.10, 0.01))

    def test_reads_values(self):
        with tempfile.TemporaryDirectory() as d:
            write_cfg(d, {"threshold": 0.05, "alpha": 0.001})
            cfg = load_config(d)
        self.assertEqual((cfg.threshold, cfg.alpha), (0.05, 0.001))

    def test_rejects_bad_values(self):
        bad = [{"threshold": 0}, {"threshold": 1}, {"threshold": -0.1}, {"threshold": "0.1"},
               {"threshold": True}, {"alpha": 0}, {"alpha": 1.5}, {"alpha": "x"}, {"alpha": None}]
        for data in bad:
            with tempfile.TemporaryDirectory() as d:
                write_cfg(d, data)
                with self.assertRaises(ValueError, msg=str(data)):
                    load_config(d)


class PayloadTests(unittest.TestCase):
    def test_threshold_applied_and_recorded(self):
        default = cli.build_ab_payload(report(A7, B7))
        self.assertEqual(default["verdicts"]["case"]["verdict"], "PAR")
        self.assertEqual(default["decision_rule"], {"threshold": 0.10, "alpha": 0.01, "min_n": 10})
        strict = cli.build_ab_payload(report(A7, B7), threshold=0.05)
        self.assertEqual(strict["verdicts"]["case"]["verdict"], "REGRESSION")
        self.assertEqual(strict["decision_rule"]["threshold"], 0.05)

    def test_alpha_applied(self):
        self.assertEqual(cli.build_ab_payload(report(A14, B14))["verdicts"]["case"]["verdict"], "REGRESSION")
        p = cli.build_ab_payload(report(A14, B14), alpha=1e-4)
        self.assertEqual(p["verdicts"]["case"]["verdict"], "PAR")
        self.assertEqual(p["decision_rule"]["alpha"], 1e-4)

    def test_pipeline_uses_config(self):
        cfg = QnxConfig(threshold=0.05)
        with mock.patch.object(cli, "compile_test", return_value=True), \
             mock.patch.object(cli, "assemble_test_image", return_value=True), \
             mock.patch.object(cli, "execute_qemu_test", return_value=report(A7, B7)):
            payload, _ = cli.run_ab_pipeline(tempfile.mkdtemp(), "suite.c", cfg, quiet=True, native=True)
        self.assertEqual(payload["verdicts"]["case"]["verdict"], "REGRESSION")
        self.assertEqual(payload["decision_rule"]["threshold"], 0.05)


class ReportLineTests(unittest.TestCase):
    def printed(self, payload):
        out = io.StringIO()
        with redirect_stdout(out):
            cli._print_ab_report(payload, report(A7, B7))
        return out.getvalue()

    def test_rule_line_only_when_not_default(self):
        self.assertNotIn("DECISION RULE:", self.printed(cli.build_ab_payload(report(A7, B7))))
        text = self.printed(cli.build_ab_payload(report(A7, B7), threshold=0.05, alpha=0.001))
        self.assertIn("DECISION RULE:", text)
        self.assertIn("5%", text)
        self.assertIn("0.001", text)


class DocsTests(unittest.TestCase):
    def test_readme_documents_keys(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"threshold"', text)
        self.assertIn('"alpha"', text)


if __name__ == "__main__":
    unittest.main()
