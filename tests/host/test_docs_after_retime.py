"""Docs and codelab must reflect the re-timed demo (brief 05 review, 2026-11-28).

Found: codelab/README.md and codelab/RUNLOG.md still show the old demo output (4.66x, captured before
the demo was re-timed in afa0e38); DEVPOST.md lacks the v1 limitation; no doc says that an earlier
version of the demo timed the whole control step (4.64x).

Contract:
  codelab/RUNLOG.md records a git commit that is afa0e38 or a descendant of it (a run of the re-timed demo).
  The steer_refactor_semaphore row in the codelab's captured output table shows numbers that also
  appear in RUNLOG's Step 4 row (same run), and no old-demo figures remain (4.66x, 271.53, 58.33).
  README.md, JUDGE.md and DEVPOST.md each:
    - say an earlier version of the demo timed the whole control step ("whole control step" and "4.64");
    - state the v1 limitation ("timed the whole step").
"""
import os
import re
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RETIME_COMMIT = "afa0e38"


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class CodelabRetimedTests(unittest.TestCase):
    def test_runlog_is_from_the_retimed_demo(self):
        commits = re.findall(r"\b[0-9a-f]{7,40}\b", read("codelab/RUNLOG.md"))
        self.assertTrue(commits)
        ok = any(subprocess.run(["git", "merge-base", "--is-ancestor", RETIME_COMMIT, c],
                                cwd=ROOT, capture_output=True).returncode == 0 for c in commits)
        self.assertTrue(ok, f"RUNLOG commits {commits} are not at or after {RETIME_COMMIT}")

    def test_codelab_table_matches_runlog_and_old_figures_are_gone(self):
        codelab, runlog = read("codelab/README.md"), read("codelab/RUNLOG.md")
        for old in ("4.66x", "271.53", "58.33"):
            self.assertNotIn(old, codelab)
            self.assertNotIn(old, runlog)
        row = [l for l in codelab.splitlines() if l.strip().startswith("steer_refactor_semaphore") and "|" in l]
        self.assertEqual(len(row), 1, "expected one steer_refactor_semaphore row in the captured table")
        ratio = re.search(r"(\d+\.\d+)x", row[0]).group(1)
        step4 = [l for l in runlog.splitlines() if "Step 4" in l]
        self.assertTrue(step4)
        self.assertIn(ratio, step4[0])


class DocsDisclosureTests(unittest.TestCase):
    def test_each_doc_discloses_both_corrections(self):
        for doc in ("README.md", "JUDGE.md", "DEVPOST.md"):
            text = read(doc)
            self.assertIn("whole control step", text, doc)
            self.assertIn("4.64", text, doc)
            self.assertIn("timed the whole step", text, doc)


if __name__ == "__main__":
    unittest.main()
