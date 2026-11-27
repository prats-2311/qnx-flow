"""Live checks for brief 03. Skipped unless QNX_FLOW_LIVE=1; the KVM test also needs /dev/kvm.

  QNX_FLOW_LIVE=1 python3 -m unittest tests.host.test_live_v2 -v

1. MCP qnx_ab_compare over real stdio returns the same verdict JSON as `ab --json`.
2. The steer-by-wire demo: steer_ctl_same PAR, steer_refactor_semaphore REGRESSION, exit 1.
3. KVM (Linux host with /dev/kvm only): the live smoke still gives PAR / REGRESSION, and the
   saved .env.json says accel "kvm".
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIVE = os.environ.get("QNX_FLOW_LIVE") == "1"
QNX_FLOW = os.path.join(ROOT, "qnx-flow")


def ab(*args):
    tmp = tempfile.mkdtemp()
    jp = os.path.join(tmp, "ab.json")
    proc = subprocess.run([sys.executable, QNX_FLOW, "ab", *args, "--json", jp],
                          cwd=ROOT, capture_output=True, text=True, timeout=900)
    data = json.load(open(jp)) if os.path.exists(jp) else None
    return proc, data, tmp


@unittest.skipUnless(LIVE, "set QNX_FLOW_LIVE=1 to boot QNX")
class LiveMcpTests(unittest.TestCase):
    def test_ab_compare_over_stdio(self):
        reqs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "qnx_ab_compare", "arguments": {"suite": "tests/live_ab_smoke.c"}}},
        ]
        proc = subprocess.run([sys.executable, QNX_FLOW, "mcp"], cwd=ROOT, text=True, capture_output=True,
                              input="".join(json.dumps(r) + "\n" for r in reqs), timeout=900)
        lines = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
        call = next(l for l in lines if l.get("id") == 2)
        payload = json.loads(call["result"]["content"][0]["text"])
        self.assertEqual(payload["verdicts"]["ctl_same"]["verdict"], "PAR")
        self.assertEqual(payload["verdicts"]["reg_double"]["verdict"], "REGRESSION")
        self.assertEqual(payload["agent_failures"], [])


@unittest.skipUnless(LIVE, "set QNX_FLOW_LIVE=1 to boot QNX")
class LiveDemoTests(unittest.TestCase):
    def test_steer_by_wire_refactor_caught(self):
        proc, data, _ = ab("--suite", "examples/steer_by_wire_ab.c")
        self.assertIsNotNone(data, proc.stdout + proc.stderr)
        self.assertEqual(data["agent_failures"], [])
        self.assertEqual(data["verdicts"]["steer_ctl_same"]["verdict"], "PAR")
        self.assertEqual(data["verdicts"]["steer_refactor_semaphore"]["verdict"], "REGRESSION")
        self.assertEqual(proc.returncode, 1)


@unittest.skipUnless(LIVE and os.path.exists("/dev/kvm"), "needs QNX_FLOW_LIVE=1 and /dev/kvm")
class LiveKvmTests(unittest.TestCase):
    def test_smoke_under_kvm(self):
        tmp = tempfile.mkdtemp()
        log = os.path.join(tmp, "kvm.log")
        proc, data, _ = ab("--suite", "tests/live_ab_smoke.c", "--accel", "kvm", "--save-log", log)
        self.assertIsNotNone(data, proc.stdout + proc.stderr)
        self.assertEqual(data["verdicts"]["ctl_same"]["verdict"], "PAR")
        self.assertEqual(data["verdicts"]["reg_double"]["verdict"], "REGRESSION")
        self.assertEqual(json.load(open(log + ".env.json"))["accel"], "kvm")


if __name__ == "__main__":
    unittest.main()
