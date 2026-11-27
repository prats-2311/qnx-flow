"""`qnx-flow ab` replaces `qnx-flow shadow`, and the MCP server advertises only what works.

CLI contract:
  qnx-flow ab --suite <file.c> [--json <path>] [--native|--docker]
    compiles and boots the suite once (compile_test, assemble_test_image, execute_qemu_test),
    computes verdicts with src.abharness.verdicts_from_samples, checks the agent with
    src.agentcheck.agent_failures(report, expected_cases=<number of cases with samples>),
    exits 0 only if ab_passed(...) is True and there are no agent failures, else 1.
    --json writes {"verdicts": {name: {verdict, median_ratio, p_value, n_baseline, n_candidate}},
                   "agent": {...}, "agent_failures": [...], "exit_code": int}
  qnx-flow shadow no longer exists (argparse exits 2).

MCP contract:
  qnx_build's target_arch enum equals config.SUPPORTED_ARCHES.
  qnx_system_info reports supported_architectures == list(SUPPORTED_ARCHES).
  qnx_shadow_test is gone; qnx_ab_compare exists with a required "suite" string argument.
"""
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
from src.config import SUPPORTED_ARCHES  # noqa: E402

BASE = [1000 + (i * 7) % 23 for i in range(30)]
AGENT_OK = ["[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1",
            "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
            "[QNX-FLOW-AGENT] sysname=QNX release=8.0.0 machine=x86pc"]


def fake_report(b_samples, agent_lines=AGENT_OK, exit_code=0, cases=("c1",)):
    from src.serial_parser import parse_serial
    lines = ["[QNX-FLOW-REPORT-START]", *agent_lines, f"[QNX-FLOW-AGENT] msgsend_batches={len(cases)}"]
    for c in cases:
        lines.append(f'[QNX-FLOW-AB-SAMPLES] name="{c}" arm=A cycles=' + ",".join(map(str, BASE)))
        lines.append(f'[QNX-FLOW-AB-SAMPLES] name="{c}" arm=B cycles=' + ",".join(map(str, b_samples)))
    lines += ["[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0", "[QNX-FLOW-REPORT-END]"]
    r = parse_serial(lines)
    r["exit_code"] = exit_code
    r["raw_output"] = "\n".join(lines)
    return r


class AbCommandTests(unittest.TestCase):
    def run_cli(self, argv, report):
        out, err = io.StringIO(), io.StringIO()
        old = os.getcwd()
        os.chdir(ROOT)
        try:
            with (mock.patch("src.cli.compile_test", return_value=True),
                  mock.patch("src.cli.assemble_test_image", return_value=True),
                  mock.patch("src.cli.execute_qemu_test", return_value=report),
                  mock.patch.object(sys, "argv", ["qnx-flow", *argv]),
                  contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
                with self.assertRaises(SystemExit) as cm:
                    cli.main()
        finally:
            os.chdir(old)
        return cm.exception.code, out.getvalue()

    def test_regression_exits_1_and_json_records_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            jp = os.path.join(tmp, "ab.json")
            code, _ = self.run_cli(["ab", "--suite", "tests/smoke_all_pass.c", "--native", "--json", jp],
                                   fake_report([int(v * 1.5) for v in BASE]))
            data = json.load(open(jp))
        self.assertEqual(code, 1)
        self.assertEqual(data["verdicts"]["c1"]["verdict"], "REGRESSION")
        self.assertEqual(data["exit_code"], 1)

    def test_par_with_good_agent_exits_0(self):
        code, out = self.run_cli(["ab", "--suite", "tests/smoke_all_pass.c", "--native"], fake_report(BASE))
        self.assertEqual(code, 0)
        self.assertIn("c1", out)

    def test_bad_agent_fails_even_when_timing_is_par(self):
        bad = [AGENT_OK[0].replace("FIFO", "OTHER"), AGENT_OK[1]]
        code, _ = self.run_cli(["ab", "--suite", "tests/smoke_all_pass.c", "--native"], fake_report(BASE, bad))
        self.assertEqual(code, 1)

    def test_qemu_timeout_fails(self):
        code, _ = self.run_cli(["ab", "--suite", "tests/smoke_all_pass.c", "--native"],
                               fake_report(BASE, exit_code=124))
        self.assertEqual(code, 1)

    def test_shadow_command_removed(self):
        # Mocked like the others so a failing run never boots QEMU.
        code, _ = self.run_cli(["shadow"], fake_report(BASE))
        self.assertEqual(code, 2)


class McpAdvertisingTests(unittest.TestCase):
    def tools(self):
        return {t["name"]: t for t in mcp_server.TOOLS}

    def test_build_arch_enum_matches_config(self):
        enum = self.tools()["qnx_build"]["inputSchema"]["properties"]["target_arch"]["enum"]
        self.assertEqual(sorted(enum), sorted(SUPPORTED_ARCHES))

    def test_system_info_arches_match_config(self):
        resp = mcp_server.handle_tools_call(1, {"name": "qnx_system_info", "arguments": {}}, ROOT)
        info = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(info["supported_architectures"], list(SUPPORTED_ARCHES))

    def test_shadow_tool_replaced_by_ab_compare(self):
        tools = self.tools()
        self.assertNotIn("qnx_shadow_test", tools)
        schema = tools["qnx_ab_compare"]["inputSchema"]
        self.assertEqual(schema["properties"]["suite"]["type"], "string")
        self.assertIn("suite", schema.get("required", []))


if __name__ == "__main__":
    unittest.main()
