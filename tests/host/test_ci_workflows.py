"""GitHub Actions workflows that can actually run (brief 09, 2026-11-28).

Found 2026-11-28: .github/workflows/qnx-ci.yml runs `uses: ./` (action.yml) on every push and pull
request. On a GitHub-hosted runner there is no SDP, no licence and no qnx-dev image, so the first push
would show a red check. QNX's devblog "Setting up QNX build pipelines in open-source repositories"
(2026-11-23) describes the supported way: the SDP and ~/.qnx archived as a private GHCR package,
pulled with oras using a read:packages token, and QEMU run with KVM.

Contract (static checks only; the first live runs happen after the repo is on GitHub):
  host-tests.yml: runs on push and pull_request, on ubuntu, and runs
    `python3 -m unittest discover -s tests/host`. It needs no SDP: no secrets, no oras, no `uses: ./`.
  No workflow triggered by push or pull_request uses `uses: ./` (the SDP-dependent composite action).
  qnx-kvm.yml: manual only (workflow_dispatch; no push or pull_request until a live run has passed).
    permissions contents: read and packages: read; timeout-minutes; fails if /dev/kvm is missing;
    oras login with --password-stdin and the single secret QNX_PACKAGE_TOKEN (never echoed);
    oras pull from ghcr.io; unpacks into qnx/sdp800 and qnx/dot-qnx; builds `-t qnx-dev qnx/`;
    runs ./qnx-flow ab with --accel kvm and --save-log on examples/steer_by_wire_fixed_ab.c (must
    pass) and examples/steer_by_wire_ab.c (must exit 1: the gate fires); writes the rendered report
    (examples/render_log.py) to $GITHUB_STEP_SUMMARY; uploads logs, never the SDP or licence.
"""
import glob
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
WF = os.path.join(ROOT, ".github", "workflows")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def on_block(text):
    m = re.search(r"^on:\s*\n((?:[ \t]+.*\n|\s*\n)*)", text, re.M)
    if m:
        return m.group(1)
    m = re.search(r"^on:\s*(.+)$", text, re.M)
    return m.group(1) if m else ""


def triggers(text):
    return set(re.findall(r"\b(push|pull_request|workflow_dispatch|schedule|pull_request_target)\b", on_block(text)))


class HostTestsWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(WF, "host-tests.yml")
        self.assertTrue(os.path.exists(self.path), "missing .github/workflows/host-tests.yml")
        self.text = read(self.path)

    def test_runs_host_suite_on_push_and_pr(self):
        self.assertTrue({"push", "pull_request"} <= triggers(self.text), triggers(self.text))
        self.assertRegex(self.text, r"runs-on:\s*ubuntu-")
        self.assertIn("python3 -m unittest discover -s tests/host", self.text)

    def test_needs_no_sdp(self):
        for bad in ("secrets.", "oras", "uses: ./", "sdp800", "dot-qnx"):
            self.assertNotIn(bad, self.text)


class NoBrokenPushWorkflowTests(unittest.TestCase):
    def test_push_workflows_do_not_need_the_sdp(self):
        for path in glob.glob(os.path.join(WF, "*.y*ml")):
            text = read(path)
            if triggers(text) & {"push", "pull_request", "pull_request_target"}:
                self.assertNotRegex(text, r"uses:\s*\./?\s*$", os.path.basename(path))
                self.assertNotIn("uses: ./\n", text, os.path.basename(path))


class KvmWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(WF, "qnx-kvm.yml")
        self.assertTrue(os.path.exists(self.path), "missing .github/workflows/qnx-kvm.yml")
        self.text = read(self.path)

    def test_manual_only(self):
        self.assertEqual(triggers(self.text), {"workflow_dispatch"})

    def test_permissions_and_timeout(self):
        self.assertRegex(self.text, r"permissions:\s*\n(?:\s+.*\n)*?\s+contents:\s*read")
        self.assertRegex(self.text, r"permissions:\s*\n(?:\s+.*\n)*?\s+packages:\s*read")
        self.assertRegex(self.text, r"timeout-minutes:\s*\d+")

    def test_kvm_required(self):
        self.assertIn("/dev/kvm", self.text)
        self.assertRegex(self.text, r"exit 1")

    def test_sdp_from_private_package(self):
        self.assertRegex(self.text, r"oras login ghcr\.io[^\n]*--password-stdin")
        self.assertRegex(self.text, r"oras pull ghcr\.io/")
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", self.text)), {"QNX_PACKAGE_TOKEN"})
        self.assertNotRegex(self.text, r"echo[^\n|]*secrets\.")
        for path in ("qnx/sdp800", "qnx/dot-qnx"):
            self.assertIn(path, self.text)
        self.assertRegex(self.text, r"docker build[^\n]*-t qnx-dev[^\n]*qnx/")

    def test_gate_both_ways(self):
        for suite in ("examples/steer_by_wire_fixed_ab.c", "examples/steer_by_wire_ab.c"):
            cmd = [l for l in self.text.splitlines() if "./qnx-flow ab" in l and suite in l]
            self.assertEqual(len(cmd), 1, f"{suite}: {cmd}")
            self.assertIn("--accel kvm", cmd[0])
            self.assertIn("--save-log", cmd[0])
        self.assertRegex(self.text, r"(-eq|-ne|==|!=)\s*1\b")

    def test_summary_and_artifacts(self):
        self.assertIn("render_log.py", self.text)
        self.assertIn("GITHUB_STEP_SUMMARY", self.text)
        self.assertIn("actions/upload-artifact", self.text)
        lines = self.text.splitlines()
        starts = [i for i, l in enumerate(lines) if "actions/upload-artifact" in l]
        for i in starts:
            step = []
            for l in lines[i + 1:]:
                if l.strip().startswith("- "):
                    break
                step.append(l)
            upload = "\n".join(step)
            for bad in ("sdp800", "dot-qnx", ".qnx", "qnx/"):
                self.assertNotIn(bad, upload, f"artifact upload includes {bad}")


if __name__ == "__main__":
    unittest.main()
