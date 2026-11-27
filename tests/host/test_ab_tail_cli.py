"""CLI contract for `qnx-flow ab --tail`."""
import contextlib
import io
import json
import os
import random
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def make_samples(seed, spike_every=None, spike_factor=3.0, n=200):
    rng = random.Random(seed)
    xs = [int(60000 * (1 + rng.uniform(-0.03, 0.03))) for _ in range(n)]
    if spike_every:
        xs = [int(x * spike_factor) if (i + 1) % spike_every == 0 else x for i, x in enumerate(xs)]
    return xs


def fake_report(a_samples, b_samples, case_name="spike_case"):
    lines = [
        "[QNX-FLOW-REPORT-START]",
        "[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1",
        "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
        "[QNX-FLOW-AGENT] sysname=QNX release=8.0.0 machine=x86pc",
        "[QNX-FLOW-AGENT] msgsend_batches=1",
        f'[QNX-FLOW-AB-SAMPLES] name="{case_name}" arm=A cycles=' + ",".join(map(str, a_samples)),
        f'[QNX-FLOW-AB-SAMPLES] name="{case_name}" arm=B cycles=' + ",".join(map(str, b_samples)),
        "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0",
        "[QNX-FLOW-REPORT-END]",
    ]
    r = parse_serial(lines)
    r["exit_code"] = 0
    r["raw_output"] = "\n".join(lines) + "\n"
    return r


class AbTailFlagTests(unittest.TestCase):
    def run_cli(self, argv, report):
        out, err = io.StringIO(), io.StringIO()
        old = os.getcwd()
        os.chdir(ROOT)
        try:
            with (
                mock.patch("src.cli.compile_test", return_value=True),
                mock.patch("src.cli.assemble_test_image", return_value=True),
                mock.patch("src.cli.execute_qemu_test", return_value=report),
                mock.patch.object(sys, "argv", ["qnx-flow", *argv]),
                contextlib.redirect_stdout(out),
                contextlib.redirect_stderr(err),
            ):
                with self.assertRaises(SystemExit) as cm:
                    cli.main()
        finally:
            os.chdir(old)
        return cm.exception.code, out.getvalue(), err.getvalue()

    def test_tail_flag_catches_tail_regression_and_reports_table_and_json(self):
        a = make_samples(1)
        b = make_samples(2, spike_every=10, spike_factor=3.0)
        with tempfile.TemporaryDirectory() as tmp:
            jp = os.path.join(tmp, "ab.json")
            code, stdout, stderr = self.run_cli(
                ["ab", "--suite", "tests/live_ab_smoke.c", "--native", "--tail", "--json", jp],
                fake_report(a, b),
            )
            self.assertEqual(code, 1, stderr)
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
        res = data["verdicts"]["spike_case"]
        self.assertEqual(res["median_verdict"], "PAR")
        self.assertEqual(res["tail"]["verdict"], "TAIL_REGRESSION")
        self.assertGreater(res["tail"]["tail_ratio"], 1.25)
        self.assertEqual(res["verdict"], "REGRESSION")
        self.assertIn("TAIL_REGRESSION", stdout)
        self.assertIn(f"{res['tail']['tail_ratio']:.2f}x", stdout)

    def test_without_tail_flag_uses_v1_median_only(self):
        a = make_samples(1)
        b = make_samples(2, spike_every=10, spike_factor=3.0)
        with tempfile.TemporaryDirectory() as tmp:
            jp = os.path.join(tmp, "ab.json")
            code, stdout, stderr = self.run_cli(
                ["ab", "--suite", "tests/live_ab_smoke.c", "--native", "--json", jp],
                fake_report(a, b),
            )
            self.assertEqual(code, 0, stderr)
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
        res = data["verdicts"]["spike_case"]
        self.assertEqual(res["verdict"], "PAR")
        self.assertNotIn("tail", res)
        self.assertNotIn("TAIL_REGRESSION", stdout)

    def test_tail_flag_passes_when_tails_match(self):
        a = make_samples(1)
        b = make_samples(2)
        with tempfile.TemporaryDirectory() as tmp:
            jp = os.path.join(tmp, "ab.json")
            code, stdout, stderr = self.run_cli(
                ["ab", "--suite", "tests/live_ab_smoke.c", "--native", "--tail", "--json", jp],
                fake_report(a, b),
            )
            self.assertEqual(code, 0, stderr)
            with open(jp, encoding="utf-8") as f:
                data = json.load(f)
        res = data["verdicts"]["spike_case"]
        self.assertEqual(res["tail"]["verdict"], "PAR")
        self.assertEqual(res["verdict"], "PAR")
        self.assertIn(f"{res['tail']['tail_ratio']:.2f}x", stdout)


if __name__ == "__main__":
    unittest.main()
