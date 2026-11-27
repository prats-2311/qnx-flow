"""What a judge can find in 2 minutes (judge #1 review, 2026-11-28).

Found: Potential Impact scored 2 (no market, no adoption path, the Pathfinder source only in the pitch);
Design 3 (README led with a generic runner tagline, nothing to see without a licensed SDP, no failure modes);
Innovation 3 (related work named one comparator); the committed logs never say which OS ran.

Contract:
  Tagline: README's first blockquote line and DEVPOST's Tagline field are the chosen tagline.
  Impact: README has "## Who needs this"; README, JUDGE.md and DEVPOST.md each cite QNX's "275 million"
    vehicles figure, the Reeves/JPL Pathfinder account (URL below), and say Pathfinder ran VxWorks.
  Related work: JUDGE.md and DEVPOST.md credit Google Benchmark compare.py, cbdr and RMIT (arXiv 2405.15610)
    under a heading containing "not just a benchmark diff".
  See it without QNX: examples/render_log.py <log> prints the same terminal table `qnx-flow ab` prints,
    computed from the committed serial log; examples/reports/steer_by_wire.txt and fixed.txt are its exact
    output for the committed demo and fixed logs. README links examples/reports/.
  JUDGE.md opens with a "QNX evidence in 30 seconds" section before "## 1.".
  Failure modes: README "## Failure modes" table | Situation | What qnx-flow prints | Exit code |, at least
    3 rows including an agent-check failure; each printed message (in backticks) appears verbatim in src/.
  OS identity: the agent prints sysname/release/machine from uname(); agent_failures(..., require_os=True)
    fails unless sysname is QNX (default False keeps old logs and eval/ valid); the ab pipeline passes
    require_os=True; the AGENT CHECK line shows "os=<sysname> <release>" when present.
"""
import contextlib
import glob
import inspect
import io
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.agentcheck import agent_failures  # noqa: E402

TAGLINE = "Catch the refactor that makes your real-time thread wait, before it merges."
PATHFINDER = "https://www.cs.unc.edu/~anderson/teach/comp790/papers/mars_pathfinder_long_version.html"
DOCS = ("README.md", "JUDGE.md", "DEVPOST.md")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def section(text, heading):
    m = re.search(rf"^##+ [^\n]*{re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else None


class TaglineTests(unittest.TestCase):
    def test_readme_and_devpost_lead_with_the_gate(self):
        quote = [l for l in read("README.md").splitlines() if l.startswith(">")]
        self.assertTrue(quote)
        self.assertIn(TAGLINE, quote[0])
        tag = section(read("DEVPOST.md"), "Tagline")
        self.assertIsNotNone(tag)
        self.assertEqual(tag.strip().splitlines()[0].strip(), TAGLINE)


class ImpactTests(unittest.TestCase):
    def test_who_needs_this_section(self):
        self.assertIsNotNone(section(read("README.md"), "Who needs this"))

    def test_every_doc_cites_market_and_pathfinder(self):
        for doc in DOCS:
            text = read(doc)
            self.assertIn("275 million", text, doc)
            self.assertIn(PATHFINDER, text, doc)
            self.assertIn("VxWorks", text, doc)


class RelatedWorkTests(unittest.TestCase):
    def test_prior_art_credited(self):
        for doc in ("JUDGE.md", "DEVPOST.md"):
            sec = section(read(doc), "not just a benchmark diff")
            self.assertIsNotNone(sec, doc)
            for name in ("compare.py", "cbdr", "2405.15610"):
                self.assertIn(name, sec, f"{doc}: {name}")


class RenderedReportTests(unittest.TestCase):
    def render(self, log):
        return subprocess.run([sys.executable, os.path.join(ROOT, "examples", "render_log.py"), log],
                              cwd=ROOT, capture_output=True, text=True)

    def check(self, log_glob, committed, must):
        logs = glob.glob(os.path.join(ROOT, log_glob))
        self.assertEqual(len(logs), 1, logs)
        proc = self.render(logs[0])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, read(committed))
        for s in must:
            self.assertIn(s, proc.stdout)

    def test_demo_report_is_rendered_from_the_committed_log(self):
        self.check("examples/logs/*.log", "examples/reports/steer_by_wire.txt",
                   ("12.96x", "REGRESSION", "OVERALL EXIT CODE: 1", "AGENT CHECK: OK"))

    def test_fixed_report_is_rendered_from_the_committed_log(self):
        self.check("examples/logs/fixed/*.log", "examples/reports/fixed.txt",
                   ("PAR", "OVERALL EXIT CODE: 0", "AGENT CHECK: OK"))

    def test_render_uses_the_cli_table(self):
        src = read("examples/render_log.py")
        self.assertIn("_print_ab_report", src)

    def test_readme_links_reports(self):
        self.assertIn("examples/reports/", read("README.md"))

    def test_judge_opens_with_30_second_evidence(self):
        text = read("JUDGE.md")
        ev, one = text.find("QNX evidence in 30 seconds"), text.find("## 1.")
        self.assertNotEqual(ev, -1)
        self.assertLess(ev, one)
        self.assertIn("examples/reports/", text[ev:one])


class FailureModesTests(unittest.TestCase):
    def test_messages_are_real(self):
        sec = section(read("README.md"), "Failure modes")
        self.assertIsNotNone(sec)
        rows = [l for l in sec.splitlines() if l.startswith("|") and not re.match(r"^\|[\s:-]+\|", l)][1:]
        self.assertGreaterEqual(len(rows), 3)
        src = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(ROOT, "src", "*.py")))
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertEqual(len(cells), 3, row)
            msgs = re.findall(r"`([^`]+)`", cells[1])
            self.assertTrue(msgs, row)
            for m in msgs:
                self.assertIn(m, src, f"message not in src/: {m}")
            self.assertRegex(cells[2], r"^`?\d+`?$", row)
        self.assertTrue(any("agent" in r.lower() for r in rows))


GOOD = {"measure_policy": "FIFO", "measure_prio": "60", "reporter_prio": "10", "runmask": "0x1",
        "resmgr": "/dev/qnxflow", "resmgr_read_ok": "1", "msgsend_batches": "2"}


class OsIdentityTests(unittest.TestCase):
    def test_agent_prints_uname(self):
        src = read("include/qnx_flow_agent.h")
        self.assertIn("uname(", src)
        for key in ("sysname=", "release=", "machine="):
            self.assertIn(key, src)

    def test_require_os(self):
        self.assertEqual(agent_failures({"agent": dict(GOOD)}, 2), [])
        self.assertTrue(agent_failures({"agent": dict(GOOD)}, 2, require_os=True))
        self.assertTrue(agent_failures({"agent": dict(GOOD, sysname="Linux")}, 2, require_os=True))
        self.assertEqual(agent_failures({"agent": dict(GOOD, sysname="QNX", release="8.0.0")}, 2,
                                        require_os=True), [])

    def test_ab_pipeline_requires_os(self):
        self.assertIn("require_os=True", inspect.getsource(cli.run_ab_pipeline))

    def test_agent_check_line_shows_os(self):
        payload = {"verdicts": {}, "agent": dict(GOOD, sysname="QNX", release="8.0.0"),
                   "agent_failures": [], "exit_code": 0}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._print_ab_report(payload, {"complete": True})
        self.assertIn("os=QNX 8.0.0", out.getvalue())


if __name__ == "__main__":
    unittest.main()
