"""The codelab in QNX's codelab format (qnx.github.io/codelabs), for a pull request to qnx/codelabs (2026-12-15).

Contract (from qnx/codelabs markdown/markdown-template.md and lib/codelab-meta.js):
  codelab/<id>/<id>.md starts with a metadata block with no blank lines: id (equals the file name), title,
  summary, categories (1-2), tags (exactly one of beginner|intermediate|advanced), published (YYYY-MM-DD),
  status: published, authors. Every "## " step has a "Duration: M:SS" line right after it.
  Every repo file the codelab tells the reader to run or open exists in this repo.
"""
import datetime
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ID = "qnx-same-boot-ab-timing-gate"
PATH = os.path.join(ROOT, "codelab", ID, ID + ".md")


class QnxCodelabFormatTests(unittest.TestCase):
    def setUp(self):
        with open(PATH, encoding="utf-8") as f:
            self.text = f.read()

    def meta(self):
        block = self.text.split("\n\n", 1)[0]
        return dict(line.split(": ", 1) for line in block.splitlines())

    def test_metadata(self):
        m = self.meta()
        self.assertEqual(m["id"], ID)
        for k in ("title", "summary", "authors"):
            self.assertTrue(m[k].strip(), k)
        self.assertIn(len([c for c in m["categories"].split(",") if c.strip()]), (1, 2))
        self.assertIn(m["tags"], ("beginner", "intermediate", "advanced"))
        datetime.date.fromisoformat(m["published"])
        self.assertEqual(m["status"], "published")

    def test_every_step_has_a_duration(self):
        steps = re.findall(r"^## .+\n(.*)", self.text, re.M)
        self.assertGreaterEqual(len(steps), 6)
        for nxt in steps:
            self.assertRegex(nxt, r"^Duration: \d+:\d\d$")

    def test_referenced_repo_files_exist(self):
        paths = set(re.findall(r"\b((?:tests|examples|include)/[\w./-]+\.[ch])\b", self.text)) - {"tests/my_ab_case.c"}
        self.assertGreaterEqual(len(paths), 5)
        for p in paths:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, p)), p)


if __name__ == "__main__":
    unittest.main()
