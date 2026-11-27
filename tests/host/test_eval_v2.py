"""v2 evaluation: a sensitivity sweep and the tail rule, pre-registered, with v1 left untouched.

Files (Claude Code wrote the labels and pre-registration before any v2 case existed):
  eval/v2/labels.jsonl, eval/v2/PREREGISTRATION.md   never edited after commit
  eval/v2/seeded_cases.c                             one QNX_AB_CASE per v2 label
  eval/v2/logs/<date>-<accel>.log (+ .env.json), eval/v2/results.json   from the run

Contract: eval/run_eval.py --prereg <PREREGISTRATION.md>
  reads labels_sha256, threshold, alpha, min_n and, when present, tail_q, tail_threshold,
  tail_alpha, tail_min_n from that file; refuses (non-zero exit, message naming labels_sha256)
  if the --labels file's SHA-256 differs; applies the tail rule only when the tail keys exist.
  Without --prereg it behaves exactly as v1 (module constants, no tail rule).
"""
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
V2 = os.path.join(ROOT, "eval", "v2")
RUN_EVAL = os.path.join(ROOT, "eval", "run_eval.py")


def labels(path=os.path.join(V2, "labels.jsonl")):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def prereg_value(key, path=os.path.join(V2, "PREREGISTRATION.md")):
    m = re.search(rf"^{key}:\s*(\S+)\s*$", open(path, encoding="utf-8").read(), re.M)
    return m.group(1) if m else None


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def run_eval(*args):
    return subprocess.run([sys.executable, RUN_EVAL, *args], cwd=ROOT, capture_output=True, text=True)


class V2LabelTests(unittest.TestCase):
    def test_schema_and_balance(self):
        ls = labels()
        self.assertGreaterEqual(len(ls), 18)
        names = [l["name"] for l in ls]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(n.startswith("v2_") for n in names))
        pos = sum(l["expected_regression"] for l in ls)
        self.assertGreaterEqual(pos, 9)
        self.assertGreaterEqual(len(ls) - pos, 9)
        cats = {(l["category"], l["expected_regression"]) for l in ls}
        for needed in [("tail_latency", True), ("below_threshold", False), ("faster", False),
                       ("identical", False), ("tail_control", False)]:
            self.assertIn(needed, cats)

    def test_cases_match_labels_exactly(self):
        src = open(os.path.join(V2, "seeded_cases.c"), encoding="utf-8").read()
        src = re.sub(r"#define[^\n]*", "", src)
        cases = re.findall(r"QNX_AB_CASE\s*\(\s*[^,]+,\s*(\w+)\s*,", src)
        self.assertEqual(len(cases), len(set(cases)))
        self.assertEqual(sorted(cases), sorted(l["name"] for l in labels()))

    def test_prereg_hash_and_tail_keys(self):
        self.assertEqual(prereg_value("labels_sha256"), sha(os.path.join(V2, "labels.jsonl")))
        for key in ("threshold", "alpha", "min_n", "tail_q", "tail_threshold", "tail_alpha", "tail_min_n", "pairs"):
            self.assertIsNotNone(prereg_value(key), key)


class V2OrderingTests(unittest.TestCase):
    def test_v2_labels_committed_before_v2_results(self):
        results = "eval/v2/results.json"
        if git("ls-files", "--error-unmatch", results).returncode != 0:
            self.skipTest("v2 results not committed yet")

        def added_in(path):
            out = git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()
            return out[0] if out else None

        lab, res = added_in("eval/v2/labels.jsonl"), added_in(results)
        self.assertIsNotNone(lab)
        self.assertNotEqual(lab, res)
        self.assertEqual(git("merge-base", "--is-ancestor", lab, res).returncode, 0)
        self.assertEqual(json.load(open(os.path.join(ROOT, results)))["labels_sha256"], prereg_value("labels_sha256"))


class V1UntouchedTests(unittest.TestCase):
    def test_v1_results_reproduce_from_committed_log(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "v1.json")
            run_eval("--log", "eval/logs/2026-11-27-qemu-tcg.log", "--out", out)
            rescored = json.load(open(out))["scores"]
        committed = json.load(open(os.path.join(ROOT, "eval", "results.json")))["scores"]
        self.assertEqual(rescored, committed)


class PreregFlagTests(unittest.TestCase):
    def make_case(self, tmp, with_tail):
        rng = random.Random(3)
        a = [int(60000 * (1 + rng.uniform(-0.03, 0.03))) for _ in range(200)]
        b = [int(60000 * (1 + rng.uniform(-0.03, 0.03))) for _ in range(200)]
        b = [x * 3 if (i + 1) % 10 == 0 else x for i, x in enumerate(b)]
        log = os.path.join(tmp, "serial.log")
        open(log, "w").write("\n".join([
            "[QNX-FLOW-REPORT-START]",
            '[QNX-FLOW-AB-SAMPLES] name="v2_spike" arm=A cycles=' + ",".join(map(str, a)),
            '[QNX-FLOW-AB-SAMPLES] name="v2_spike" arm=B cycles=' + ",".join(map(str, b)),
            "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0",
            "[QNX-FLOW-REPORT-END]"]) + "\n")
        lab = os.path.join(tmp, "labels.jsonl")
        open(lab, "w").write(json.dumps({"name": "v2_spike", "expected_regression": True,
                                         "category": "tail_latency", "rationale": "t"}) + "\n")
        pre = os.path.join(tmp, "PREREGISTRATION.md")
        lines = [f"labels_sha256: {sha(lab)}", "threshold: 0.10", "alpha: 0.01", "min_n: 10"]
        if with_tail:
            lines += ["tail_q: 0.95", "tail_threshold: 0.25", "tail_alpha: 0.01", "tail_min_n: 100"]
        open(pre, "w").write("\n".join(lines) + "\n")
        return log, lab, pre

    def test_tail_rule_applied_from_prereg(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, lab, pre = self.make_case(tmp, with_tail=True)
            out = os.path.join(tmp, "out.json")
            proc = run_eval("--log", log, "--labels", lab, "--prereg", pre, "--out", out)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.load(open(out))["measured"]["v2_spike"], "REGRESSION")

    def test_no_tail_keys_means_median_rule_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, lab, pre = self.make_case(tmp, with_tail=False)
            out = os.path.join(tmp, "out.json")
            run_eval("--log", log, "--labels", lab, "--prereg", pre, "--out", out)
            self.assertEqual(json.load(open(out))["measured"]["v2_spike"], "PAR")

    def test_refuses_when_labels_do_not_match_prereg(self):
        with tempfile.TemporaryDirectory() as tmp:
            log, lab, pre = self.make_case(tmp, with_tail=True)
            open(lab, "a").write(json.dumps({"name": "sneaked_in", "expected_regression": False,
                                             "category": "identical", "rationale": "t"}) + "\n")
            proc = run_eval("--log", log, "--labels", lab, "--prereg", pre, "--out", os.path.join(tmp, "o.json"))
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("labels_sha256", proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
