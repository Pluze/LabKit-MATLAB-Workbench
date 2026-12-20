#!/usr/bin/env python3
"""Regression tests for the LabKit PR boundary inventory."""

import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = pathlib.Path(__file__).with_name("audit_pr.py")


class AuditPrTest(unittest.TestCase):
    def test_replay_reports_unchanged_task_patch(self):
        result = self.run_replay()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Task patch: unchanged", result.stdout)
        self.assertIn("Shared changed paths: none", result.stdout)
        self.assertIn("Prior paths absent from task delta: none", result.stdout)

    def test_replay_reports_reconstructed_shared_file(self):
        result = self.run_replay(overlap=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Task patch: changed (review required)", result.stdout)
        self.assertIn("Shared changed paths: `README.md`", result.stdout)

    def test_replay_exposes_a_dropped_task_file(self):
        result = self.run_replay(drop_file=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Prior paths absent from task delta: `guide.md`", result.stdout)
        self.assertIn("Task patch: changed (review required)", result.stdout)

    def test_replay_reports_new_scope_overlapping_accepted_work(self):
        result = self.run_replay(expand=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Shared changed paths: `accepted.md`", result.stdout)
        self.assertIn("New task paths: `accepted.md`", result.stdout)

    def test_replay_distinguishes_task_delta_from_files_retained_in_main(self):
        result = self.run_replay(absorbed=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Prior paths absent from task delta: `guide.md`", result.stdout)
        self.assertIn("Shared changed paths: `guide.md`", result.stdout)

    def test_replay_rejects_a_candidate_still_behind_main(self):
        result = self.run_replay(stale=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--head must descend from --base", result.stderr)

    def test_unversioned_tool_appears_even_when_policy_passes(self):
        result = self.run_replay(tool=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("# Change coverage outside version checks", result.stdout)
        self.assertIn("`tools/compiler`", result.stdout)
        self.assertIn("# Changed Change records\n- None", result.stdout)

    def test_body_check_uses_the_proposed_text(self):
        self.assertNotEqual(self.run_replay(tool=True, body="## Why").returncode, 0)
        valid = self.run_replay(tool=True, body=(
            "## Change coverage\n- tools: no-chg - Only corrected spelling in the usage example."))
        self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)

    def run_replay(self, overlap=False, drop_file=False, stale=False, tool=False, body=None,
                   expand=False, absorbed=False):
        # Independent branches define the intended changes. A replay that
        # loses a task file or ignores an accepted overlapping edit must be
        # visible in the review report, even when Git can form a commit.
        with tempfile.TemporaryDirectory() as raw:
            root = pathlib.Path(raw)

            def git(*args):
                return subprocess.run(
                    ["git", *args], cwd=root, check=True, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ).stdout.strip()

            def write(path, text):
                (root / path).write_text(text, encoding="utf-8")

            policy_path = ".github/scripts/check_integration_policy.py"
            (root / policy_path).parent.mkdir(parents=True)
            shutil.copyfile(SCRIPT.resolve().parents[4] / policy_path, root / policy_path)
            git("init")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            write("README.md", "Base\n")
            git("add", ".")
            git("commit", "-m", "chore: baseline")
            base = git("rev-parse", "HEAD")
            write("README.md", "Task\n")
            write("guide.md", "Task guide\n")
            git("add", ".")
            git("commit", "-m", "docs: task")
            previous = git("rev-parse", "HEAD")
            git("checkout", "-b", "accepted-main", base)
            write("README.md" if overlap else "accepted.md", "Accepted\n")
            if absorbed:
                write("guide.md", "Task guide\n")
            git("add", ".")
            git("commit", "-m", "docs: accepted parallel work")
            accepted = git("rev-parse", "HEAD")
            write("README.md", "Accepted and task\n" if overlap else "Task\n")
            if not drop_file:
                write("guide.md", "Task guide\n")
            if tool:
                (root / "tools/compiler").mkdir(parents=True)
                write("tools/compiler/link.py", "pass\n")
            if expand:
                write("accepted.md", "Accepted and added task change\n")
            git("add", ".")
            git("commit", "-m", "docs: integrated task")
            if absorbed:
                self.assertEqual(git("show", "HEAD:guide.md"), "Task guide")
            if body is not None:
                write("pr.md", body)
            return subprocess.run(
                [sys.executable, str(SCRIPT.resolve()), "--base", accepted,
                 "--head", previous if stale else "HEAD", "--previous-head", previous,
                 *(["--body-file", "pr.md"] if body is not None else [])],
                cwd=root, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )

    def test_reports_new_component_transition_change_and_manual(self):
        report = self.run_boundary(None)
        self.assertIn("`labkit.sample`: `new -> 1.0.0`", report)
        self.assertIn("Change: `docs/changes/2026/CHG-20260905-sample.md`", report)
        self.assertIn("manual: `docs/develop/libraries/sample/README.md` (changed)", report)

    def test_reports_existing_component_transition(self):
        report = self.run_boundary("1.0.0")
        self.assertIn("`labkit.sample`: `1.0.0 -> 1.0.1`", report)
        self.assertIn("# Integration policy\n- Passed", report)

    def test_existing_repository_record_edit_is_visible(self):
        report = self.run_boundary("1.0.0", edit_record=True)
        self.assertIn("repository [updated]", report)
        self.assertIn("labkit.sample (1.0.0 -> 1.0.1) [new]", report)

    def run_boundary(self, before, edit_record=False):
        # Real Git refs and the production policy supply the independent input;
        # omitting a new component must fail the report's review contract.
        with tempfile.TemporaryDirectory() as raw:
            root = pathlib.Path(raw)

            def git(*args):
                return subprocess.run(
                    ["git", *args], cwd=root, check=True, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                ).stdout.strip()

            def write(path, contents):
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(contents, encoding="utf-8")

            policy_path = ".github/scripts/check_integration_policy.py"
            (root / policy_path).parent.mkdir(parents=True)
            shutil.copyfile(SCRIPT.resolve().parents[4] / policy_path, root / policy_path)
            git("init")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            git("config", "commit.gpgsign", "false")
            record = "docs/changes/2026/CHG-20260904-service.md"
            header = "id: CHG-20260904-service\ndate: 2026-09-04\ncomponent: repository\n"
            if edit_record:
                write(record, header + "Original description.\n")
            version_path = "+labkit/+sample/version.m"
            if before:
                write(version_path, f'labkit.contract.versionInfo("sample", "{before}", ">=1 <2")')
            git("add", ".")
            git("commit", "-m", "chore: fixture baseline")
            base = git("rev-parse", "HEAD")
            if edit_record:
                write(record, header + "Corrected description.\n")
            after = "1.0.1" if before else "1.0.0"
            write(version_path, f'labkit.contract.versionInfo("sample", "{after}", ">=1 <2")')
            write("docs/develop/libraries/sample/README.md", "# Sample\n")
            write("docs/changes/2026/CHG-20260905-sample.md", (
                "id: CHG-20260905-sample\ndate: 2026-09-05\n"
                f"component: labkit.sample | {before or 'new'} -> {after}\n"
            ))
            git("add", ".")
            git("commit", "-m", "feat: sample component")
            (root / "docs/develop/libraries/sample/README.md").unlink()
            result = subprocess.run(
                [sys.executable, str(SCRIPT.resolve()), "--base", base, "--head", "HEAD"],
                cwd=root, check=True, text=True, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            return result.stdout

if __name__ == "__main__":
    unittest.main()
