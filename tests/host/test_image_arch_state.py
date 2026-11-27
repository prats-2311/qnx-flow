"""mkqnximage remembers the last --arch in build/qemu_target/local/options.

Found by Antigravity in brief 04 (fixed in 654d4bd without a test; this test added in review):
after an aarch64le run, an x86_64 run without an explicit --arch built an ARM IFS, and
qemu-system-x86_64 hung at "Booting from ROM..".

Contract:
  build_image_argv always passes --arch=<config.target_arch>, including the x86_64 default.
  assemble_test_image deletes a stale <target_dir>/local/options before running mkqnximage.
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)

from src.config import QnxConfig  # noqa: E402
from src.image import assemble_test_image, build_image_argv  # noqa: E402


class ImageArchStateTests(unittest.TestCase):
    def test_x86_default_passes_arch_explicitly(self):
        argv = build_image_argv(ROOT, os.path.join(ROOT, "build", "qemu_target"), QnxConfig(), native=True)
        self.assertIn("--arch=x86_64", argv)

    def test_aarch64_passes_arch(self):
        argv = build_image_argv(ROOT, os.path.join(ROOT, "build", "qemu_target"),
                                QnxConfig(target_arch="aarch64le"), native=True)
        self.assertIn("--arch=aarch64le", argv)

    def test_stale_options_file_removed_before_mkqnximage(self):
        with tempfile.TemporaryDirectory() as target:
            options = os.path.join(target, "local", "options")
            os.makedirs(os.path.dirname(options))
            open(options, "w").write("OPT_ARCH='aarch64le'\n")
            seen = {}

            def fake_run(cmd, **kwargs):
                seen["options_present"] = os.path.exists(options)
                return mock.Mock(returncode=0, stdout="", stderr="")

            with mock.patch("src.image.subprocess.run", side_effect=fake_run):
                ok = assemble_test_image(ROOT, "/bin/true", target, QnxConfig(), native=True)
        self.assertTrue(ok)
        self.assertFalse(seen["options_present"])


if __name__ == "__main__":
    unittest.main()
