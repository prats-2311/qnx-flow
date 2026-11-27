"""The in-guest agent must be built the QNX way, and must prove it at runtime on the serial line.

Judges' full-marks items (John Hanam, 2026-11 build session, 40:46-42:30): deliberate thread
priorities, message passing, a custom resource manager. A static grep proves nothing on its own,
so the agent reports what the kernel actually gave it (pthread_getschedparam, not the requested
value) and checks its own resource manager by reading it back.

Serial contract (inside the report block): one or more lines
  [QNX-FLOW-AGENT] key=value key=value ...
Keys merge into parse_serial(...)["agent"] as strings; a later value for a key wins.
Required keys:
  measure_policy   FIFO | RR | OTHER  (actual policy of the measurement thread)
  measure_prio     int                 (actual priority of the measurement thread)
  reporter_prio    int                 (actual priority of the reporter thread)
  runmask          hex, e.g. 0x1       (CPU mask the measurement thread is pinned to)
  resmgr           path, /dev/qnxflow
  resmgr_read_ok   1 | 0               (agent opened and read its own resmgr path after the run)
  msgsend_batches  int                 (MsgSend calls from measurement thread to reporter thread)

Contract: src/agentcheck.py exposes
  agent_failures(report, expected_cases, expected_prio=60) -> list[str]   (empty list = OK)
  A failure string names the key it is about.
"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402
from src.agentcheck import agent_failures  # noqa: E402

GOOD = [
    "[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1",
    "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
    "[QNX-FLOW-AGENT] msgsend_batches=3",
]


def report_with(agent_lines):
    return parse_serial(["[QNX-FLOW-REPORT-START]", *agent_lines, "[QNX-FLOW-REPORT-END]"])


class AgentParsingTests(unittest.TestCase):
    def test_agent_keys_merge(self):
        r = report_with(GOOD)
        self.assertEqual(r["agent"]["measure_policy"], "FIFO")
        self.assertEqual(r["agent"]["resmgr"], "/dev/qnxflow")
        self.assertEqual(r["agent"]["msgsend_batches"], "3")

    def test_agent_lines_outside_block_ignored(self):
        r = parse_serial(["[QNX-FLOW-AGENT] measure_prio=99", "[QNX-FLOW-REPORT-START]",
                          "[QNX-FLOW-REPORT-END]"])
        self.assertNotIn("measure_prio", r.get("agent", {}))


class AgentFailureTests(unittest.TestCase):
    def assertFailsOn(self, key, lines):
        failures = agent_failures(report_with(lines), expected_cases=3)
        self.assertTrue(any(key in f for f in failures), f"expected a failure about {key}: {failures}")

    def replace(self, old, new):
        return [l.replace(old, new) for l in GOOD]

    def test_good_agent_passes(self):
        self.assertEqual(agent_failures(report_with(GOOD), expected_cases=3), [])

    def test_missing_agent_fails(self):
        self.assertTrue(agent_failures(report_with([]), expected_cases=3))

    def test_policy_must_be_fifo(self):
        self.assertFailsOn("measure_policy", self.replace("FIFO", "OTHER"))

    def test_priority_must_match_requested(self):
        self.assertFailsOn("measure_prio", self.replace("measure_prio=60", "measure_prio=10"))

    def test_reporter_must_run_below_measurement(self):
        self.assertFailsOn("reporter_prio", self.replace("reporter_prio=10", "reporter_prio=60"))

    def test_resmgr_must_read_back(self):
        self.assertFailsOn("resmgr_read_ok", self.replace("resmgr_read_ok=1", "resmgr_read_ok=0"))

    def test_resmgr_path(self):
        self.assertFailsOn("resmgr", self.replace("/dev/qnxflow", "/tmp/x"))

    def test_one_msgsend_batch_per_case(self):
        self.assertFailsOn("msgsend_batches", self.replace("msgsend_batches=3", "msgsend_batches=0"))

    def test_runmask_must_be_set(self):
        self.assertFailsOn("runmask", [GOOD[0].replace(" runmask=0x1", ""), *GOOD[1:]])

    def test_failed_pin_reports_zero_mask_and_fails(self):
        # The agent prints runmask=0x0 when ThreadCtl(_NTO_TCTL_RUNMASK) fails.
        self.assertFailsOn("runmask", self.replace("runmask=0x1", "runmask=0x0"))


class AgentSourceTests(unittest.TestCase):
    """The agent is header-only C (include/qnx_flow_agent.h), like include/qnx_test.h."""

    def setUp(self):
        self.src = open(os.path.join(ROOT, "include", "qnx_flow_agent.h"), encoding="utf-8").read()

    def test_uses_qnx_native_primitives(self):
        for call in ("ChannelCreate", "ConnectAttach", "MsgSend", "MsgReceive", "MsgReply",
                     "resmgr_attach", "pthread_getschedparam", "_NTO_TCTL_RUNMASK", "SCHED_FIFO"):
            self.assertIn(call, self.src, call)

    def test_defines_ab_case_macro(self):
        self.assertRegex(self.src, r"#define\s+QNX_AB_CASE\s*\(")

    def test_measurement_loop_does_not_print(self):
        # Serial output is slow and would perturb timing; only the reporter thread prints.
        m = re.search(r"/\* QNX_FLOW_MEASURE_BEGIN \*/(.*?)/\* QNX_FLOW_MEASURE_END \*/", self.src, re.S)
        self.assertIsNotNone(m, "mark the measurement loop with QNX_FLOW_MEASURE_BEGIN/END comments")
        self.assertNotRegex(m.group(1), r"\b(printf|fprintf|puts|write)\s*\(")


if __name__ == "__main__":
    unittest.main()
