"""--native with no qcc on PATH fails cleanly, not with a traceback (2026-12-15).

Found while verifying every feature: `./qnx-flow --native build` on a host without the SDP on PATH raised
FileNotFoundError from subprocess.

Contract:
  compile_test(..., native=True) returns False when the compiler executable is missing, and prints to
  stderr the missing tool's name plus the fix: source the SDP environment (qnxsdp-env.sh) or use --docker.
"""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr
from unittest import mock

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.config import QnxConfig  # noqa: E402
from src import compiler  # noqa: E402


class NativeMissingToolTests(unittest.TestCase):
    def test_missing_qcc_returns_false_with_hint(self):
        err = io.StringIO()
        missing = FileNotFoundError(2, "No such file or directory", "qcc")
        with mock.patch.object(compiler.subprocess, "run", side_effect=missing), redirect_stderr(err):
            ok = compiler.compile_test("/tmp", "a.c", "build/a", QnxConfig(), native=True)
        self.assertFalse(ok)
        text = err.getvalue()
        self.assertIn("qcc", text)
        self.assertIn("qnxsdp-env.sh", text)
        self.assertIn("--docker", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
