"""The evaluation is pre-registered: labels and decision rules are committed before any run.

Files:
  eval/labels.jsonl         one JSON object per line:
                            {"name", "expected_regression": bool, "category", "rationale"}
  eval/seeded_cases.c       the suite; one QNX_AB_CASE(suite, <name>, <baseline_fn>, <candidate_fn>, <n>)
                            per label, nothing more, nothing less
  eval/PREREGISTRATION.md   contains the lines
                              labels_sha256: <sha256 of eval/labels.jsonl>
                              threshold: <float>
                              alpha: <float>
                              min_n: <int>
  eval/run_eval.py          module constants THRESHOLD, ALPHA, MIN_N equal to the pre-registered
                            values; verdicts come from raw samples via src.abharness, never from
                            guest-printed [QNX-FLOW-AB] verdict lines.

Ordering: once eval/results.json is committed, the commit that first added eval/labels.jsonl must
be a strict ancestor of the commit that first added eval/results.json.
"""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
EVAL = os.path.join(ROOT, "eval")


def load_labels():
    with open(os.path.join(EVAL, "labels.jsonl"), encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def prereg():
    text = open(os.path.join(EVAL, "PREREGISTRATION.md"), encoding="utf-8").read()
    out = {}
    for key in ("labels_sha256", "threshold", "alpha", "min_n"):
        m = re.search(rf"^{key}:\s*(\S+)\s*$", text, re.M)
        if m:
            out[key] = m.group(1)
    return out


def run_eval_module():
    spec = importlib.util.spec_from_file_location("run_eval", os.path.join(EVAL, "run_eval.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


class LabelSetTests(unittest.TestCase):
    def test_label_schema_and_balance(self):
        labels = load_labels()
        self.assertGreaterEqual(len(labels), 20)
        names = [l["name"] for l in labels]
        self.assertEqual(len(names), len(set(names)), "duplicate label names")
        for l in labels:
            self.assertIsInstance(l["expected_regression"], bool, l["name"])
            self.assertTrue(l.get("category"), l["name"])
            self.assertTrue(l.get("rationale"), l["name"])
        pos = sum(l["expected_regression"] for l in labels)
        self.assertGreaterEqual(pos, 8)
        self.assertGreaterEqual(len(labels) - pos, 8)

    def test_includes_priority_inversion_and_faster_controls(self):
        labels = load_labels()
        cats = {(l["category"], l["expected_regression"]) for l in labels}
        self.assertIn(("priority_inversion", True), cats)
        self.assertIn(("faster", False), cats)
        self.assertIn(("identical", False), cats)

    def test_labels_match_seeded_cases_exactly(self):
        src = open(os.path.join(EVAL, "seeded_cases.c"), encoding="utf-8").read()
        src = re.sub(r"#define[^\n]*", "", src)  # ignore macro definitions
        cases = re.findall(r"QNX_AB_CASE\s*\(\s*[^,]+,\s*(\w+)\s*,", src)
        self.assertEqual(len(cases), len(set(cases)), "a case is registered twice")
        self.assertEqual(sorted(cases), sorted(l["name"] for l in load_labels()))


class PreregistrationTests(unittest.TestCase):
    def test_hash_matches_labels_file(self):
        digest = hashlib.sha256(open(os.path.join(EVAL, "labels.jsonl"), "rb").read()).hexdigest()
        self.assertEqual(prereg().get("labels_sha256"), digest)

    def test_decision_rules_match_run_eval(self):
        p, mod = prereg(), run_eval_module()
        self.assertAlmostEqual(float(p["threshold"]), mod.THRESHOLD)
        self.assertAlmostEqual(float(p["alpha"]), mod.ALPHA)
        self.assertEqual(int(p["min_n"]), mod.MIN_N)

    def test_labels_committed_before_results(self):
        if not os.path.exists(os.path.join(EVAL, "results.json")):
            self.skipTest("no results yet")
        tracked = git("ls-files", "--error-unmatch", "eval/results.json").returncode == 0
        if not tracked:
            self.skipTest("results.json not committed yet")

        def added_in(path):
            # Newest commit that added the path: a simulated results.json existed in 63d9af6
            # and was deleted in ed60043, so the oldest addition is not the current file.
            out = git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()
            return out[0] if out else None

        labels_c, results_c = added_in("eval/labels.jsonl"), added_in("eval/results.json")
        self.assertIsNotNone(labels_c)
        self.assertNotEqual(labels_c, results_c, "labels and results added in the same commit")
        self.assertEqual(git("merge-base", "--is-ancestor", labels_c, results_c).returncode, 0)

    def test_results_record_the_preregistered_hash(self):
        path = os.path.join(EVAL, "results.json")
        if not os.path.exists(path):
            self.skipTest("no results yet")
        results = json.load(open(path, encoding="utf-8"))
        self.assertEqual(results["labels_sha256"], prereg()["labels_sha256"])


class RunEvalUsesSamplesTests(unittest.TestCase):
    def test_verdicts_come_from_samples_not_guest_claims(self):
        base = [1000 + (i * 7) % 23 for i in range(30)]
        slow = [int(v * 1.5) for v in base]
        log = ["[QNX-FLOW-REPORT-START]",
               '[QNX-FLOW-AB-SAMPLES] name="reg_x" arm=A cycles=' + ",".join(map(str, base)),
               '[QNX-FLOW-AB-SAMPLES] name="reg_x" arm=B cycles=' + ",".join(map(str, slow)),
               '[QNX-FLOW-AB] name="reg_x" verdict=PAR',  # a guest claim that must be ignored
               '[QNX-FLOW-AB-SAMPLES] name="ctl_y" arm=A cycles=' + ",".join(map(str, base)),
               '[QNX-FLOW-AB-SAMPLES] name="ctl_y" arm=B cycles=' + ",".join(map(str, base)),
               "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0",
               "[QNX-FLOW-REPORT-END]"]
        labels = [{"name": "reg_x", "expected_regression": True, "category": "cpu", "rationale": "t"},
                  {"name": "ctl_y", "expected_regression": False, "category": "identical", "rationale": "t"}]
        with tempfile.TemporaryDirectory() as tmp:
            log_p, lab_p, out_p = (os.path.join(tmp, n) for n in ("serial.log", "labels.jsonl", "out.json"))
            open(log_p, "w").write("\n".join(log) + "\n")
            open(lab_p, "w").write("\n".join(json.dumps(l) for l in labels) + "\n")
            proc = subprocess.run([sys.executable, os.path.join(EVAL, "run_eval.py"),
                                   "--log", log_p, "--labels", lab_p, "--out", out_p],
                                  capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.load(open(out_p))
        self.assertEqual(out["measured"]["reg_x"], "REGRESSION")
        self.assertEqual(out["measured"]["ctl_y"], "PAR")
        self.assertEqual((out["scores"]["tp"], out["scores"]["tn"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
