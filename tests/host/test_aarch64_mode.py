"""aarch64 runner mode (emulated), so "aarch64le untested" can become "verified under QEMU TCG".

Found 2026-11-27 (Claude Code spike): mkqnximage --type=qemu --arch=aarch64le builds in the
container and boots under TCG with qemu-system-aarch64 -machine virt -cpu cortex-a57. Apple's
HVF does not boot it (GIC issue), and KVM is x86_64-only in this tool for now.

Contract:
  build_runner_argv with config.target_arch == "aarch64le":
    "qemu-system-aarch64", "-machine" "virt", "-cpu" "cortex-a57", "-kernel" "output/ifs.bin",
    "-serial" "stdio", "-no-reboot"; no IDE drive (the ARM virt machine has no IDE bus).
    accel "kvm" with aarch64le raises ValueError.
  qnx/Dockerfile installs qemu-system-arm (the Ubuntu package that ships qemu-system-aarch64).
  qnx-flow ab --arch x86_64|aarch64le overrides target_arch; the .env.json sidecar records "arch".
  Live (QNX_FLOW_LIVE=1): the smoke suite on aarch64le gives ctl_same PAR, reg_double REGRESSION,
  and no agent failures.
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
from src.config import QnxConfig  # noqa: E402
from src.runner import build_runner_argv  # noqa: E402
from src.serial_parser import parse_serial  # noqa: E402

TARGET = os.path.join(ROOT, "build", "qemu_target")
LIVE = os.environ.get("QNX_FLOW_LIVE") == "1"
BASE = [1000 + (i * 7) % 23 for i in range(30)]
LINES = ["[QNX-FLOW-REPORT-START]",
         "[QNX-FLOW-AGENT] measure_policy=FIFO measure_prio=60 reporter_prio=10 runmask=0x1",
         "[QNX-FLOW-AGENT] resmgr=/dev/qnxflow resmgr_read_ok=1",
         "[QNX-FLOW-AGENT] msgsend_batches=1",
         '[QNX-FLOW-AB-SAMPLES] name="c" arm=A cycles=' + ",".join(map(str, BASE)),
         '[QNX-FLOW-AB-SAMPLES] name="c" arm=B cycles=' + ",".join(map(str, BASE)),
         "[QNX-FLOW-SUMMARY] total=0 passed=0 failed=0",
         "[QNX-FLOW-REPORT-END]"]


def pair(argv, flag):
    return argv[argv.index(flag) + 1]


class Aarch64ArgvTests(unittest.TestCase):
    def test_native_aarch64_argv(self):
        argv = build_runner_argv(ROOT, TARGET, QnxConfig(target_arch="aarch64le"), native=True)
        self.assertEqual(argv[0], "qemu-system-aarch64")
        self.assertEqual(pair(argv, "-machine"), "virt")
        self.assertEqual(pair(argv, "-cpu"), "cortex-a57")
        self.assertEqual(pair(argv, "-kernel"), "output/ifs.bin")
        self.assertEqual(pair(argv, "-serial"), "stdio")
        self.assertIn("-no-reboot", argv)
        self.assertNotIn("if=ide", " ".join(argv))

    def test_docker_aarch64_uses_arm_qemu(self):
        argv = build_runner_argv(ROOT, TARGET, QnxConfig(target_arch="aarch64le"), native=False)
        self.assertIn("qemu-system-aarch64", argv)
        self.assertNotIn("qemu-system-x86_64", argv)

    def test_x86_unchanged(self):
        argv = build_runner_argv(ROOT, TARGET, QnxConfig(), native=True)
        self.assertEqual(argv[0], "qemu-system-x86_64")

    def test_kvm_with_aarch64_rejected(self):
        with self.assertRaises(ValueError):
            build_runner_argv(ROOT, TARGET, QnxConfig(target_arch="aarch64le", accel="kvm"), native=True)

    def test_dockerfile_installs_arm_qemu(self):
        self.assertIn("qemu-system-arm", open(os.path.join(ROOT, "qnx", "Dockerfile"), encoding="utf-8").read())


class ArchFlagTests(unittest.TestCase):
    def test_ab_arch_flag_reaches_runner_and_sidecar(self):
        report = parse_serial(LINES)
        report["exit_code"] = 0
        report["raw_output"] = "\n".join(LINES) + "\n"
        seen = {}

        def fake_exec(ws, target, cfg, native=None):
            seen["arch"] = cfg.target_arch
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
                                                      "--native", "--arch", "aarch64le", "--save-log", log]),
                      contextlib.redirect_stdout(io.StringIO())):
                    with self.assertRaises(SystemExit):
                        cli.main()
            finally:
                os.chdir(old)
            env = json.load(open(log + ".env.json"))
        self.assertEqual(seen["arch"], "aarch64le")
        self.assertEqual(env["arch"], "aarch64le")


@unittest.skipUnless(LIVE, "set QNX_FLOW_LIVE=1 to boot QNX")
class LiveAarch64Tests(unittest.TestCase):
    def test_smoke_on_aarch64(self):
        tmp = tempfile.mkdtemp()
        jp = os.path.join(tmp, "ab.json")
        proc = subprocess.run([sys.executable, os.path.join(ROOT, "qnx-flow"), "ab", "--suite",
                               "tests/live_ab_smoke.c", "--arch", "aarch64le", "--timeout", "120", "--json", jp],
                              cwd=ROOT, capture_output=True, text=True, timeout=900)
        self.assertTrue(os.path.exists(jp), proc.stdout + proc.stderr)
        data = json.load(open(jp))
        self.assertEqual(data["agent_failures"], [])
        self.assertEqual(data["verdicts"]["ctl_same"]["verdict"], "PAR")
        self.assertEqual(data["verdicts"]["reg_double"]["verdict"], "REGRESSION")


if __name__ == "__main__":
    unittest.main()
