"""The steer-by-wire demo is a same-boot A/B built on the priority-inversion mechanism.

Story (stated in the file's header comment): a steering-control thread shares torque state with a
low-priority diagnostics logger while a medium-priority load (simulated CAN burst handling) runs on
the same CPU. A "harmless" refactor swaps the pthread mutex (priority inheritance by default on QNX)
for a semaphore (no owner, no inheritance), and the steering thread's lock wait grows.

Contract:
  examples/steer_by_wire_ab.c has exactly two QNX_AB_CASEs:
    steer_ctl_same            baseline and candidate both use the mutex         -> PAR
    steer_refactor_semaphore  candidate uses sem_t instead of the mutex         -> REGRESSION
  It says "simulated" wherever CAN data appears: there is no real CAN bus here.
  The old untracked demo (tests/demo_steer_by_wire.c) and include/qnx_shadow_hw.h are gone,
  and nothing includes qnx_shadow_hw.h.
"""
import os
import re
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEMO = os.path.join(ROOT, "examples", "steer_by_wire_ab.c")


class DemoContractTests(unittest.TestCase):
    def setUp(self):
        self.src = open(DEMO, encoding="utf-8").read()

    def test_exactly_two_cases(self):
        body = re.sub(r"#define[^\n]*", "", self.src)
        cases = re.findall(r"QNX_AB_CASE(?:_HOOKS)?\s*\(\s*[^,]+,\s*(\w+)\s*,", body)
        self.assertEqual(sorted(cases), ["steer_ctl_same", "steer_refactor_semaphore"])

    def test_uses_mutex_and_semaphore(self):
        for token in ("pthread_mutex_lock", "sem_wait", "_NTO_TCTL_RUNMASK", "SCHED_FIFO"):
            self.assertIn(token, self.src, token)

    def test_can_data_labelled_simulated(self):
        for line in self.src.splitlines():
            if re.search(r"\bCAN\b", line):
                self.assertRegex(line.lower(), r"simulat", f"label CAN as simulated: {line.strip()}")

    def test_old_demo_and_shadow_header_removed(self):
        self.assertFalse(os.path.exists(os.path.join(ROOT, "tests", "demo_steer_by_wire.c")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "include", "qnx_shadow_hw.h")))
        hits = subprocess.run(["git", "grep", "-l", "qnx_shadow_hw.h", "--", "*.c", "*.h", "*.cpp"],
                              cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
