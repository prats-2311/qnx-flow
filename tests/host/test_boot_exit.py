"""The guest must make QEMU exit cleanly when the suite ends.

Found live on 2026-11-27: `shutdown -b -S system` halts QNX ("safe to reboot") but QEMU keeps
running, so every run hit the 25 s timeout (exit 124) and all-green runs reported FAIL.
QNX `shutdown` usage: "-b  Shut down but do not reboot". Rebooting instead, with QEMU's
`-no-reboot`, exits QEMU with code 0 (verified live: 1.8 s, exit 0, overall_passed True).

Contract: src/image.py exposes render_ifs_start() -> str (the ifs_start.custom contents).
"""
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.config import QnxConfig  # noqa: E402
from src.image import render_ifs_start  # noqa: E402
from src.runner import build_runner_argv  # noqa: E402


class BootExitTests(unittest.TestCase):
    def test_ifs_start_reboots_instead_of_halting(self):
        script = render_ifs_start()
        self.assertIn("/proc/boot/test_runner", script)
        shutdown_lines = [l for l in script.splitlines() if "shutdown" in l]
        self.assertEqual(len(shutdown_lines), 1)
        line = shutdown_lines[0]
        self.assertIn("-S reboot", line)
        self.assertNotIn(" -b", line)
        self.assertNotIn("-S system", line)

    def test_shutdown_runs_after_the_suite(self):
        script = render_ifs_start()
        self.assertLess(script.index("/proc/boot/test_runner"), script.index("shutdown"))

    def test_qemu_turns_guest_reboot_into_exit(self):
        argv = build_runner_argv(ROOT, os.path.join(ROOT, "build", "qemu_target"), QnxConfig(), native=True)
        self.assertIn("-no-reboot", argv)

    def test_legacy_spike_script_does_not_halt(self):
        text = open(os.path.join(ROOT, "qnx", "qnx-run"), encoding="utf-8").read()
        self.assertNotIn("shutdown -b", text)


if __name__ == "__main__":
    unittest.main()
