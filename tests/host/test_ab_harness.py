"""Same-boot A/B harness: the guest prints raw timing samples, the host decides the verdict.

The guest never computes a verdict that the host trusts. It prints raw cycle counts for both
arms of each case, run interleaved in one boot; the host turns them into verdicts with
src/abstats.compare_samples (tested in test_abstats.py).

Serial contract (inside [QNX-FLOW-REPORT-START] .. [QNX-FLOW-REPORT-END] only):
  [QNX-FLOW-AB-SAMPLES] name="<case>" arm=A cycles=<int>,<int>,...
  [QNX-FLOW-AB-SAMPLES] name="<case>" arm=B cycles=<int>,<int>,...
  Several lines for the same case and arm are concatenated in order (long runs may be chunked).
  arm is A (baseline) or B (candidate). A line with a non-integer sample is ignored entirely.

Contract:
  parse_serial(...)["ab_samples"] -> {name: {"A": [int, ...], "B": [int, ...]}}
  src/abharness.py exposes
    verdicts_from_samples(ab_samples, threshold=0.10, alpha=0.01, min_n=10) -> {name: result}
        result is compare_samples(A, B, ...) output; a case missing an arm is INSUFFICIENT.
    ab_passed(report, exit_code, verdicts) -> bool
        True only if QEMU exited 0, the report is complete, nothing crashed, there is at least
        one verdict, and no verdict is REGRESSION or INSUFFICIENT.
"""
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402
from src.abharness import ab_passed, verdicts_from_samples  # noqa: E402


def samples_line(name, arm, values):
    return f'[QNX-FLOW-AB-SAMPLES] name="{name}" arm={arm} cycles=' + ",".join(str(v) for v in values)


def wrap(*lines):
    return ["boot noise", "[QNX-FLOW-REPORT-START]", *lines,
            "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0", "[QNX-FLOW-REPORT-END]"]


BASE = [1000 + (i * 7) % 23 for i in range(30)]
SLOW = [int(v * 1.5) for v in BASE]


class SampleParsingTests(unittest.TestCase):
    def test_samples_parsed_per_case_and_arm(self):
        r = parse_serial(wrap(samples_line("c1", "A", [1, 2, 3]), samples_line("c1", "B", [4, 5])))
        self.assertEqual(r["ab_samples"], {"c1": {"A": [1, 2, 3], "B": [4, 5]}})

    def test_chunked_lines_are_concatenated_in_order(self):
        r = parse_serial(wrap(samples_line("c1", "A", [1, 2]), samples_line("c1", "A", [3])))
        self.assertEqual(r["ab_samples"]["c1"]["A"], [1, 2, 3])

    def test_samples_outside_report_block_are_ignored(self):
        lines = [samples_line("early", "A", [9, 9])] + wrap(samples_line("c1", "A", [1]))
        r = parse_serial(lines)
        self.assertNotIn("early", r["ab_samples"])

    def test_malformed_sample_line_is_ignored(self):
        r = parse_serial(wrap('[QNX-FLOW-AB-SAMPLES] name="c1" arm=A cycles=1,x,3'))
        self.assertNotIn("c1", r["ab_samples"])

    def test_crlf_serial_output(self):
        r = parse_serial("[QNX-FLOW-REPORT-START]\r\n" + samples_line("c1", "B", [7, 8]) +
                         "\r\n[QNX-FLOW-REPORT-END]\r\n")
        self.assertEqual(r["ab_samples"]["c1"]["B"], [7, 8])


class VerdictTests(unittest.TestCase):
    def test_slower_candidate_is_regression(self):
        v = verdicts_from_samples({"c": {"A": BASE, "B": SLOW}})
        self.assertEqual(v["c"]["verdict"], "REGRESSION")

    def test_identical_arms_are_par(self):
        v = verdicts_from_samples({"c": {"A": BASE, "B": list(BASE)}})
        self.assertEqual(v["c"]["verdict"], "PAR")

    def test_missing_arm_is_insufficient(self):
        v = verdicts_from_samples({"c": {"A": BASE}})
        self.assertEqual(v["c"]["verdict"], "INSUFFICIENT")

    def test_parameters_are_passed_through(self):
        v = verdicts_from_samples({"c": {"A": BASE, "B": SLOW}}, threshold=0.60)
        self.assertEqual(v["c"]["verdict"], "PAR")
        v = verdicts_from_samples({"c": {"A": BASE[:5], "B": SLOW[:5]}}, min_n=10)
        self.assertEqual(v["c"]["verdict"], "INSUFFICIENT")


class AbPassedTests(unittest.TestCase):
    OK_REPORT = {"complete": True, "crashed": False}

    def test_all_par_passes(self):
        self.assertTrue(ab_passed(self.OK_REPORT, 0, {"c": {"verdict": "PAR"}, "d": {"verdict": "FASTER"}}))

    def test_regression_fails(self):
        self.assertFalse(ab_passed(self.OK_REPORT, 0, {"c": {"verdict": "REGRESSION"}}))

    def test_insufficient_fails(self):
        self.assertFalse(ab_passed(self.OK_REPORT, 0, {"c": {"verdict": "INSUFFICIENT"}}))

    def test_no_verdicts_fails(self):
        self.assertFalse(ab_passed(self.OK_REPORT, 0, {}))

    def test_bad_exit_incomplete_or_crash_fails(self):
        v = {"c": {"verdict": "PAR"}}
        self.assertFalse(ab_passed(self.OK_REPORT, 124, v))
        self.assertFalse(ab_passed({"complete": False, "crashed": False}, 0, v))
        self.assertFalse(ab_passed({"complete": True, "crashed": True}, 0, v))


if __name__ == "__main__":
    unittest.main()
