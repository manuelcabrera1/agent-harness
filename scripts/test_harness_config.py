import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RESOLVER = Path(__file__).resolve().parent / "harness_config.py"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class HarnessConfigTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        git("init", "-q", cwd=self.checkout)

    def with_origin(self, url):
        git("config", "remote.origin.url", url, cwd=self.checkout)

    def write(self, layer, name):
        path = self.home / ".claude" / "harness" / layer / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
        return path

    def write_global(self, name):
        return self.write("", name)

    def write_project(self, key, name):
        return self.write(f"projects/{key}", name)

    def resolve(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(RESOLVER), *args],
            cwd=cwd or self.checkout,
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def assertResolvesTo(self, result, path):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(path))

    def test_project_file_replaces_the_global_one(self):
        self.with_origin("git@github.com:owner/repo.git")
        self.write_global("tracker.md")
        project_file = self.write_project("owner/repo", "tracker.md")

        self.assertResolvesTo(self.resolve("tracker.md"), project_file)

    def test_global_file_applies_when_the_project_has_none(self):
        self.with_origin("git@github.com:owner/repo.git")
        global_file = self.write_global("workflow.md")

        self.assertResolvesTo(self.resolve("workflow.md"), global_file)

    def test_a_file_in_neither_layer_is_reported_missing(self):
        self.with_origin("git@github.com:owner/repo.git")

        result = self.resolve("workflow.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("workflow.md", result.stderr)
        self.assertIn("owner/repo", result.stderr)
        self.assertIn(str(self.home / ".claude/harness/projects/owner/repo"), result.stderr)
        self.assertIn(str(self.home / ".claude/harness"), result.stderr)

    def test_tracker_is_never_read_from_the_global_layer(self):
        self.with_origin("git@github.com:owner/repo.git")
        self.write_global("tracker.md")

        result = self.resolve("tracker.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tracker.md", result.stderr)
        self.assertIn("owner/repo", result.stderr)

    def test_project_key_comes_lowercased_from_an_ssh_origin(self):
        self.with_origin("git@github.com:Owner/Repo.git")
        project_file = self.write_project("owner/repo", "tracker.md")

        self.assertResolvesTo(self.resolve("tracker.md"), project_file)

    def test_project_key_comes_from_an_https_origin(self):
        project_file = self.write_project("owner/repo", "tracker.md")
        for url in ("https://github.com/owner/repo", "https://github.com/owner/repo.git"):
            with self.subTest(url=url):
                self.with_origin(url)

                self.assertResolvesTo(self.resolve("tracker.md"), project_file)

    def test_a_linked_worktree_resolves_the_project_of_its_main_checkout(self):
        self.with_origin("git@github.com:owner/repo.git")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init",
            cwd=self.checkout)
        worktree = self.root / "worktree"
        git("worktree", "add", "-q", str(worktree), cwd=self.checkout)
        project_file = self.write_project("owner/repo", "tracker.md")

        self.assertResolvesTo(self.resolve("tracker.md", cwd=worktree), project_file)

    def test_a_checkout_without_origin_fails_naming_the_missing_remote(self):
        result = self.resolve("workflow.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("no origin remote", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
