"""Host-side tests ensuring MCP stdio mode never emits non-JSON output to stdout."""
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

from src import cli, mcp_server  # noqa: E402
from src.config import QnxConfig  # noqa: E402


class McpStdioTests(unittest.TestCase):
    def test_quiet_pipeline_writes_nothing_to_stdout_when_exporting_junit(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "tests"), exist_ok=True)
            cfg = QnxConfig()
            fake_report = {
                "tests": [{"name": "t1", "status": "PASS", "cycles": 10, "us": 1.0, "reason": ""}],
                "summary": {"total": 1, "passed": 1, "failed": 0},
                "ab_verdicts": {},
                "crashed": False,
                "crash_reason": "",
                "complete": True,
                "exit_code": 0,
                "raw_output": "",
            }
            stdout = io.StringIO()
            with (
                mock.patch("src.cli.compile_test", return_value=True),
                mock.patch("src.cli.assemble_test_image", return_value=True),
                mock.patch("src.cli.execute_qemu_test", return_value=fake_report),
                contextlib.redirect_stdout(stdout),
            ):
                cli.run_test_pipeline(
                    tmp,
                    "tests/smoke_all_pass.c",
                    cfg,
                    junit_path=os.path.join("reports", "junit.xml"),
                    quiet=True,
                )
            self.assertEqual(stdout.getvalue(), "")

    def test_mcp_server_stdout_contains_only_valid_json_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "tests"), exist_ok=True)
            fake_report = {
                "tests": [{"name": "test_smoke_pid", "status": "PASS", "cycles": 10, "us": 1.0, "reason": ""}],
                "summary": {"total": 1, "passed": 1, "failed": 0},
                "ab_verdicts": {},
                "crashed": False,
                "crash_reason": "",
                "complete": True,
                "exit_code": 0,
                "raw_output": "",
            }
            requests = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                json.dumps({
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "qnx_run_tests", "arguments": {"suite": "tests/smoke_all_pass.c", "export_junit": True}},
                }),
            ]) + "\n"
            stdout = io.StringIO()
            stderr = io.StringIO()
            with (
                mock.patch("src.cli.compile_test", return_value=True),
                mock.patch("src.cli.assemble_test_image", return_value=True),
                mock.patch("src.cli.execute_qemu_test", return_value=fake_report),
                mock.patch.object(sys, "stdin", io.StringIO(requests)),
                contextlib.redirect_stdout(stdout),
                contextlib.redirect_stderr(stderr),
            ):
                mcp_server.run_mcp_server(tmp)

            lines = [line for line in stdout.getvalue().splitlines() if line.strip()]
            self.assertEqual(len(lines), 3)
            parsed = [json.loads(line) for line in lines]
            self.assertFalse(parsed[2]["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
