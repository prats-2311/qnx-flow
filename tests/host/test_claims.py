"""Claims lint: judge-facing docs must not carry unbacked claims.

Any number in README.md, JUDGE.md, DEVPOST.md or codelab/README.md must be produced by a
committed script or log. Phrases below were found unbacked in the 2026-11-27 audit.
To re-introduce one, first commit the evidence, then remove it from BANNED in the same change.
"""
import os
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = ["README.md", "JUDGE.md", "DEVPOST.md", os.path.join("codelab", "README.md")]

BANNED = [
    "world's first",
    "4.4x",
    "5 / 5 (100.0%)",
    "100% automated detection",
    "0.0% false",
    "<12 seconds",
    "under 12 seconds",
    "simultaneously",
    "prateeksrivastava/qnx-flow@v1",
]


class ClaimsLintTests(unittest.TestCase):
    def test_no_banned_claims_in_judge_facing_docs(self):
        hits = []
        for rel in DOCS:
            path = os.path.join(ROOT, rel)
            if not os.path.exists(path):
                continue
            text = open(path, encoding="utf-8").read().lower()
            for phrase in BANNED:
                if phrase.lower() in text:
                    hits.append(f"{rel}: '{phrase}'")
        self.assertEqual(hits, [], "Unbacked claims found:\n" + "\n".join(hits))


if __name__ == "__main__":
    unittest.main()
