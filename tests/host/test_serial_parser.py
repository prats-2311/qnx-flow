"""Host-side tests for parsing QNX serial output into a test report.

Contract: src/serial_parser.py exposes
  parse_serial(lines) -> dict with keys
      tests: list of {name, status, cycles, us, reason}
      summary: {total, passed, failed}
      crashed: bool, crash_reason: str
      complete: bool  (True only if [QNX-FLOW-REPORT-END] was seen)
  overall_passed(report, exit_code) -> bool
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.serial_parser import parse_serial, overall_passed  # noqa: E402

BOOT_NOISE = [
    "SeaBIOS (version 1.15.0)\n",
    "Booting from ROM..\n",
    "Starting QNX Neutrino RTOS 8.0\n",
    ">>> [QNX-FLOW] STARTING TEST SUITE <<<\n",
]

GOOD_RUN = BOOT_NOISE + [
    "[QNX-FLOW-REPORT-START]\n",
    '[QNX-FLOW-TEST] name="test_pid_lookup" status=PASS cycles=92042 us=92.56\n',
    '[QNX-FLOW-TEST] name="test_realtime_buffer" status=FAIL cycles=755459 us=759.68 reason="Latency budget exceeded"\n',
    "[QNX-FLOW-SUMMARY] total=2 passed=1 failed=1\n",
    "[QNX-FLOW-REPORT-END]\n",
    ">>> [QNX-FLOW] TEST SUITE COMPLETE <<<\n",
]


class ParseSerialTests(unittest.TestCase):
    def test_parses_pass_and_fail_lines(self):
        r = parse_serial(GOOD_RUN)
        self.assertEqual(len(r["tests"]), 2)
        self.assertEqual(r["tests"][0]["name"], "test_pid_lookup")
        self.assertEqual(r["tests"][0]["status"], "PASS")
        self.assertEqual(r["tests"][0]["cycles"], 92042)
        self.assertAlmostEqual(r["tests"][0]["us"], 92.56)
        self.assertEqual(r["tests"][1]["reason"], "Latency budget exceeded")
        self.assertEqual(r["summary"], {"total": 2, "passed": 1, "failed": 1})
        self.assertTrue(r["complete"])
        self.assertFalse(r["crashed"])

    def test_test_lines_outside_report_block_are_ignored(self):
        # A program printing look-alike text before the report must not inject results.
        lines = ['[QNX-FLOW-TEST] name="spoof" status=PASS cycles=1 us=0.01\n'] + GOOD_RUN
        r = parse_serial(lines)
        self.assertNotIn("spoof", [t["name"] for t in r["tests"]])

    def test_missing_report_end_is_incomplete(self):
        lines = GOOD_RUN[: GOOD_RUN.index("[QNX-FLOW-REPORT-END]\n")]
        r = parse_serial(lines)
        self.assertFalse(r["complete"])

    def test_crash_detected_from_kernel_message(self):
        lines = BOOT_NOISE + [
            "[QNX-FLOW-REPORT-START]\n",
            "Process 12291 (test_runner) terminated SIGSEGV code=1 fltno=11 ip=0x...\n",
        ]
        r = parse_serial(lines)
        self.assertTrue(r["crashed"])
        self.assertIn("SIGSEGV", r["crash_reason"])

    def test_word_trap_in_normal_output_is_not_a_crash(self):
        # The old regex matched any "Trap <word>". Only real kernel fault lines count.
        lines = BOOT_NOISE + ["Configuring trap handler table\n", "Trap setup complete\n"] + GOOD_RUN[len(BOOT_NOISE):]
        r = parse_serial(lines)
        self.assertFalse(r["crashed"])

    def test_handles_carriage_returns_from_serial(self):
        lines = [l.replace("\n", "\r\n") for l in GOOD_RUN]
        r = parse_serial(lines)
        self.assertEqual(len(r["tests"]), 2)
        self.assertTrue(r["complete"])


class OverallPassedTests(unittest.TestCase):
    def _all_pass_run(self):
        return BOOT_NOISE + [
            "[QNX-FLOW-REPORT-START]\n",
            '[QNX-FLOW-TEST] name="a" status=PASS cycles=10 us=1.00\n',
            "[QNX-FLOW-SUMMARY] total=1 passed=1 failed=0\n",
            "[QNX-FLOW-REPORT-END]\n",
        ]

    def test_clean_complete_run_passes(self):
        self.assertTrue(overall_passed(parse_serial(self._all_pass_run()), exit_code=0))

    def test_any_failed_test_fails(self):
        self.assertFalse(overall_passed(parse_serial(GOOD_RUN), exit_code=0))

    def test_incomplete_run_fails_even_if_lines_passed(self):
        lines = self._all_pass_run()[:-1]  # no REPORT-END: timeout or hang
        self.assertFalse(overall_passed(parse_serial(lines), exit_code=124))

    def test_zero_tests_fails(self):
        lines = BOOT_NOISE + [
            "[QNX-FLOW-REPORT-START]\n",
            "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0\n",
            "[QNX-FLOW-REPORT-END]\n",
        ]
        self.assertFalse(overall_passed(parse_serial(lines), exit_code=0))

    def test_crash_after_summary_fails(self):
        lines = self._all_pass_run() + ["Process 4100 (test_runner) terminated SIGABRT code=1\n"]
        self.assertFalse(overall_passed(parse_serial(lines), exit_code=0))

    def test_summary_disagreeing_with_lines_fails(self):
        # Summary claims all passed but a FAIL line exists: never trust the summary alone.
        lines = BOOT_NOISE + [
            "[QNX-FLOW-REPORT-START]\n",
            '[QNX-FLOW-TEST] name="a" status=FAIL cycles=10 us=1.00 reason="x"\n',
            "[QNX-FLOW-SUMMARY] total=1 passed=1 failed=0\n",
            "[QNX-FLOW-REPORT-END]\n",
        ]
        self.assertFalse(overall_passed(parse_serial(lines), exit_code=0))


if __name__ == "__main__":
    unittest.main()
