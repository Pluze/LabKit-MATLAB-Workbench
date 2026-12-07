"""Check exact-tree evidence and conservative main fallback."""
from copy import deepcopy
import unittest

from main_python_evidence import find_evidence


class MainPythonEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.repository = "owner/LabKit"
        self.pull = {
            "number": 123, "merge_commit_sha": "merge", "merged_at": "2026-12-06T18:00:00Z",
            "base": {"ref": "main", "sha": "base"},
            "head": {"sha": "head", "repo": {"full_name": self.repository}},
        }
        self.run = {
            "id": 1, "head_sha": "head", "event": "pull_request", "conclusion": "success",
            "created_at": "2026-12-06T17:00:00Z", "head_repository": {"full_name": self.repository},
            "html_url": "https://github.com/owner/LabKit/actions/runs/1",
        }
        self.artifact = {
            "name": "verified-python-route-123-base-tree", "expired": False,
            "created_at": "2026-12-06T17:59:00Z",
        }

    def lookup(self, route):
        prefix = f"repos/{self.repository}"
        endpoints = {
            f"{prefix}/commits/merge/pulls": [self.pull],
            f"{prefix}/actions/workflows/ci.yml/runs?event=pull_request&status=success&head_sha=head&per_page=10":
                {"workflow_runs": [self.run]},
            f"{prefix}/actions/runs/1/artifacts?name=verified-python-route-123-base-tree":
                {"artifacts": [self.artifact]},
        }
        return endpoints[route]

    def resolve(self):
        return find_evidence(self.repository, "merge", "base", "tree", self.lookup)

    def test_same_protected_pr_and_tree_reuses_evidence(self):
        self.assertEqual(self.resolve(), self.run["html_url"])

    def test_stale_missing_or_untrusted_evidence_requires_revalidation(self):
        for target, changes in (
            (self.pull, {"merge_commit_sha": "other"}),
            (self.pull, {"merged_at": None}),
            (self.pull, {"base": {"ref": "main", "sha": "other"}}),
            (self.run, {"head_repository": {"full_name": "other/LabKit"}}),
            (self.run, {"conclusion": "failure"}),
            (self.run, {"head_sha": "different"}),
            (self.artifact, {"name": "verified-python-route-123-base-different"}),
            (self.artifact, {"created_at": "2026-12-06T18:01:00Z"}),
            (self.artifact, {"expired": True}),
        ):
            with self.subTest(changes=changes):
                original = deepcopy(target)
                try:
                    target.update(changes)
                    self.assertIsNone(self.resolve())
                finally:
                    target.clear()
                    target.update(original)
