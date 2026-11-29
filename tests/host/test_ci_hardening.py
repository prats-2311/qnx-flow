"""Brief 09 follow-ups (brief 10, 2026-11-30).

Found in the brief 09 review:
  1. qnx-kvm.yml runs `docker build -t qnx-dev qnx/`. qnx/ holds the SDP (3.5 GB), the licence folder
     (~800 MB) and the software center (~200 MB), all sent as build context although the Dockerfile
     copies nothing: the SDP and licence are mounted at run time (src/compiler.py, src/image.py).
  2. `${{ inputs.sdp_tag }}` is expanded straight into a shell script. GitHub's hardening guide says
     to pass expressions through `env:` and use the shell variable instead.
  3. The v2_mem_8pct cache explanation reads as fact; it is our interpretation of two runs.
  4. Whoever builds the GHCR package must create each archive from inside its folder, or the
     workflow's `tar -xzf ... -C qnx/sdp800` unpacks to qnx/sdp800/qnx/sdp800/...

Contract:
  qnx/.dockerignore is tracked and excludes sdp800, dot-qnx and qnxsoftwarecenter (a leading `*`
    with only `!Dockerfile` re-included is fine). The Dockerfile has no COPY or ADD, so this is safe.
  qnx-kvm.yml: no `${{ ... }}` expression appears inside any `run:` script; inputs.sdp_tag reaches
    the shell only through an `env:` mapping, and the script rejects a tag outside [A-Za-z0-9._-].
  qnx-kvm.yml's header comment shows how to build both archives:
    `tar -czf sdp800.tar.gz -C qnx/sdp800 .` and `tar -czf dot-qnx.tar.gz -C qnx/dot-qnx .`
  README, JUDGE and DEVPOST: every line naming v2_mem_8pct and caches says "likely" and never
    "caches make" (stated as fact).
"""
import fnmatch
import os
import re
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
KVM = os.path.join(ROOT, ".github", "workflows", "qnx-kvm.yml")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def ignored(patterns, name):
    out = False
    for p in patterns:
        neg = p.startswith("!")
        pat = p[1:] if neg else p
        pat = pat.strip("/")
        if pat in ("*", "**") or fnmatch.fnmatch(name, pat):
            out = not neg
    return out


def run_scripts(text):
    """Every `run:` script in the workflow (inline or block), as one string each."""
    lines, out = text.splitlines(), []
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)(?:- )?run:\s*(.*)$", line)
        if not m:
            continue
        rest = m.group(2).strip()
        if rest and rest[0] not in "|>":
            out.append(rest)
            continue
        indent, body = len(m.group(1)), []
        for l in lines[i + 1:]:
            if l.strip() and len(l) - len(l.lstrip()) <= indent:
                break
            body.append(l)
        out.append("\n".join(body))
    return out


class DockerignoreTests(unittest.TestCase):
    def test_build_context_excludes_sdp_and_licence(self):
        rel = "qnx/.dockerignore"
        self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), "missing qnx/.dockerignore")
        tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=ROOT,
                                 capture_output=True).returncode == 0
        self.assertTrue(tracked, "qnx/.dockerignore must be committed")
        pats = [l.strip() for l in read(rel).splitlines() if l.strip() and not l.lstrip().startswith("#")]
        for name in ("sdp800", "dot-qnx", "qnxsoftwarecenter"):
            self.assertTrue(ignored(pats, name), f"{name} is still sent as build context")
        self.assertFalse(ignored(pats, "Dockerfile"))

    def test_dockerfile_copies_nothing(self):
        self.assertNotRegex(read("qnx/Dockerfile"), r"(?im)^\s*(COPY|ADD)\b")


class KvmWorkflowHardeningTests(unittest.TestCase):
    def setUp(self):
        self.text = read(".github/workflows/qnx-kvm.yml")

    def test_reader_finds_the_scripts(self):
        scripts = run_scripts(self.text)
        self.assertGreaterEqual(len(scripts), 3)
        self.assertTrue(any("oras pull" in s for s in scripts))

    def test_no_expressions_inside_run_scripts(self):
        for s in run_scripts(self.text):
            self.assertNotIn("${{", s, s[:200])

    def test_tag_passes_through_env_and_is_validated(self):
        self.assertRegex(self.text, r"(?m)^\s+[A-Z_]+:\s*\$\{\{\s*inputs\.sdp_tag\s*\}\}\s*$")
        pull = [s for s in run_scripts(self.text) if "oras pull" in s][0]
        self.assertIn("A-Za-z0-9._-", pull)
        self.assertRegex(pull, r"exit 1")

    def test_header_shows_how_to_build_archives(self):
        header = "\n".join(l for l in self.text.splitlines() if l.startswith("#"))
        self.assertIn("tar -czf sdp800.tar.gz -C qnx/sdp800 .", header)
        self.assertIn("tar -czf dot-qnx.tar.gz -C qnx/dot-qnx .", header)


class CacheWordingTests(unittest.TestCase):
    def test_cache_explanation_is_hedged(self):
        found = 0
        for doc in ("README.md", "JUDGE.md", "DEVPOST.md"):
            for line in read(doc).splitlines():
                low = line.lower()
                if "v2_mem_8pct" in low and "cache" in low:
                    found += 1
                    self.assertIn("likely", low, f"{doc}: {line[:120]}")
                    self.assertNotIn("caches make", low, f"{doc}: {line[:120]}")
        self.assertGreaterEqual(found, 3, "the explanation should stay in all three docs")


if __name__ == "__main__":
    unittest.main()
