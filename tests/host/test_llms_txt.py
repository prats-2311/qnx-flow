"""llms.txt: a map of the repo for AI agents that review submissions (2026-12-15).

Why: judges may use AI agents to browse many submissions. An agent should find what the project is, how to
verify each claim, and where the evidence lives, from one plain-text file at the repo root.

Contract:
  llms.txt exists, starts with "# qnx-flow" and a "> " one-line summary, and has the sections
  "## Verify in 60 seconds", "## Claims and evidence", "## Key files" and "## Limits".
  Every repo path it names in backticks (optionally with :line or :a-b) exists, except the licensed SDP
  locations the user provides (qnx/sdp800, qnx/dot-qnx), which are git-ignored and absent in CI.
  Its v1/v2 catch counts match eval/results.json and eval/v2/results.json, and its steering ratio matches
  examples/reports/steer_by_wire.txt.
  README.md links to llms.txt.
"""
import json
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
USER_PROVIDED = {"qnx/sdp800", "qnx/dot-qnx"}
PATH_RE = r"`((?:src|include|examples|eval|docs|tests|codelab|qnx)/[\w./-]*[\w/]|[A-Z]+\.md|action\.yml|qnx-flow\.json)(?::\d+(?:-\d+)?)?`"


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class LlmsTxtTests(unittest.TestCase):
    def setUp(self):
        self.text = read("llms.txt")

    def test_shape(self):
        lines = self.text.splitlines()
        self.assertEqual(lines[0], "# qnx-flow")
        self.assertTrue(any(l.startswith("> ") for l in lines[1:4]))
        for h in ("## Verify in 60 seconds", "## Claims and evidence", "## Key files", "## Limits"):
            self.assertIn(h, self.text)

    def test_paths_exist(self):
        paths = set(re.findall(PATH_RE, self.text)) - USER_PROVIDED
        self.assertGreaterEqual(len(paths), 12)
        for p in paths:
            self.assertTrue(os.path.exists(os.path.join(ROOT, p)), p)

    def test_numbers_match_committed_results(self):
        for rel in ("eval/results.json", "eval/v2/results.json"):
            s = json.loads(read(rel))["scores"]
            self.assertIn(f"{s['tp']} of {s['tp'] + s['fn']}", self.text, rel)
        ratio = re.search(r"steer_refactor_semaphore\s*\|.*?\|\s*([\d.]+)x",
                          read("examples/reports/steer_by_wire.txt")).group(1)
        self.assertIn(ratio + "x", self.text)

    def test_readme_links_it(self):
        self.assertIn("llms.txt", read("README.md"))


if __name__ == "__main__":
    unittest.main()
