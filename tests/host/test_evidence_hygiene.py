"""Evidence hygiene found in the brief 03 review (2026-11-27).

1. The steer-by-wire numbers in README/JUDGE (µs, ratio, p) had no committed log. Contract:
   examples/logs/ holds exactly one demo serial log (*.log) and its .env.json sidecar
   (suite "examples/steer_by_wire_ab.c", git_commit an ancestor of HEAD);
   `python3 examples/demo_summary.py <log>` exits 0 and prints the demo result lines;
   every line it prints appears verbatim in README.md and in JUDGE.md, and the output names
   steer_ctl_same PAR and steer_refactor_semaphore REGRESSION.
2. .env.json sidecars stored the absolute workspace path (it includes the home folder). Contract:
   new sidecars replace the workspace path with "<workspace>" and contain no home path.
"""
import contextlib
import glob
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


class DemoEvidenceTests(unittest.TestCase):
    def setUp(self):
        logs = glob.glob(os.path.join(ROOT, "examples", "logs", "*.log"))
        self.assertEqual(len(logs), 1, f"expected exactly one demo log, found {logs}")
        self.log = logs[0]

    def test_sidecar_describes_the_demo_run(self):
        env = json.load(open(self.log + ".env.json"))
        self.assertEqual(env["suite"], "examples/steer_by_wire_ab.c")
        self.assertEqual(git("merge-base", "--is-ancestor", env["git_commit"], "HEAD").returncode, 0)

    def test_docs_quote_the_generated_demo_lines(self):
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "examples", "demo_summary.py"), self.log],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [l for l in proc.stdout.splitlines() if l.strip()]
        self.assertTrue(lines)
        out = "\n".join(lines)
        self.assertRegex(out, r"steer_ctl_same.*PAR")
        self.assertRegex(out, r"steer_refactor_semaphore.*REGRESSION")
        for doc in ("README.md", "JUDGE.md"):
            text = open(os.path.join(ROOT, doc), encoding="utf-8").read()
            missing = [l for l in lines if l not in text]
            self.assertEqual(missing, [], f"{doc} does not quote these generated lines")


class SidecarPrivacyTests(unittest.TestCase):
    def test_sidecar_has_no_absolute_workspace_or_home_path(self):
        lines = ["[QNX-FLOW-REPORT-START]", "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0", "[QNX-FLOW-REPORT-END]"]
        report = parse_serial(lines)
        report["exit_code"] = 0
        report["raw_output"] = "\n".join(lines) + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "run.log")
            old = os.getcwd()
            os.chdir(ROOT)
            try:
                with (mock.patch("src.cli.compile_test", return_value=True),
                      mock.patch("src.cli.assemble_test_image", return_value=True),
                      mock.patch("src.cli.execute_qemu_test", return_value=report),
                      mock.patch.object(sys, "argv", ["qnx-flow", "ab", "--suite", "tests/live_ab_smoke.c",
                                                      "--docker", "--save-log", log]),
                      contextlib.redirect_stdout(io.StringIO())):
                    with self.assertRaises(SystemExit):
                        cli.main()
            finally:
                os.chdir(old)
            text = open(log + ".env.json").read()
        self.assertNotIn(ROOT, text)
        self.assertNotIn(os.path.expanduser("~"), text)
        self.assertIn("<workspace>", text)


if __name__ == "__main__":
    unittest.main()
