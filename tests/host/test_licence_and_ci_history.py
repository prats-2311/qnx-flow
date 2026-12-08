"""Licence text and CI history depth (first push to GitHub, 2026-12-08).

Found on the first push:
  * GitHub detected the licence as "Other": LICENSE held only the 18-line Apache notice, not the
    licence text itself.
  * host-tests failed 5 of 228 on GitHub: actions/checkout fetches one commit by default, and the
    pre-registration and evidence tests read git history (commit order, sidecar commits).

Contract:
  LICENSE is the full Apache License 2.0 text (all 9 sections, TERMS AND CONDITIONS through
    END OF TERMS AND CONDITIONS); NOTICE carries "Copyright 2026 Prateek Srivastava".
  host-tests.yml checks out with fetch-depth: 0.
"""
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class LicenceTextTests(unittest.TestCase):
    def test_full_apache_text(self):
        text = read("LICENSE")
        self.assertIn("Version 2.0, January 2004", text)
        self.assertIn("TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION", text)
        for n, title in enumerate(("Definitions", "Grant of Copyright License", "Grant of Patent License",
                                   "Redistribution", "Submission of Contributions", "Trademarks",
                                   "Disclaimer of Warranty", "Limitation of Liability",
                                   "Accepting Warranty or Additional Liability"), start=1):
            self.assertRegex(text, rf"(?m)^\s*{n}\. {title}\.", title)
        self.assertIn("END OF TERMS AND CONDITIONS", text)

    def test_notice_holds_the_copyright(self):
        self.assertIn("Copyright 2026 Prateek Srivastava", read("NOTICE"))


class CiHistoryTests(unittest.TestCase):
    def test_checkout_fetches_full_history(self):
        wf = read(".github/workflows/host-tests.yml")
        self.assertRegex(wf, r"uses:\s*actions/checkout@v4\s*\n\s*with:\s*\n\s*fetch-depth:\s*0\b")


if __name__ == "__main__":
    unittest.main()
