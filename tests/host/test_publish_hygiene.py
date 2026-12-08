"""Publish hygiene before the repo goes public (hack-submit publish scan, 2026-12-08).

Found by the publish scan (no secrets, history clean), but a judge opening the repo would see:
  * no link to JUDGE.md anywhere near the top of the README;
  * "your-username" placeholders in DEVPOST.md's codelab and clone URLs;
  * one eval sidecar still holding the absolute home path (every other sidecar uses "<workspace>");
  * a "CI/CD: GitHub Actions" badge, although the QNX workflow has never run;
  * an untracked agent folder (skills/) and no ignore rule for .env files.

Contract:
  .gitignore ignores skills/ and .env / .env.* files.
  No tracked file contains the username placeholder; DEVPOST.md uses https://github.com/prats-2311/qnx-flow.
  No tracked file contains a home path (/Users/<name> or /home/<name>).
  eval/v2/logs/2026-11-27-tcg.log.env.json keeps accel "tcg" and mounts "<workspace>:/workspace".
  README.md links JUDGE.md within its first 15 lines and shows no GitHub Actions / CI badge;
    the Pathfinder citation stays.
"""
import json
import os
import re
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PLACEHOLDER = "<your-" + "username>"  # split so this file never matches itself
SIDECAR = "eval/v2/logs/2026-11-27-tcg.log.env.json"


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def tracked_files():
    proc = git("ls-files", "-z")
    if proc.returncode != 0:
        raise unittest.SkipTest("not a git checkout")
    return [p for p in proc.stdout.split("\0") if p]


def tracked_text():
    for rel in tracked_files():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        if b"\0" in data:
            continue
        yield rel, data.decode("utf-8", errors="replace")


class IgnoreRuleTests(unittest.TestCase):
    def test_agent_folder_and_env_files_ignored(self):
        if git("rev-parse", "--git-dir").returncode != 0:
            self.skipTest("not a git checkout")
        for path in ("skills/system/run-workflow/SKILL.md", ".env", ".env.local"):
            self.assertEqual(git("check-ignore", "-q", "--no-index", path).returncode, 0,
                             f"{path} is not ignored")


class PlaceholderAndPathTests(unittest.TestCase):
    def test_no_username_placeholder(self):
        for rel, text in tracked_text():
            self.assertNotIn(PLACEHOLDER, text, rel)
        self.assertIn("https://github.com/prats-2311/qnx-flow", read("DEVPOST.md"))

    def test_no_home_path_in_tracked_files(self):
        home = re.compile(r"/Users/[A-Za-z]|/home/[a-z]")
        for rel, text in tracked_text():
            self.assertNotRegex(text, home, rel)

    def test_sidecar_keeps_its_data(self):
        env = json.loads(read(SIDECAR))
        self.assertEqual(env["accel"], "tcg")
        self.assertIn("<workspace>:/workspace", env["qemu_argv"])


class ReadmeTopTests(unittest.TestCase):
    def test_judge_guide_linked_at_top(self):
        top = "\n".join(read("README.md").splitlines()[:15])
        self.assertRegex(top, r"\]\(JUDGE\.md\)")

    def test_no_ci_badge(self):
        for line in read("README.md").splitlines():
            if "img.shields.io" in line:
                self.assertNotRegex(line, r"(?i)actions|ci%2fcd", line)
        self.assertIn("Pathfinder", read("README.md"))


if __name__ == "__main__":
    unittest.main()
