"""The codelab teaches the real flow, and every command in it exists.

Found 2026-11-27: codelab/README.md never mentioned `qnx-flow ab`, the agent or the demo, and was
built around a self-hosted GitHub Actions workflow that has never run. Competing entries publish
codelabs that a second reader has timed.

Contract:
  codelab/README.md walks through `./qnx-flow ab` on examples/steer_by_wire_ab.c, says timings are
  "QEMU (emulated)", and every `./qnx-flow <sub> ...` line inside a fenced code block uses an existing
  subcommand and only flags listed by `./qnx-flow <sub> --help`. If it shows a GitHub Actions
  workflow (`runs-on:`), it also says the workflow is "untested".
  codelab/RUNLOG.md records a run from a clean clone: it contains "clean clone", the git commit,
  and one row per "## Step" heading of the codelab with a duration in seconds. It states who ran
  it; it never claims a human second reader unless one did.
"""
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CODELAB = os.path.join(ROOT, "codelab", "README.md")
RUNLOG = os.path.join(ROOT, "codelab", "RUNLOG.md")


def fenced_blocks(text):
    return re.findall(r"```[^\n]*\n(.*?)```", text, re.S)


class CodelabContentTests(unittest.TestCase):
    def setUp(self):
        self.text = open(CODELAB, encoding="utf-8").read()

    def test_teaches_the_ab_gate_on_the_demo(self):
        self.assertIn("qnx-flow ab", self.text)
        self.assertIn("examples/steer_by_wire_ab.c", self.text)
        self.assertIn("QEMU (emulated)", self.text)

    def test_every_command_exists(self):
        cmds = []
        for block in fenced_blocks(self.text):
            for line in block.splitlines():
                line = line.strip()
                if line.startswith("./qnx-flow "):
                    cmds.append(line)
        self.assertTrue(cmds, "no ./qnx-flow commands found in code blocks")
        helps = {}
        for cmd in cmds:
            parts = cmd.split()
            sub = parts[1]
            if sub not in helps:
                proc = subprocess.run([sys.executable, os.path.join(ROOT, "qnx-flow"), sub, "--help"],
                                      cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"unknown subcommand in: {cmd}")
                helps[sub] = proc.stdout
            for flag in [p.split("=")[0] for p in parts[2:] if p.startswith("--")]:
                self.assertIn(flag, helps[sub], f"{flag} not a flag of `{sub}`: {cmd}")

    def test_workflow_marked_untested_if_shown(self):
        if "runs-on:" in self.text:
            self.assertIn("untested", self.text.lower())


class RunlogTests(unittest.TestCase):
    def test_runlog_covers_every_step(self):
        log = open(RUNLOG, encoding="utf-8").read()
        self.assertIn("clean clone", log.lower())
        self.assertRegex(log, r"\b[0-9a-f]{7,40}\b")
        steps = re.findall(r"^## (Step [^\n]+)", open(CODELAB, encoding="utf-8").read(), re.M)
        self.assertTrue(steps, "codelab has no '## Step' headings")
        for step in steps:
            label = step.split(":")[0].strip()  # e.g. "Step 3"
            row = [l for l in log.splitlines() if label in l]
            self.assertTrue(row, f"RUNLOG has no row for {label}")
            self.assertRegex(row[0], r"\d+(\.\d+)?\s*s\b", f"no duration for {label}")


if __name__ == "__main__":
    unittest.main()
