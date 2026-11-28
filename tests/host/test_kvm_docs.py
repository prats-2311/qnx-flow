"""KVM results in the docs (brief 08, 2026-11-28).

Committed in d0e2ff4: two KVM runs (GCP n2-standard-4, nested virtualisation) at fbad88c.
  eval/kvm/run{1,2}/v{1,2}.log + .env.json + v{1,2}-results.json
  examples/logs/kvm/run{1,2}/steer.log, fixed.log + .env.json
Run 1 came from a git archive (git_commit "unknown"); run 2 from a clone. Both are published:
v2 run 1 has one false alarm (v2_mem_8pct), run 2 has none.

Contract:
  examples/demo_summary.py --env <log> labels each line from the log's .env.json accelerator:
    kvm -> "QEMU KVM (nested virtualisation)"; tcg -> "QEMU (emulated)" (the default output, without
    --env, is unchanged). For both KVM steer logs, every printed line appears verbatim in README.md and JUDGE.md.
  docs/kvm_table.py prints a markdown table of the four KVM results files (run, eval, tp, tn, fp, fn,
    plus the v2_mem_8pct ratio); its output appears verbatim in README.md and JUDGE.md.
  DEVPOST.md names both demo ratios, v2_mem_8pct, and both of its KVM ratios (3 decimals).
  docs/sweep_compare.py <results.json>... prints a deterministic SVG identical to the committed
    docs/img/v2-sweep-tcg-kvm.svg, with every v2_cpu_*pct median ratio of every input (3 decimals);
    README.md shows it.
  No doc still says every timing is emulated or KVM is unmeasured. JUDGE.md's limits say the KVM runs
    are nested virtualisation, not bare metal, and that run 1's git_commit is unknown.
  The KVM sidecars use accel kvm, contain no home path, and run 2's git_commit is an ancestor of HEAD.
"""
import glob
import json
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = ("README.md", "JUDGE.md", "DEVPOST.md")
RUNS = ("run1", "run2")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def results(run, ev):
    return json.load(open(os.path.join(ROOT, "eval", "kvm", run, f"{ev}-results.json")))


def py(*args):
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)


class KvmDemoLinesTests(unittest.TestCase):
    def test_kvm_demo_lines_are_labelled_and_in_docs(self):
        readme, judge = read("README.md"), read("JUDGE.md")
        for run in RUNS:
            proc = py("examples/demo_summary.py", "--env", f"examples/logs/kvm/{run}/steer.log")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            lines = [l for l in proc.stdout.splitlines() if l.strip()]
            self.assertGreaterEqual(len(lines), 2)
            for line in lines:
                self.assertIn("QEMU KVM (nested virtualisation)", line)
                self.assertNotIn("emulated", line)
                self.assertIn(line, readme, f"README missing: {line}")
                self.assertIn(line, judge, f"JUDGE missing: {line}")

    def test_tcg_log_with_env_keeps_emulated_label(self):
        log = glob.glob(os.path.join(ROOT, "examples", "logs", "*.log"))[0]
        proc = py("examples/demo_summary.py", "--env", log)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("QEMU (emulated)", proc.stdout)
        self.assertEqual(proc.stdout, py("examples/demo_summary.py", log).stdout)


class KvmTableTests(unittest.TestCase):
    def test_table_matches_results_and_is_in_docs(self):
        proc = py("docs/kvm_table.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.strip()
        for run in RUNS:
            for ev in ("v1", "v2"):
                s = results(run, ev)["scores"]
                row = [l for l in out.splitlines() if run in l and f"| {ev} " in l]
                self.assertEqual(len(row), 1, f"{run} {ev}: {row}")
                for k in ("tp", "tn", "fp", "fn"):
                    self.assertRegex(row[0], rf"\|\s*{s[k]}\s*\|", f"{run} {ev} {k}")
            ratio = results(run, "v2")["verdicts"]["v2_mem_8pct"]["median_ratio"]
            self.assertIn(f"{ratio:.3f}", out)
        self.assertIn(out, read("README.md"))
        self.assertIn(out, read("JUDGE.md"))

    def test_devpost_names_kvm_numbers(self):
        text = read("DEVPOST.md")
        self.assertIn("v2_mem_8pct", text)
        for run in RUNS:
            ratio = results(run, "v2")["verdicts"]["v2_mem_8pct"]["median_ratio"]
            self.assertIn(f"{ratio:.3f}", text)
        sys.path.insert(0, ROOT)
        from src.abharness import verdicts_from_samples
        from src.serial_parser import parse_serial
        for run in RUNS:
            with open(os.path.join(ROOT, "examples", "logs", "kvm", run, "steer.log"), errors="replace") as f:
                v = verdicts_from_samples(parse_serial(f)["ab_samples"])
            self.assertIn(f"{v['steer_refactor_semaphore']['median_ratio']:.2f}x", text)


class SweepCompareTests(unittest.TestCase):
    def test_chart(self):
        inputs = ["eval/v2/results.json", "eval/kvm/run1/v2-results.json", "eval/kvm/run2/v2-results.json"]
        proc = py("docs/sweep_compare.py", *inputs)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.lstrip().startswith("<svg"))
        self.assertEqual(proc.stdout, read("docs/img/v2-sweep-tcg-kvm.svg"))
        self.assertEqual(proc.stdout, py("docs/sweep_compare.py", *inputs).stdout)
        for path in inputs:
            for name, res in json.load(open(os.path.join(ROOT, path)))["verdicts"].items():
                if name.startswith("v2_cpu_") and name.endswith("pct"):
                    self.assertIn(f"{res['median_ratio']:.3f}", proc.stdout, f"{path} {name}")
        self.assertIn("docs/img/v2-sweep-tcg-kvm.svg", read("README.md"))


class StaleTextTests(unittest.TestCase):
    def test_no_doc_says_all_emulated_or_kvm_unmeasured(self):
        for doc in DOCS:
            for line in read(doc).splitlines():
                low = line.lower()
                self.assertNotIn("every timing in this repository is", low, f"{doc}: {line[:120]}")
                if "kvm" in low:
                    self.assertNotRegex(low, r"not (yet )?measured|unmeasured", f"{doc}: {line[:120]}")

    def test_limits_describe_the_kvm_runs(self):
        text = read("JUDGE.md")
        m = re.search(r"^## [^\n]*Honest Limits[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S | re.I)
        self.assertIsNotNone(m)
        lim = m.group(1).lower()
        self.assertIn("nested", lim)
        self.assertRegex(lim, r"bare[ -]metal")
        self.assertIn("unknown", lim)


class KvmSidecarTests(unittest.TestCase):
    def test_sidecars(self):
        cars = glob.glob(os.path.join(ROOT, "eval", "kvm", "run*", "*.env.json")) + \
            glob.glob(os.path.join(ROOT, "examples", "logs", "kvm", "run*", "*.env.json"))
        self.assertEqual(len(cars), 8)
        for car in cars:
            raw = open(car).read()
            env = json.loads(raw)
            self.assertEqual(env["accel"], "kvm", car)
            self.assertNotRegex(raw, r"/(Users|home)/", car)
            if "/run2/" in car:
                ok = subprocess.run(["git", "merge-base", "--is-ancestor", env["git_commit"], "HEAD"],
                                    cwd=ROOT, capture_output=True).returncode == 0
                self.assertTrue(ok, car)


if __name__ == "__main__":
    unittest.main()
