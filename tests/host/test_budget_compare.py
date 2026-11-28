"""Fixed budget vs same-boot A/B on the committed v2 data (brief 09, 2026-11-28).

Found 2026-11-28: other QNX timing tools in this hackathon gate on a fixed budget (an absolute p99 or
deadline limit). Our docs never said why a same-boot A/B comparison catches what a budget misses.

The fixed-budget rule (illustrative, chosen after the runs, not pre-registered; the only rule scored):
  budget  = the slowest baseline (A) sample of that case in that run, i.e. the tightest budget the
            unchanged code itself never breaks;
  flagged = the candidate's (B) nearest-rank p99 > budget, where p99 = sorted(B)[min(n-1, floor(0.99*n))].
  Scored against the same pre-registered labels (eval/v2/labels.jsonl, expected_regression) on all 18 cases.

Contract:
  docs/budget_compare.py (no arguments) prints a deterministic markdown table with one row per
  (run, method): runs "TCG (emulated)", "KVM run 1", "KVM run 2"; methods "fixed budget" and "qnx-flow";
  columns TP, TN, FP, FN. Budget cells are computed from the committed serial logs with the rule above;
  qnx-flow cells come from each run's results.json "scores". Every case the budget gets wrong is named.
  Its exact output appears in the "not just a benchmark diff" section of JUDGE.md and DEVPOST.md, which
  also say the rule was "not pre-registered" and define the budget. No doc names another entrant's project.
"""
import json
import math
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.serial_parser import parse_serial  # noqa: E402

RUNS = (
    ("TCG (emulated)", "eval/v2/logs/2026-11-27-tcg.log", "eval/v2/results.json"),
    ("KVM run 1", "eval/kvm/run1/v2.log", "eval/kvm/run1/v2-results.json"),
    ("KVM run 2", "eval/kvm/run2/v2.log", "eval/kvm/run2/v2-results.json"),
)
OTHER_ENTRIES = ("pulseproof", "pulsestudio", "latencylens", "latency lens", "cerex", "qnx-mcp")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def labels():
    out = {}
    for line in read("eval/v2/labels.jsonl").splitlines():
        if line.strip():
            d = json.loads(line)
            out[d["name"]] = d["expected_regression"]
    return out


def budget_outcomes(log):
    with open(os.path.join(ROOT, log), encoding="utf-8", errors="replace") as f:
        samples = parse_serial(f)["ab_samples"]
    lab, out = labels(), {}
    for name, s in samples.items():
        a, b = sorted(s["A"]), sorted(s["B"])
        p99 = b[min(len(b) - 1, math.floor(0.99 * len(b)))]
        flagged = p99 > a[-1]
        out[name] = ("tp" if flagged else "fn") if lab[name] else ("fp" if flagged else "tn")
    return out


def counts(outcomes):
    return {k: sum(1 for v in outcomes.values() if v == k) for k in ("tp", "tn", "fp", "fn")}


def section(text, heading):
    m = re.search(rf"^##+ [^\n]*{re.escape(heading)}[^\n]*\n(.*?)(?=^##+ |\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else None


def run_script():
    return subprocess.run([sys.executable, "docs/budget_compare.py"], cwd=ROOT, capture_output=True, text=True)


class BudgetRuleTests(unittest.TestCase):
    def test_rule_anchor(self):
        # Hand-checked 2026-11-28 so a bug in this file's own rule is caught too.
        self.assertEqual(counts(budget_outcomes(RUNS[0][1])), {"tp": 5, "tn": 8, "fp": 1, "fn": 4})
        self.assertEqual(len(budget_outcomes(RUNS[0][1])), 18)


class BudgetTableTests(unittest.TestCase):
    def test_table_matches_logs_and_results(self):
        proc = run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        self.assertEqual(out, run_script().stdout)
        lines = out.splitlines()
        for label, log, res in RUNS:
            outcomes = budget_outcomes(log)
            expected = {"fixed budget": counts(outcomes),
                        "qnx-flow": json.load(open(os.path.join(ROOT, res)))["scores"]}
            for method, sc in expected.items():
                rows = [l for l in lines if l.startswith("|") and label in l and method in l]
                self.assertEqual(len(rows), 1, f"{label} / {method}: {rows}")
                cells = [c.strip().strip("`*") for c in rows[0].strip("|").split("|")]
                self.assertEqual(cells[-4:], [str(sc[k]) for k in ("tp", "tn", "fp", "fn")], rows[0])
            for name, kind in outcomes.items():
                if kind in ("fp", "fn"):
                    self.assertIn(name, out, f"{label}: budget {kind} {name} not named")

    def test_output_in_docs(self):
        out = run_script().stdout.strip()
        self.assertTrue(out)
        for doc in ("JUDGE.md", "DEVPOST.md"):
            sec = section(read(doc), "not just a benchmark diff")
            self.assertIsNotNone(sec, doc)
            self.assertIn(out, sec, doc)
            low = sec.lower()
            self.assertIn("not pre-registered", low, doc)
            self.assertIn("fixed budget", low, doc)
            self.assertIn("slowest baseline", low, doc)

    def test_no_other_entrant_named(self):
        for doc in ("README.md", "JUDGE.md", "DEVPOST.md"):
            low = read(doc).lower()
            for name in OTHER_ENTRIES:
                self.assertNotIn(name, low, f"{doc} names {name}")


if __name__ == "__main__":
    unittest.main()
