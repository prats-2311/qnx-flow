"""README showcase: images and judge-first structure (2026-12-13).

Why: the README read like a manual, with no product image above the fold, the headline numbers buried in the
evaluation section, and no "how it uses QNX" map. Our earlier entries put a hero image, a results card and a
two-minute walkthrough first.

Contract:
  docs/images/{story-replay,result-numbers,report-terminal}.png exist: real PNGs, at least 1200 px wide,
    under 1.5 MB, each referenced from README.md by an <img> tag with non-empty alt text.
  The hero (story-replay.png) appears in README's first 25 lines.
  README has, in this order: "## Try it in two minutes", "## How it uses QNX", "## Limits and honest notes";
    and a "**Built with:**" line.
  Every backticked repo path in the "How it uses QNX" section exists.
  docs/images/src/result-numbers.html (the card's source) shows only committed numbers: v1 and v2 catches
    from eval/*/results.json, the 12.96x ratio from examples/reports/steer_by_wire.txt, and the TCG
    fixed-budget catches from docs/budget_compare.py.
"""
import json
import os
import re
import struct
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IMAGES = ("story-replay.png", "result-numbers.png", "report-terminal.png")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def png_width(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    return struct.unpack(">I", head[16:20])[0]


class ImageTests(unittest.TestCase):
    def test_images_exist_and_are_sized(self):
        for name in IMAGES:
            path = os.path.join(ROOT, "docs", "images", name)
            self.assertTrue(os.path.isfile(path), name)
            self.assertGreaterEqual(png_width(path), 1200, name)
            self.assertLess(os.path.getsize(path), 1_500_000, name)

    def test_images_referenced_with_alt_text(self):
        readme = read("README.md")
        for name in IMAGES:
            m = re.search(r'<img src="docs/images/%s" alt="([^"]+)"' % re.escape(name), readme)
            self.assertIsNotNone(m, name)
            self.assertGreater(len(m.group(1).strip()), 20, name)

    def test_hero_above_the_fold(self):
        top = "\n".join(read("README.md").splitlines()[:25])
        self.assertIn("docs/images/story-replay.png", top)


class StructureTests(unittest.TestCase):
    def test_sections_in_order(self):
        readme = read("README.md")
        heads = ["## Try it in two minutes", "## How it uses QNX", "## Limits and honest notes"]
        pos = [readme.find(h) for h in heads]
        self.assertNotIn(-1, pos, dict(zip(heads, pos)))
        self.assertEqual(pos, sorted(pos))
        self.assertIn("**Built with:**", readme)

    def test_qnx_section_paths_exist(self):
        readme = read("README.md")
        start = readme.index("## How it uses QNX")
        end = readme.index("\n## ", start + 5)
        paths = set(re.findall(r"`((?:src|include|examples|qnx|tests|docs)/[\w./-]+?)(?::\d+(?:-\d+)?)?`",
                               readme[start:end]))
        self.assertGreaterEqual(len(paths), 4)
        for p in paths:
            self.assertTrue(os.path.exists(os.path.join(ROOT, p)), p)


class ResultCardTests(unittest.TestCase):
    def test_card_numbers_match_committed_results(self):
        card = read("docs/images/src/result-numbers.html")
        for rel, label in (("eval/results.json", "v1"), ("eval/v2/results.json", "v2")):
            s = json.load(open(os.path.join(ROOT, rel)))["scores"]
            self.assertIn(f"{s['tp']} of {s['tp'] + s['fn']}", card, label)
            self.assertEqual(s["fp"], 0, label)
        ratio = re.search(r"steer_refactor_semaphore\s*\|.*?\|\s*([\d.]+)x",
                          read("examples/reports/steer_by_wire.txt")).group(1)
        self.assertIn(ratio, card)
        out = subprocess.run([sys.executable, "docs/budget_compare.py"], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
        row = re.search(r"\| TCG \(emulated\) \| fixed budget \| (\d+) \| (\d+) \| (\d+) \| (\d+) \|", out)
        tp, fn = int(row.group(1)), int(row.group(4))
        self.assertIn(f"{tp} of {tp + fn}", card)


if __name__ == "__main__":
    unittest.main()
