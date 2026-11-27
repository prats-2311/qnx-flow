"""CLI contract for `qnx-flow test --save-log`."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


class TestSaveLogTests(unittest.TestCase):
    def test_test_save_log_writes_raw_output_and_sanitized_env(self):
        lines = [
            "[QNX-FLOW-REPORT-START]",
            '[QNX-FLOW-TEST] name="t1" status=PASS cycles=100 us=0.10',
            "[QNX-FLOW-SUMMARY] total=1 passed=1 failed=0",
            "[QNX-FLOW-REPORT-END]",
        ]
        report = parse_serial(lines)
        report["exit_code"] = 0
        report["raw_output"] = "\n".join(lines) + "\n"

        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "test.log")
            old = os.getcwd()
            os.chdir(ROOT)
            try:
                with (
                    mock.patch("src.cli.compile_test", return_value=True),
                    mock.patch("src.cli.assemble_test_image", return_value=True),
                    mock.patch("src.cli.execute_qemu_test", return_value=report),
                    mock.patch.object(
                        sys,
                        "argv",
                        ["qnx-flow", "test", "--suite", "tests/smoke_all_pass.c", "--docker", "--save-log", log],
                    ),
                    contextlib.redirect_stdout(out),
                    contextlib.redirect_stderr(err),
                ):
                    with self.assertRaises(SystemExit) as cm:
                        cli.main()
            finally:
                os.chdir(old)
            self.assertEqual(cm.exception.code, 0, err.getvalue())
            self.assertEqual(open(log, encoding="utf-8").read(), report["raw_output"])
            env_text = open(log + ".env.json", encoding="utf-8").read()
            self.assertNotIn(ROOT, env_text)
            self.assertIn("<workspace>", env_text)
            env = json.load(open(log + ".env.json", encoding="utf-8"))
            self.assertEqual(env["suite"], "tests/smoke_all_pass.c")


if __name__ == "__main__":
    unittest.main()
