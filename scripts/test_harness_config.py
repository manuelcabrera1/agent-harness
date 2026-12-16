import json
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

    def test_a_file_outside_the_project_config_is_never_read(self):
        self.with_origin("git@github.com:owner/repo.git")
        self.write_global("workflow.md")

        result = self.resolve("workflow.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("workflow.md", result.stderr)
        self.assertIn("owner/repo", result.stderr)
        self.assertIn(str(self.home / ".claude/harness/projects/owner/repo"), result.stderr)

    def test_a_file_missing_from_the_project_config_is_reported_with_the_project_key(self):
        self.with_origin("git@github.com:owner/repo.git")

        result = self.resolve("workflow.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("workflow.md", result.stderr)
        self.assertIn("owner/repo", result.stderr)
        self.assertIn(str(self.home / ".claude/harness/projects/owner/repo"), result.stderr)

    def test_a_missing_file_offers_harness_setup(self):
        self.with_origin("git@github.com:acme/shop.git")

        result = self.resolve("tracker.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tracker.md", result.stderr)
        self.assertIn("acme/shop", result.stderr)
        self.assertTrue(result.stderr.strip().endswith("run /harness-setup to create it"), result.stderr)

    def test_a_file_in_a_folder_of_the_project_config_resolves(self):
        self.with_origin("git@github.com:owner/repo.git")
        project_file = self.write_project("owner/repo", "create-pr/preferences.md")

        self.assertResolvesTo(self.resolve("create-pr/preferences.md"), project_file)

    def test_project_key_comes_lowercased_from_an_ssh_origin(self):
        self.with_origin("git@github.com:Owner/Repo.git")
        project_file = self.write_project("owner/repo", "tracker.md")

        self.assertResolvesTo(self.resolve("tracker.md"), project_file)

    def test_project_key_comes_from_an_https_origin(self):
        project_file = self.write_project("owner/repo", "tracker.md")
        for url in ("https://github.com/owner/repo", "https://github.com/owner/repo.git",
                    "https://github.com/owner/repo/"):
            with self.subTest(url=url):
                self.with_origin(url)

                self.assertResolvesTo(self.resolve("tracker.md"), project_file)

    def test_an_origin_with_empty_dot_or_dot_dot_segments_names_no_project(self):
        escaped = self.home / ".claude/harness/projects/../../../tmp/x/workflow.md"
        escaped.parent.mkdir(parents=True, exist_ok=True)
        escaped.write_text("workflow.md")
        for url in ("ssh://host/../../../tmp/x", "git@host:owner/../../x", "git@host:owner//repo",
                    "git@host:./repo", "https://host/owner/./repo", "ssh://host"):
            with self.subTest(url=url):
                self.with_origin(url)

                result = self.resolve("workflow.md")

                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn(url, result.stderr)
                self.assertIn("names no project", result.stderr)
                self.assertNotIn("Traceback", result.stderr)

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

    def test_target_names_where_a_project_file_is_written(self):
        self.with_origin("git@github.com:acme/shop.git")

        result = self.resolve("--target", "workflow.md")

        self.assertResolvesTo(result, self.home / ".claude/harness/projects/acme/shop/workflow.md")

    def test_target_never_points_outside_the_harness_config(self):
        self.with_origin("git@github.com:acme/shop.git")
        escape = os.path.relpath(self.checkout / "workflow.md", self.home / ".claude/harness/projects/acme/shop")
        for name in (escape, str(self.checkout / "workflow.md"), ".."):
            with self.subTest(name=name):
                result = self.resolve("--target", name)

                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)

    def test_a_checkout_without_origin_does_not_offer_harness_setup(self):
        result = self.resolve("workflow.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("harness-setup", result.stderr)


class RepoConventionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        git("init", "-q", cwd=self.checkout)
        git("config", "remote.origin.url", "git@github.com:owner/repo.git", cwd=self.checkout)

    def add(self, relative, content="rules", tracked=True):
        path = self.checkout / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        if tracked:
            git("add", relative, cwd=self.checkout)

    def run_resolver(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(RESOLVER), *args],
            cwd=cwd or self.checkout,
            env={**os.environ, "HOME": str(self.home)},
            capture_output=True,
            text=True,
        )

    def record_stale_pointer(self, kind, relative):
        self.add(relative, tracked=False)
        self.record("--record-pointer", kind, relative)
        (self.checkout / relative).unlink()

    def record(self, *args):
        result = self.run_resolver(*args)
        self.assertEqual(result.returncode, 0, result.stderr)

    def conventions(self, cwd=None):
        result = self.run_resolver("--conventions", cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["conventions"]

    def test_reports_each_tracked_convention_relative_to_the_repo_root(self):
        self.add(".github/pull_request_template.md")
        self.add(".github/ISSUE_TEMPLATE/bug.md")
        self.add("commitlint.config.js")
        self.add("CONTRIBUTING.md")
        subdir = self.checkout / "src" / "deep"
        subdir.mkdir(parents=True)

        found = self.conventions(cwd=subdir)

        self.assertEqual(
            {kind: (entry["path"], entry["tracked"]) for kind, entry in found.items()},
            {
                "pr-template": (".github/pull_request_template.md", True),
                "issue-templates": (".github/ISSUE_TEMPLATE", True),
                "commitlint": ("commitlint.config.js", True),
                "contributing": ("CONTRIBUTING.md", True),
            },
        )

    def test_reports_commitlint_config_kept_in_package_json(self):
        self.add("package.json", json.dumps({"name": "app", "commitlint": {"extends": ["@commitlint/config-conventional"]}}))

        found = self.conventions()

        self.assertEqual(found["commitlint"]["path"], "package.json")

    def test_a_package_json_without_commitlint_is_no_convention(self):
        self.add("package.json", json.dumps({"name": "app"}))

        self.assertNotIn("commitlint", self.conventions())

    def test_a_repo_without_conventions_reports_none(self):
        self.add("README.md")

        self.assertEqual(self.conventions(), {})

    def test_a_tracked_convention_ranks_above_an_untracked_one(self):
        self.add(".github/CONTRIBUTING.md")
        self.add("CONTRIBUTING.md", tracked=False)

        contributing = self.conventions()["contributing"]

        self.assertEqual((contributing["path"], contributing["tracked"]), (".github/CONTRIBUTING.md", True))
        self.assertNotIn("doubt", contributing)

    def test_an_untracked_convention_is_used_with_a_warning_that_other_checkouts_lack_it(self):
        self.add(".github/pull_request_template.md", tracked=False)

        template = self.conventions()["pr-template"]

        self.assertEqual((template["path"], template["tracked"]), (".github/pull_request_template.md", False))
        self.assertIn("linked worktrees", template["warning"])
        self.assertIn("fresh clones", template["warning"])

    def test_a_pointer_that_disagrees_with_the_files_on_disk_is_a_doubt(self):
        self.record_stale_pointer("contributing", "CONTRIBUTING.md")
        self.add("docs/CONTRIBUTING.md")

        contributing = self.conventions()["contributing"]

        self.assertEqual(contributing["doubt"], "pointer")
        self.assertIsNone(contributing["path"])
        self.assertEqual(contributing["pointer"], "CONTRIBUTING.md")
        self.assertEqual([c["path"] for c in contributing["candidates"]], ["docs/CONTRIBUTING.md"])

    def test_several_candidates_of_the_same_rank_are_a_doubt(self):
        self.add(".github/pull_request_template.md")
        self.add("docs/pull_request_template.md")

        template = self.conventions()["pr-template"]

        self.assertEqual(template["doubt"], "candidates")
        self.assertIsNone(template["path"])
        self.assertEqual(
            [c["path"] for c in template["candidates"]],
            [".github/pull_request_template.md", "docs/pull_request_template.md"],
        )

    def test_a_recorded_pointer_settles_which_candidate_applies(self):
        self.add(".github/pull_request_template.md")
        self.add("docs/pull_request_template.md")

        self.record("--record-pointer", "pr-template", "docs/pull_request_template.md")
        template = self.conventions()["pr-template"]

        self.assertEqual(template["path"], "docs/pull_request_template.md")
        self.assertNotIn("doubt", template)
        recorded = self.home / ".claude/harness/projects/owner/repo/conventions.json"
        self.assertEqual(json.loads(recorded.read_text())["pointers"], {"pr-template": "docs/pull_request_template.md"})

    def test_recording_none_drops_a_pointer_to_a_missing_file(self):
        self.record_stale_pointer("contributing", "CONTRIBUTING.md")

        self.record("--record-pointer", "contributing", "none")

        self.assertNotIn("contributing", self.conventions())

    def test_a_pointer_to_a_file_that_is_no_candidate_is_refused(self):
        self.add("CONTRIBUTING.md")

        result = self.run_resolver("--record-pointer", "contributing", "contributing.md")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CONTRIBUTING.md", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_a_malformed_conventions_json_fails_naming_the_file(self):
        recorded = self.home / ".claude/harness/projects/owner/repo/conventions.json"
        recorded.parent.mkdir(parents=True)
        for content in ("x", "[]", '{"pointers": []}', '{"answers": "x"}'):
            with self.subTest(content=content):
                recorded.write_text(content)

                result = self.run_resolver("--conventions")

                self.assertEqual(result.returncode, 1)
                self.assertIn(str(recorded), result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_an_origin_with_dot_dot_segments_records_nothing(self):
        git("config", "remote.origin.url", "ssh://host/../../../tmp/x", cwd=self.checkout)

        result = self.run_resolver("--record-answer", "q", "a")

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("names no project", result.stderr)
        self.assertEqual(list(self.root.rglob("conventions.json")), [])

    def test_a_recorded_answer_comes_back_with_the_conventions(self):
        question = "CONTRIBUTING.md asks for squash merges; workflow.md merges with a merge commit. Which wins?"

        self.record("--record-answer", question, "CONTRIBUTING.md: squash")
        result = self.run_resolver("--conventions")

        self.assertEqual(json.loads(result.stdout)["answers"], {question: "CONTRIBUTING.md: squash"})

    def recorded(self):
        return json.loads((self.home / ".claude/harness/projects/owner/repo/conventions.json").read_text())

    def test_record_detected_points_at_each_convention_relative_to_the_repo_root(self):
        self.add(".github/pull_request_template.md")
        self.add("CONTRIBUTING.md")

        self.record("--record-detected")

        self.assertEqual(
            self.recorded()["pointers"],
            {"pr-template": ".github/pull_request_template.md", "contributing": "CONTRIBUTING.md"},
        )

    def test_record_detected_keeps_the_answers_to_past_doubts(self):
        self.add("CONTRIBUTING.md")
        self.record("--record-answer", "Which wins?", "CONTRIBUTING.md")

        self.record("--record-detected")

        self.assertEqual(self.recorded()["answers"], {"Which wins?": "CONTRIBUTING.md"})

    def test_record_detected_rebuilds_a_broken_conventions_json_from_detection(self):
        self.add(".github/pull_request_template.md")
        broken = self.home / ".claude/harness/projects/owner/repo/conventions.json"
        broken.parent.mkdir(parents=True)
        for content in ("x", "[]", '{"pointers": []}'):
            with self.subTest(content=content):
                broken.write_text(content)

                self.record("--record-detected")

                self.assertEqual(self.recorded(), {"pointers": {"pr-template": ".github/pull_request_template.md"},
                                                   "answers": {}})

    def test_record_detected_leaves_several_candidates_as_a_doubt(self):
        self.add("CONTRIBUTING.md")
        self.add(".github/CONTRIBUTING.md")

        result = self.run_resolver("--record-detected")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["conventions"]["contributing"]["doubt"], "candidates")
        self.assertNotIn("contributing", self.recorded()["pointers"])

    def test_record_detected_leaves_an_untracked_convention_unrecorded(self):
        self.add("CONTRIBUTING.md", tracked=False)

        self.record("--record-detected")

        self.assertEqual(self.recorded()["pointers"], {})


if __name__ == "__main__":
    unittest.main()
