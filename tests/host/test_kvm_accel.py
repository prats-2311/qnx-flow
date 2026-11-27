"""KVM acceleration, and an environment record written at run time instead of asserted later.

Found in review 2026-11-27: eval/run_eval.py labels the accelerator from a CLI default
("QEMU TCG (emulated)") and reads the git commit when scoring, not when the run happened.

Contract:
  QnxConfig.accel: "tcg" (default) | "kvm"; load_config raises ValueError for anything else.
  build_runner_argv(..., config):
    tcg -> unchanged QEMU argv ("-cpu", "max"; no kvm anywhere)
    kvm -> adds "-accel", "kvm" and uses "-cpu", "host" instead of "-cpu", "max";
           in Docker mode also passes "--device", "/dev/kvm" to docker run (before the image name).
  qnx-flow ab --accel tcg|kvm --save-log PATH
    writes the raw serial output to PATH and PATH + ".env.json" with
    {"accel", "qemu_argv": [...], "git_commit": <HEAD at run time>, "suite", "timestamp"}.
  eval/run_eval.py --log PATH
    reads PATH + ".env.json" when present: environment.accelerator is "QEMU TCG (emulated)" for
    tcg and "QEMU/KVM" for kvm, environment.git_commit is the sidecar's commit;
    without a sidecar, environment.accelerator is "unknown".
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src import cli  # noqa: E402
from src.config import QnxConfig, load_config  # noqa: E402
from src.runner import build_runner_argv  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402

TARGET = os.path.join(ROOT, "build", "qemu_target")
BASE = [1000 + (i * 7) % 23 for i in range(30)]
LOG_LINES = ["[QNX-FLOW-REPORT-START]",
             "[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1",
             "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
             "[QNX-FLOW-AGENT] msgsend_batches=1",
             '[QNX-FLOW-AB-SAMPLES] name="ctl_y" arm=A cycles=' + ",".join(map(str, BASE)),
             '[QNX-FLOW-AB-SAMPLES] name="ctl_y" arm=B cycles=' + ",".join(map(str, BASE)),
             "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0",
             "[QNX-FLOW-REPORT-END]"]


def pair(argv, flag):
    i = argv.index(flag)
    return argv[i + 1]


class AccelConfigTests(unittest.TestCase):
    def test_default_is_tcg(self):
        self.assertEqual(QnxConfig().accel, "tcg")

    def test_load_config_validates_accel(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "qnx-flow.json")
            json.dump({"accel": "kvm"}, open(path, "w"))
            self.assertEqual(load_config(tmp).accel, "kvm")
            json.dump({"accel": "fast"}, open(path, "w"))
            with self.assertRaises(ValueError):
                load_config(tmp)


class RunnerArgvTests(unittest.TestCase):
    def test_tcg_unchanged(self):
        argv = build_runner_argv(ROOT, TARGET, QnxConfig(), native=True)
        self.assertEqual(pair(argv, "-cpu"), "max")
        self.assertNotIn("kvm", " ".join(argv))

    def test_kvm_native(self):
        argv = build_runner_argv(ROOT, TARGET, QnxConfig(accel="kvm"), native=True)
        self.assertEqual(pair(argv, "-accel"), "kvm")
        self.assertEqual(pair(argv, "-cpu"), "host")
        self.assertNotIn("max", argv)

    def test_kvm_docker_passes_device(self):
        cfg = QnxConfig(accel="kvm")
        argv = build_runner_argv(ROOT, TARGET, cfg, native=False)
        self.assertEqual(pair(argv, "--device"), "/dev/kvm")
        self.assertLess(argv.index("--device"), argv.index(cfg.docker_image))
        self.assertEqual(pair(argv, "-accel"), "kvm")


class SaveLogTests(unittest.TestCase):
    def test_ab_save_log_writes_serial_and_env_sidecar(self):
        report = parse_serial(LOG_LINES)
        report["exit_code"] = 0
        report["raw_output"] = "\n".join(LOG_LINES) + "\n"
        seen = {}

        def fake_exec(ws, target, cfg, native=None):
            seen["accel"] = cfg.accel
            return report

        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "run.log")
            old = os.getcwd()
            os.chdir(ROOT)
            try:
                with (mock.patch("src.cli.compile_test", return_value=True),
                      mock.patch("src.cli.assemble_test_image", return_value=True),
                      mock.patch("src.cli.execute_qemu_test", side_effect=fake_exec),
                      mock.patch.object(sys, "argv", ["qnx-flow", "ab", "--suite", "tests/live_ab_smoke.c",
                                                      "--native", "--accel", "kvm", "--save-log", log]),
                      contextlib.redirect_stdout(io.StringIO())):
                    with self.assertRaises(SystemExit):
                        cli.main()
            finally:
                os.chdir(old)
            self.assertEqual(open(log).read(), report["raw_output"])
            env = json.load(open(log + ".env.json"))
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        self.assertEqual(seen["accel"], "kvm")
        self.assertEqual(env["accel"], "kvm")
        self.assertIn("-accel", env["qemu_argv"])
        self.assertEqual(env["git_commit"], head)
        self.assertEqual(env["suite"], "tests/live_ab_smoke.c")


class RunEvalEnvironmentTests(unittest.TestCase):
    def score(self, sidecar):
        labels = [{"name": "ctl_y", "expected_regression": False, "category": "identical", "rationale": "t"}]
        with tempfile.TemporaryDirectory() as tmp:
            log, lab, out = (os.path.join(tmp, n) for n in ("serial.log", "labels.jsonl", "out.json"))
            open(log, "w").write("\n".join(LOG_LINES) + "\n")
            open(lab, "w").write(json.dumps(labels[0]) + "\n")
            if sidecar is not None:
                json.dump(sidecar, open(log + ".env.json", "w"))
            subprocess.run([sys.executable, os.path.join(ROOT, "eval", "run_eval.py"),
                            "--log", log, "--labels", lab, "--out", out],
                           cwd=ROOT, capture_output=True, text=True)
            return json.load(open(out))["environment"]

    def test_sidecar_sets_accelerator_and_commit(self):
        env = self.score({"accel": "kvm", "qemu_argv": ["-accel", "kvm"], "git_commit": "abc123",
                          "suite": "s.c", "timestamp": "t"})
        self.assertEqual(env["accelerator"], "QEMU/KVM")
        self.assertEqual(env["git_commit"], "abc123")

    def test_tcg_sidecar_label(self):
        env = self.score({"accel": "tcg", "qemu_argv": [], "git_commit": "abc123", "suite": "s.c", "timestamp": "t"})
        self.assertEqual(env["accelerator"], "QEMU TCG (emulated)")

    def test_no_sidecar_is_unknown(self):
        self.assertEqual(self.score(None)["accelerator"], "unknown")


if __name__ == "__main__":
    unittest.main()
