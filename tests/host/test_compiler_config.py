"""Host-side tests for compile command construction and config validation.

Contract:
  src/compiler.py exposes build_compile_argv(config, source, output, native) -> list[str]
    native=True : runs qcc directly (host has SDP sourced; qcc on PATH)
    native=False: runs qcc inside Docker; file names are passed as separate argv
                  elements, never interpolated into a shell string.
  src/config.py load_config raises ValueError for an unknown target_arch.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.config import QnxConfig, load_config  # noqa: E402
from src.compiler import build_compile_argv  # noqa: E402


class BuildCompileArgvTests(unittest.TestCase):
    def test_native_c_x86(self):
        cfg = QnxConfig(target_arch="x86_64", cflags=["-O2", "-Iinclude"])
        argv = build_compile_argv(cfg, "tests/a.c", "build/a", native=True)
        self.assertEqual(argv[0], "qcc")
        self.assertIn("-V12.2.0,gcc_ntox86_64", argv)
        self.assertEqual(argv[-3:], ["tests/a.c", "-o", "build/a"])
        self.assertNotIn("docker", argv)

    def test_native_cpp_aarch64_uses_cxx_variant(self):
        cfg = QnxConfig(target_arch="aarch64le")
        argv = build_compile_argv(cfg, "tests/b.cpp", "build/b", native=True)
        self.assertIn("-V12.2.0,gcc_ntoaarch64le_cxx", argv)

    def test_docker_mode_wraps_in_docker(self):
        cfg = QnxConfig()
        argv = build_compile_argv(cfg, "tests/a.c", "build/a", native=False)
        self.assertEqual(argv[0], "docker")
        self.assertIn("--platform", argv)

    def test_hostile_filename_is_one_argv_element(self):
        cfg = QnxConfig()
        evil = "tests/x; rm -rf ~.c"
        argv = build_compile_argv(cfg, evil, "build/x", native=False)
        self.assertIn(evil, argv)
        for element in argv:
            if element != evil:
                self.assertNotIn("rm -rf", element)

    def test_unknown_arch_raises(self):
        cfg = QnxConfig(target_arch="armv7le")
        with self.assertRaises(ValueError):
            build_compile_argv(cfg, "tests/a.c", "build/a", native=True)


class LoadConfigTests(unittest.TestCase):
    def test_rejects_unknown_target_arch(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "qnx-flow.json"), "w") as f:
                json.dump({"target_arch": "riscv"}, f)
            with self.assertRaises(ValueError):
                load_config(d)

    def test_defaults_when_file_missing(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = load_config(d)
            self.assertEqual(cfg.target_arch, "x86_64")


if __name__ == "__main__":
    unittest.main()
