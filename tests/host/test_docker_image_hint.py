"""A clear hint when the qnx-dev Docker image is missing or built for the wrong platform (dry run, 2026-12-09).

Found: qnx-dev had been rebuilt without --platform on an Apple-silicon Mac (linux/arm64). qnx-flow
always runs it as linux/amd64, so Docker printed "Unable to find image 'qnx-dev:latest' locally ...
pull access denied", which says nothing about the cause or the fix.

Contract:
  src/compiler.py docker_failure_hint(stderr, image, run=subprocess.run) -> str | None
    * None unless stderr shows Docker could not find the image for the platform ("Unable to find image",
      "pull access denied" or "does not match the specified platform");
    * otherwise inspects the local image (`docker image inspect <image> --format ...`, through `run`):
        - found with an architecture other than amd64: names "linux/<arch>" and says it runs as linux/amd64;
        - not found: says the image is not built;
      and always gives the fix: "docker build --platform linux/amd64 -t <image> qnx/".
  compile_test prints that hint after Docker's own error (Docker mode only).
"""
import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.config import QnxConfig  # noqa: E402
from src import compiler  # noqa: E402

NOT_FOUND = ("Unable to find image 'qnx-dev:latest' locally\n"
             "docker: Error response from daemon: pull access denied for qnx-dev, repository does not exist\n")


def fake_run(arch=None):
    def run(cmd, **kwargs):
        assert cmd[:3] == ["docker", "image", "inspect"], cmd
        if arch is None:
            return subprocess.CompletedProcess(cmd, 1, "", "Error: No such image")
        return subprocess.CompletedProcess(cmd, 0, f"linux/{arch}\n", "")
    return run


class DockerFailureHintTests(unittest.TestCase):
    def test_unrelated_error_gives_no_hint(self):
        self.assertIsNone(compiler.docker_failure_hint("error: expected ';' before '}'", "qnx-dev",
                                                       run=fake_run("amd64")))

    def test_wrong_platform_named_with_fix(self):
        hint = compiler.docker_failure_hint(NOT_FOUND, "qnx-dev", run=fake_run("arm64"))
        self.assertIn("linux/arm64", hint)
        self.assertIn("linux/amd64", hint)
        self.assertIn("docker build --platform linux/amd64 -t qnx-dev qnx/", hint)

    def test_missing_image_with_fix(self):
        hint = compiler.docker_failure_hint(NOT_FOUND, "qnx-dev", run=fake_run(None))
        self.assertIn("not built", hint)
        self.assertNotIn("linux/arm64", hint)
        self.assertIn("docker build --platform linux/amd64 -t qnx-dev qnx/", hint)

    def test_each_marker_alone_triggers(self):
        for err in ("Unable to find image 'qnx-dev:latest' locally",
                    "docker: Error response from daemon: pull access denied for qnx-dev",
                    "image with reference qnx-dev was found but does not match the specified platform"):
            self.assertIsNotNone(compiler.docker_failure_hint(err, "qnx-dev", run=fake_run("arm64")), err)

    def test_platform_mismatch_message_and_custom_image(self):
        err = "docker: image with reference my-img was found but does not match the specified platform\n"
        hint = compiler.docker_failure_hint(err, "my-img", run=fake_run("arm64"))
        self.assertIn("docker build --platform linux/amd64 -t my-img qnx/", hint)


class CompileTestPrintsHintTests(unittest.TestCase):
    def _compile(self, native, inspect_arch="arm64"):
        def run(cmd, **kwargs):
            if cmd[:3] == ["docker", "image", "inspect"]:
                return fake_run(inspect_arch)(cmd, **kwargs)
            return subprocess.CompletedProcess(cmd, 125, "", NOT_FOUND)
        err = io.StringIO()
        with mock.patch.object(compiler.subprocess, "run", side_effect=run), redirect_stderr(err):
            ok = compiler.compile_test("/tmp", "a.c", "build/a", QnxConfig(), native=native)
        return ok, err.getvalue()

    def test_docker_mode_prints_hint(self):
        ok, err = self._compile(native=False)
        self.assertFalse(ok)
        self.assertIn("pull access denied", err)
        self.assertIn("docker build --platform linux/amd64 -t qnx-dev qnx/", err)

    def test_native_mode_prints_no_hint(self):
        ok, err = self._compile(native=True)
        self.assertFalse(ok)
        self.assertNotIn("docker build", err)


if __name__ == "__main__":
    unittest.main()
