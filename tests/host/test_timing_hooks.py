"""Time only what the case is about, and read the CPU pin back from the kernel.

Found in the pitch review (2026-11-27, findings #3 and #4):
- The steer demo timed the whole control step, including waiting for the simulated CAN thread,
  and switched the CAN load off in the mutex arm before it ran. So "4.64x" compared the step
  with vs without the load, not the steering thread's lock wait. (v1's pi_run_case has the same
  pattern; v1 stays published as run and is disclosed.)
- The agent reported runmask=0x1 from the ThreadCtl return code, not from the kernel, and the host
  accepted any non-zero mask.

Contract:
  include/qnx_flow_agent.h defines QNX_AB_CASE_HOOKS(suite, name, setup_fn, base_fn, cand_fn, teardown_fn, pairs).
    setup_fn runs before and teardown_fn after each timed call, never between a pair of ClockCycles() reads:
    every `X0 = ClockCycles(); ... X1 = ClockCycles();` window in _qnx_flow_measure_case contains exactly
    one base_fn or cand_fn call and nothing else that calls a function pointer.
  The agent reads the mask back with ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, ...) and reports what the
    kernel returned; agent_failures() requires runmask == 0x1 exactly.
  examples/steer_by_wire_ab.c registers both cases with QNX_AB_CASE_HOOKS; the simulated CAN load runs
    in both arms (no switch that turns it off), and the timed functions don't wait for the worker threads.
"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.agentcheck import agent_failures  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def c_function_body(src, name):
    m = re.search(rf"\b{name}\s*\([^)]*\)\s*\{{", src)
    if not m:
        return None
    depth, i = 1, m.end()
    while depth and i < len(src):
        depth += {"{": 1, "}": -1}.get(src[i], 0)
        i += 1
    return src[m.end():i - 1]


class HookTests(unittest.TestCase):
    def setUp(self):
        self.agent = read("include/qnx_flow_agent.h")

    def test_hooks_macro_exists(self):
        self.assertRegex(self.agent, r"#define\s+QNX_AB_CASE_HOOKS\s*\(")

    def test_timed_windows_contain_only_the_function_under_test(self):
        body = c_function_body(self.agent, "_qnx_flow_measure_case")
        self.assertIsNotNone(body)
        windows = re.findall(r"(?P<v>\w+)0\s*=\s*ClockCycles\(\);(.*?)\b(?P=v)1\s*=\s*ClockCycles\(\);", body, re.S)
        self.assertGreaterEqual(len(windows), 2, "expected timed windows for A and B")
        for _, inner in windows:
            calls = re.findall(r"->\s*(\w+)\s*\(", inner)
            self.assertEqual(len(calls), 1, inner)
            self.assertIn(calls[0], ("base_fn", "cand_fn"), inner)


class RunmaskTests(unittest.TestCase):
    def test_agent_reads_mask_back(self):
        self.assertIn("_NTO_TCTL_RUNMASK_GET_AND_SET", read("include/qnx_flow_agent.h"))

    def test_host_requires_exactly_cpu0(self):
        lines = ["[QNX-FLOW-REPORT-START]",
                 "[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x3",
                 "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
                 "[QNX-FLOW-AGENT] msgsend_batches=1",
                 "[QNX-FLOW-REPORT-END]"]
        failures = agent_failures(parse_serial(lines), expected_cases=1)
        self.assertTrue(any("runmask" in f for f in failures), failures)


class DemoTimingTests(unittest.TestCase):
    def setUp(self):
        self.src = read("examples/steer_by_wire_ab.c")

    def cases(self):
        body = re.sub(r"#define[^\n]*", "", self.src)
        return re.findall(r"QNX_AB_CASE_HOOKS\s*\(\s*[^,]+,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,\s*(\w+)\s*,", body)

    def test_both_cases_use_hooks(self):
        self.assertEqual(sorted(c[0] for c in self.cases()), ["steer_ctl_same", "steer_refactor_semaphore"])

    def test_can_load_is_never_switched_off(self):
        self.assertNotIn("g_sim_can_burst_active", self.src)

    def test_timed_functions_do_not_wait_for_workers(self):
        for _name, _setup, base, cand, _teardown in self.cases():
            for fn in (base, cand):
                body = c_function_body(self.src, fn)
                self.assertIsNotNone(body, fn)
                for worker_sync in ("g_can_done", "g_diag_done", "g_diag_go", "g_can_go"):
                    self.assertNotIn(worker_sync, body, f"{fn} touches {worker_sync}")


if __name__ == "__main__":
    unittest.main()
