"""README feature reference covers every CLI command and flag (2026-12-15).

Why: the demo video ends on an "Also in qnx-flow" card that says "All in the repo README". Several flags
(--native, --docker, --arch, --timeout, build) were only discoverable through --help.

Contract:
  README.md has a "## Feature reference" section. Every subcommand listed by `./qnx-flow --help` and every
  long option printed by `./qnx-flow <cmd> --help` (except --help) appears in that section in backticks.
  The section names all five MCP tools.
"""
import os
import re
import subprocess
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MCP_TOOLS = ("qnx_build", "qnx_run_tests", "qnx_benchmark_latency", "qnx_ab_compare", "qnx_system_info")


def cli_help(*args):
    return subprocess.run([sys.executable, os.path.join(ROOT, "qnx-flow"), *args, "--help"], cwd=ROOT,
                          capture_output=True, text=True, check=True).stdout


def section():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    start = text.index("## Feature reference")
    end = text.find("\n## ", start + 5)
    return text[start:end if end != -1 else None]


class FeatureReferenceTests(unittest.TestCase):
    def test_every_command_and_flag_listed(self):
        ref = section()
        commands = re.search(r"\{([a-z,]+)\}", cli_help()).group(1).split(",")
        self.assertGreaterEqual(len(commands), 7)
        flags = set(re.findall(r"(--[a-z][a-z-]+)", cli_help())) - {"--help"}
        for cmd in commands:
            self.assertIn(f"`{cmd}`", ref, cmd)
            for flag in set(re.findall(r"(--[a-z][a-z-]+)", cli_help(cmd))) - {"--help"}:
                flags.add(flag)
        for flag in sorted(flags):
            self.assertIn(flag, ref, flag)

    def test_mcp_tools_listed(self):
        ref = section()
        for tool in MCP_TOOLS:
            self.assertIn(f"`{tool}`", ref, tool)


if __name__ == "__main__":
    unittest.main()
