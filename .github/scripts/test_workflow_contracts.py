"""Protect executable CI obligations without copying workflow prose or layout."""
from copy import deepcopy
from pathlib import Path
from hashlib import sha256
import json
import stat
from zipfile import ZipFile, ZipInfo
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    return yaml.safe_load((ROOT / ".github/workflows" / f"{name}.yml").read_text())


def action_steps(job, action):
    return [s for s in job.get("steps", []) if s.get("uses", "").split("@")[0] == action]


class WorkflowContracts(unittest.TestCase):
    def test_pr_description_corrections_trigger_policy_again(self):
        triggers = workflow("ci")[True]["pull_request"]["types"]
        self.assertTrue({"opened", "synchronize", "reopened", "edited"} <= set(triggers))

    def test_standalone_python_launcher_archive_preserves_tagged_entry_points(self):
        prefix = "LabKit Python Launcher/"
        entries = ("launcher.py", "launch.command", "launch.sh", "launch.cmd", "launch.ps1")
        executable = {"launch.command", "launch.sh"}
        with tempfile.TemporaryDirectory() as staging:
            archive = Path(staging) / "LabKit-Python-Launcher.zip"
            command = ["bash", ".github/scripts/build_python_launcher_asset.sh", "HEAD", str(archive)]
            subprocess.run(command, cwd=ROOT, check=True)
            first = archive.read_bytes()
            subprocess.run(command, cwd=ROOT, check=True)
            self.assertEqual(archive.read_bytes(), first)
            with ZipFile(archive) as bundled:
                self.assertEqual(set(bundled.namelist()), {prefix, prefix + "README.md",
                                                          *(prefix + name for name in entries)})
                self.assertIn(b"First use requires internet access", bundled.read(prefix + "README.md"))
                for name in entries:
                    reference = subprocess.check_output(["git", "show", f"HEAD:{name}"], cwd=ROOT)
                    self.assertEqual(bundled.read(prefix + name), reference)
                    mode = stat.S_IMODE(bundled.getinfo(prefix + name).external_attr >> 16)
                    self.assertEqual(bool(mode & 0o111), name in executable)

    def test_ci_gate_requires_scheduled_jobs_to_succeed(self):
        # Execute the actual gate over controlled GitHub outcomes. Removing a
        # failure check must fail this test, independent of names/formatting.
        jobs = workflow("ci")["jobs"]
        gate = jobs["ci-gate"]
        self.assertEqual(gate["name"], "CI Gate")
        self.assertEqual(gate["if"], "always()")
        for event, matlab, route, docs, python, reuse, expected in (
            ("push", "", "", "", "", False, {"python-packaging"}),
            ("push", "", "", "", "", True, set()),
            ("pull_request", "none", "", "false", "none", False, set()),
            ("pull_request", "none", "", "true", "source", False, {"docs-check", "python-packaging"}),
            ("pull_request", "focused", "linux", "false", "none", False, {"affected-linux"}),
            ("pull_request", "focused", "desktop", "true", "linked", False,
             {"affected-linux", "affected-desktop", "docs-check", "python-packaging"}),
            ("pull_request", "focused", "full", "true", "none", False,
             {"affected-linux", "platform-matrix", "docs-check", "python-packaging"}),
            ("pull_request", "full", "", "false", "none", False, {"platform-matrix"}),
            ("pull_request", "focused", "", "false", "none", False, {"affected-linux"}),
        ):
            required = {"policy", *expected}
            values = {
                "github.event_name": event,
                "needs.policy.outputs.matlab": matlab,
                "needs.affected-linux.outputs.route": route,
                "needs.policy.outputs.docs": docs,
                "needs.policy.outputs.python": python,
                "needs.policy.outputs.reuse-python": str(reuse).lower(),
            }
            cases = [(None, "success")] + [(job, outcome) for job in required
                                           for outcome in ("failure", "skipped", "cancelled")]
            for failed_job, outcome in cases:
                with self.subTest(event=event, matlab=matlab, route=route, job=failed_job, outcome=outcome):
                    script = gate["steps"][0]["run"]
                    for expression, value in values.items():
                        script = script.replace("${{ " + expression + " }}", value)
                    for job in gate["needs"]:
                        value = "success" if job in required else "skipped"
                        if job == failed_job:
                            value = outcome
                        script = script.replace("${{ needs." + job + ".result }}", value)
                    result = subprocess.run(["bash", "-e", "-c", script], capture_output=True)
                    valid = matlab != "focused" or bool(route)
                    self.assertEqual(result.returncode == 0, failed_job is None and valid)

    def test_release_checks_python_provenance_before_tagging(self):
        spec = workflow("release")
        self.assertNotIn("include_python", spec[True]["workflow_dispatch"]["inputs"])
        jobs = spec["jobs"]
        assets = jobs["python-assets"]
        self.assertEqual(assets["needs"], "validate-request")
        self.assertNotIn("if", assets)
        self.assertEqual(assets["uses"], "./.github/workflows/python-release-assets.yml")
        self.assertEqual(assets["with"], {"version": "${{ needs.validate-request.outputs.version }}",
                                          "python_profile": "mat-objects", "portable_only": True})
        builder_spec = workflow("python-release-assets")
        self.assertEqual(builder_spec["permissions"], {"contents": "read"})
        builder = builder_spec["jobs"]["python-assets"]
        build = next(step for step in builder["steps"]
                     if "build_python_release_assets.sh" in step.get("run", ""))
        self.assertEqual(build["env"]["PYTHON_PROFILE"], "${{ inputs.python_profile }}")
        self.assertIn('"$PYTHON_PROFILE"', build["run"])
        targets = builder["strategy"]["matrix"]["platform"]
        self.assertIn("inputs.portable_only", targets)
        for target in ("macos-arm64", "linux-arm64", "linux-x64", "windows-x64"):
            self.assertIn(target, targets)
        draft = jobs["create-draft"]
        self.assertIn("python-assets", draft["needs"])
        self.assertIn("needs.python-assets.result == 'success'", draft["if"])
        steps = draft["steps"]
        verify_index, verify = next((i, step) for i, step in enumerate(steps)
                                    if step["name"].startswith("Verify Python archive"))
        tag_index = next(i for i, step in enumerate(steps) if step["name"] == "Push validated tag")
        self.assertLess(verify_index, tag_index)
        self.assertNotIn("if", verify)
        self.assertIn("build_python_launcher_asset.sh", steps[tag_index - 1]["run"])
        self.assertIn("LabKit-Python-Launcher.zip", steps[tag_index + 1]["run"])
        verifier_action = "./.github/actions/verify-python-release"
        self.assertEqual(verify["uses"], verifier_action)
        self.assertEqual(verify["with"], {"version": assets["with"]["version"],
                                          "profile": assets["with"]["python_profile"],
                                          "portable_only": "true",
                                          "archives": "artifacts/python-release"})
        self.assertFalse(builder_spec[True]["workflow_call"]["inputs"]["verify_assembly"]["default"])
        assembly = builder_spec["jobs"]["verify-assembly"]
        self.assertEqual(assembly["needs"], "python-assets")
        self.assertEqual(assembly["if"], "inputs.verify_assembly")
        download, = action_steps(assembly, "actions/download-artifact")
        self.assertTrue(download["with"]["merge-multiple"])
        rehearsal_verify, = action_steps(assembly, verifier_action)
        self.assertEqual(rehearsal_verify["with"], {"version": "${{ inputs.version }}",
                                                     "profile": "${{ inputs.python_profile }}",
                                                     "portable_only": "${{ inputs.portable_only }}",
                                                     "archives": download["with"]["path"]})
        verifier = yaml.safe_load((ROOT / verifier_action / "action.yml").read_text())
        verifier_steps = verifier["runs"]["steps"]
        system_dependencies = next(step for step in verifier_steps if "libegl1" in step["run"])
        self.assertEqual(system_dependencies["if"], "runner.os == 'Linux'")
        self.assertLess(verifier_steps.index(system_dependencies), len(verifier_steps) - 1)
        run = verifier_steps[-1]["run"]
        self.assertIn('verify+=(--mat-objects)', run)
        self.assertIn("uv run --project tools/python-packaging --locked python -B", run)
        self.assertNotIn("--group", run)
        self.assertIn('verify_release.py "$PYTHON_ARCHIVES" "$RELEASE_TAG" "$GITHUB_SHA" --print-paths', run)
        self.assertIn("labkit-python-release-assets.txt", run)

    def test_release_verifier_rejects_divergence_from_compiled_source(self):
        with patch.object(sys, "path", [str(ROOT / "tools/python-packaging"), *sys.path]):
            from bundle_runtime import MAT_OBJECTS_PYTHON, PYTHON, runtime_entrypoint
            import verify_release as verifier

        tag = "v1.2.3"
        commit = "1" * 40
        targets = {
            "": None, "-macOS-arm64": "macos-arm64", "-Linux-arm64": "linux-arm64",
            "-Linux-x64": "linux-x64", "-Windows-x64": "windows-x64",
        }
        app = {"declaration": "fixture.json", "module": "compiled_fixture", "version": "1.0.0",
               "sourceSha256": {"definition.m": "2" * 64}, "dependencyGroups": []}
        entries = {"fixture.json": b"{}", "compiled_fixture.py": b"ENTRIES = {}",
                   "optional_runtime.py": b"pass", "launch.sh": b"#!/bin/sh", "uv.lock": b"locked",
                   ".python-version": f"{PYTHON}\n".encode(), "assets/fixture/data.txt": b"synthetic"}
        expected = {"schema": 1, "sourceCommit": commit, "apps": {"fixture": app},
                    "dependencies": {"numpy": "pinned"}}

        def fingerprints(files):
            return {name: sha256(content).hexdigest() for name, content in files.items()}

        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)

            def archive(suffix, *, updates=None, replace=None, omit=None, unhashed=None, extra=False,
                        executable=True, version=PYTHON, wrong_target=False, altered_interpreter=False):
                target = "linux-x64" if wrong_target else targets[suffix]
                path = output / f"LabKit-Python-{tag}{suffix}.zip"
                manifest = {**deepcopy(expected), "releaseVersion": tag}
                files = dict(entries)
                if target and target != "macos-arm64":
                    for name in ("uv.lock", ".python-version"):
                        del files[name]
                dependency_versions = (updates or {}).get("dependencies", manifest["dependencies"])
                for dependency, dependency_version in dependency_versions.items():
                    files[f"LICENSES/{dependency}/METADATA.txt"] = (
                        f"Metadata-Version: 2.4\nName: {dependency}\nVersion: {dependency_version}\n".encode())
                files.update(replace or {})
                if omit:
                    del files[omit]
                manifest["payloadSha256"] = fingerprints(files)
                files.update(unhashed or {})
                interpreter = runtime_entrypoint(version, target) if target else None
                if interpreter:
                    manifest["embeddedRuntime"] = {
                        "target": target, "python": version, "entrypoint": interpreter,
                        "payloadSha256": fingerprints({interpreter: b"interpreter"}),
                    }
                manifest.update(updates or {})
                with ZipFile(path, "w") as bundle:
                    prefix = "LabKit Python/"
                    bundle.writestr(prefix + "manifest.json", json.dumps(manifest))
                    for name, data in files.items():
                        bundle.writestr(prefix + name, data)
                    if interpreter:
                        info = ZipInfo(prefix + interpreter)
                        info.create_system = 3
                        info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
                        bundle.writestr(info, b"wrong" if altered_interpreter else b"interpreter")
                    if extra:
                        bundle.writestr(prefix + "unexpected.txt", b"unlisted")
                return path

            with patch.object(verifier, "compile_payload", return_value=(expected, entries, set())) as compile_once:
                paths = tuple(archive(suffix) for suffix in targets)
                self.assertEqual(verifier.verify_release(output, tag, commit), paths)
                compile_once.assert_called_once()
                with self.assertRaisesRegex(ValueError, "checkout does not match"):
                    verifier.verify_release(output, tag, "0" * 40)
                for changes, diagnostic in (
                    ({"updates": {"sourceCommit": "different"}}, "Invalid release provenance"),
                    ({"updates": {"sourceModified": True}}, "modified LabKit checkout"),
                    ({"updates": {"releaseVersion": "v1.2.4"}}, "does not match the release tag"),
                    ({"updates": {"dependencies": {}}}, "Release dependencies differ"),
                    ({"updates": {"apps": {"fixture": {**app, "sourceSha256": {}}}}}, "source fingerprints differ"),
                    ({"wrong_target": True}, "Unexpected runtime target"),
                    ({"version": MAT_OBJECTS_PYTHON}, "Embedded interpreter differs"),
                    ({"executable": False}, "Embedded interpreter is not executable"),
                    ({"altered_interpreter": True}, "Invalid payload fingerprint: runtime/bin/python"),
                    ({"unhashed": {"launch.sh": b"unverified launcher"}}, "Invalid payload fingerprint: launch.sh"),
                    ({"extra": True}, "Archive members do not match"),
                    ({"replace": {"uv.lock": b"foreign lock"}}, "Unexpected release payload: uv.lock"),
                    ({"replace": {"compiled_fixture.py": b"tampered"}}, "Archived compiled_fixture.py differs"),
                    ({"omit": "optional_runtime.py"}, "Archived optional_runtime.py differs"),
                    ({"omit": "LICENSES/numpy/METADATA.txt"}, "Missing locked dependency metadata: numpy"),
                    ({"replace": {"LICENSES/numpy/METADATA.txt": b"Name: numpy\nVersion: other\n"}},
                     "Dependency metadata differs from the target lock: numpy"),
                    ({"replace": {"LICENSES/numpy/METADATA.txt": b"Name: numpy\nName: scipy\nVersion: pinned\n"}},
                     "Invalid dependency metadata: numpy"),
                    ({"replace": {"assets/unexpected.txt": b"foreign"}}, "Unexpected release payload"),
                ):
                    with self.subTest(changes=changes):
                        archive("-Linux-arm64", **changes)
                        with self.assertRaisesRegex(ValueError, diagnostic):
                            verifier.verify_release(output, tag, commit)

                archive("-Linux-arm64")
                archive("-macOS-arm64", replace={"uv.lock": b"foreign lock"})
                with self.assertRaisesRegex(ValueError, "Archived uv.lock differs"):
                    verifier.verify_release(output, tag, commit)
                archive("-macOS-arm64")
                for name, content in (("uv.lock", b"foreign lock"), (".python-version", b"3.12")):
                    with self.subTest(source_input=name):
                        archive("", replace={name: content})
                        with self.assertRaisesRegex(ValueError, f"Archived {name} differs"):
                            verifier.verify_release(output, tag, commit)
                archive("")
                paths[-1].unlink()
                with self.assertRaisesRegex(ValueError, "Windows-x64.zip"):
                    verifier.verify_release(output, tag, commit)
                with self.assertRaisesRegex(ValueError, "Unexpected MAT object dependency profile"):
                    verifier.verify_release(output, tag, commit, mat_objects=True)

            expected["dependencies"]["mat-io"] = "pinned"
            entries[".python-version"] = f"{MAT_OBJECTS_PYTHON}\n".encode()
            video = {"declaration": "video_fixture.json", "module": "compiled_video_fixture", "version": "1.0.0"}
            video_files = {"video_fixture.json": b"{}", "compiled_video_fixture.py": b"ENTRIES = {}"}
            source_expected = {**expected, "apps": {**expected["apps"], "video_fixture": video},
                               "dependencies": {**expected["dependencies"], "av": "pinned"}}

            def compile_profile(roots, *, mat_objects):
                self.assertTrue(mat_objects)
                if any(root.name == "video_marker" for root in roots):
                    return source_expected, entries | video_files, {"mat-objects", "video"}
                return expected, entries, {"mat-objects"}

            with patch.object(verifier, "compile_payload", side_effect=compile_profile) as compile_profiles:
                source = archive("", updates=source_expected, replace=video_files)
                paths = (source, *(archive(suffix, version=MAT_OBJECTS_PYTHON) for suffix in targets if suffix))
                self.assertEqual(verifier.verify_release(output, tag, commit, mat_objects=True), paths)
                self.assertEqual(compile_profiles.call_count, 2)
                archive("")
                with self.assertRaisesRegex(ValueError, "source fingerprints differ"):
                    verifier.verify_release(output, tag, commit, mat_objects=True)

    def test_release_builder_rejects_dirty_checkout_before_staging(self):
        with tempfile.TemporaryDirectory() as folder:
            checkout = Path(folder) / "source checkout"
            script = Path(".github/scripts/build_python_release_assets.sh")
            builder = checkout / script
            builder.parent.mkdir(parents=True)
            builder.write_bytes((ROOT / script).read_bytes())
            tracked = checkout / "product.m"
            tracked.write_text("% source\n")
            for command in (["init", "-q"], ["add", "."],
                            ["-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                             "commit", "-qm", "source"]):
                subprocess.run(["git", *command], cwd=checkout, check=True, capture_output=True)
            output = Path(folder) / "archives"
            for dirty in (tracked, checkout / "untracked.m"):
                with self.subTest(dirty=dirty.name):
                    dirty.write_text("% local change\n")
                    result = subprocess.run(["bash", str(builder), "v0.0.0", str(output)],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("require a clean source checkout", result.stderr)
                    self.assertFalse(output.exists())
                if dirty == tracked:
                    tracked.write_text("% source\n")

    def test_pr_routes_owners_independently(self):
        from pr_scope import Scope, validation_scope

        launcher = "+labkit/+app/+internal/+launcher/createLauncherView.m"
        app = "apps/electrochem/csc/+csc/definition.m"
        for paths, expected in (
            ([], Scope("full", "full", True)),
            (["AGENTS.md", "docs/AGENTS.md"], Scope()),
            (["docs/develop/testing.md"], Scope(docs=True)),
            ([launcher, "AGENTS.md"], Scope("focused", "none", True)),
            (["+labkit/+app/Definition.m"], Scope("full", "linked", True)),
            (["+labkit/+rhs/indexFile.m", app], Scope("focused", "linked", True)),
            (["tools/docs/renderLabKitDocs.m"], Scope("focused", "none", True)),
            (["+labkit/+app/+internal/+native/lightAppearance.m"], Scope("full", "full", True)),
            (["tools/docs/assets/labkit-perspective.svg"], Scope("focused", "full", True)),
            (["tools/codecheck/runCodecheckReport.m"], Scope("focused")),
            (["tests/specs/labkit/rhs/RhsFacadeSpec.m"], Scope("focused")),
            (["tests/+testfixtures/example.m"], Scope("full")),
            (["tools/python-packaging/translate_ast.py"], Scope("none", "source")),
            (["launch.ps1"], Scope("none", "full")),
            (["launch.sh"], Scope("none", "full")),
            (["launch.command"], Scope("none", "full")),
            (["launch.cmd"], Scope("none", "full")),
            ([app, "tools/python-packaging/uv.lock"], Scope("focused", "full", True)),
            ([".github/workflows/docs-pages.yml"], Scope(docs=True)),
            ([".github/workflows/ci.yml"], Scope("full", "full", True)),
            (["unknown/owner.m"], Scope("full", "full", True)),
            (["docs/name\nnext.md"], Scope("full", "full", True)),
        ):
            with self.subTest(paths=paths):
                self.assertEqual(validation_scope(paths, exists=lambda _: True), expected)
                self.assertEqual(validation_scope(paths[::-1], exists=lambda _: True), expected)
        for deleted in (launcher, app, "tests/specs/apps/example/RemovedSpec.m"):
            self.assertEqual(validation_scope([deleted], exists=lambda _: False), Scope("full", "full", True))

    def test_linked_python_retains_the_device_platform_matrix(self):
        from python_impact import select_python

        app = "apps/family/sample"
        for affected, expected in (
            ([], ("none", [])),
            ([(app, ["mat-objects"])], ("linked", [app])),
            ([(app, ["serial"])], ("full", [app])),
            ([(app, ["mat-objects", "nidmm"])], ("full", [app])),
        ):
            with self.subTest(affected=affected):
                with patch("python_impact.affected_apps", return_value=affected):
                    self.assertEqual(select_python({"changed.m"}), expected)

    def test_python_packaging_checks_source_and_embedded_targets(self):
        reusable = "./.github/workflows/python-packaging.yml"
        required_job = workflow("ci")["jobs"]["python-packaging"]
        self.assertEqual(required_job["uses"], reusable)
        self.assertIn("policy", required_job["needs"])
        self.assertIn("needs.policy.outputs.python", required_job["if"])
        feedback = workflow("development-feedback")
        self.assertFalse(feedback[True]["workflow_dispatch"]["inputs"]["python_packaging"]["default"])
        self.assertEqual(feedback["jobs"]["python-packaging"]["uses"], reusable)
        self.assertEqual(feedback[True]["workflow_dispatch"]["inputs"]["python_release_profile"]["default"], "none")
        release_assets = feedback["jobs"]["python-release-assets"]
        self.assertEqual(release_assets["uses"], "./.github/workflows/python-release-assets.yml")
        self.assertEqual(release_assets["with"], {"version": "v0.0.0",
                                                 "python_profile": "${{ inputs.python_release_profile }}",
                                                 "retention_days": 1, "verify_assembly": True})
        self.assertEqual(release_assets["if"],
                         "github.event_name == 'workflow_dispatch' && inputs.python_release_profile != 'none'")
        self.assertEqual(feedback["jobs"]["python-packaging"]["if"],
                         "github.event_name == 'workflow_dispatch' && inputs.python_release_profile == 'none' && inputs.python_packaging")
        self.assertEqual(feedback["jobs"]["focused-feedback"]["if"],
                         "github.event_name != 'workflow_dispatch' || (inputs.python_release_profile == 'none' && !inputs.python_packaging)")
        spec = workflow("python-packaging")
        self.assertIn("workflow_call", spec[True])
        job = spec["jobs"]["python-packaging"]
        self.assertEqual(job["runs-on"], "${{ matrix.runner }}")
        full, source = [json.loads(value) for value in job["strategy"]["matrix"].split("'")
                        if value.startswith("{")]
        self.assertEqual([item["target"] for item in source["include"]], ["linux-x64"])
        self.assertEqual({item["runner"]: item.get("target") for item in full["include"]},
                         {"macos-15": "macos-arm64", "ubuntu-24.04-arm": "linux-arm64",
                          "ubuntu-26.04": "linux-x64", "windows-2025": "windows-x64"})
        steps = job["steps"]
        linux = next(step for step in steps if step.get("name") == "Install Linux Qt system libraries")
        smoke = next(step for step in steps if "coverage/smoke_source_bundle.sh" in step.get("run", ""))
        self.assertEqual(linux["if"], "runner.os == 'Linux'")
        self.assertLess(steps.index(linux), steps.index(smoke))
        self.assertIn("build-essential", linux["run"])
        self.assertEqual(smoke["env"]["LABKIT_TEST_MAT_OBJECTS"], "1")
        preflight = next(step for step in steps if "--check-source" in step.get("run", ""))
        self.assertIn("--all-public", preflight["run"])
        self.assertIn("--check-source --mat-objects", preflight["run"])
        self.assertNotIn("if", preflight)
        self.assertLess(steps.index(preflight), steps.index(smoke))
        embedded = next(step for step in steps if "coverage/smoke_runtime_bundle.sh" in step.get("run", ""))
        self.assertIn("--verified --with-runtime", embedded["run"])
        self.assertEqual(embedded["env"]["LABKIT_RUNTIME_TARGET"], "${{ matrix.target }}")
        self.assertLess(steps.index(smoke), steps.index(embedded))
        self.assertEqual(smoke["if"], "runner.os != 'Windows'")
        self.assertEqual(embedded["if"], "inputs.mode == 'full' && runner.os != 'Windows'")
        devices = next(step for step in steps if "coverage/smoke_device_bundles.sh" in step.get("run", ""))
        self.assertEqual(devices["if"], "inputs.mode == 'full' && (matrix.target == 'macos-arm64' || matrix.target == 'linux-x64')")
        windows = next(step for step in steps if step.get("shell") == "pwsh")
        self.assertEqual(windows["if"], "inputs.mode == 'full' && runner.os == 'Windows'")
        windows_embedded = next(step for step in steps if "coverage/smoke_runtime_bundle.ps1" in step.get("run", ""))
        self.assertIn("--verified --with-runtime", windows_embedded["run"])
        self.assertEqual(windows_embedded["if"], "inputs.mode == 'full' && runner.os == 'Windows'")
        for check in ("--app labkit_Mark10Monitor_app --app labkit_NIDMMRecorder_app",
                      "--mat-objects --with-runtime --bundle-label DEVICES", '-Devices'):
            self.assertIn(check, windows_embedded["run"])
        runtime_smoke = (ROOT / "tools/python-packaging/coverage/smoke_runtime_bundle.ps1").read_text()
        self.assertIn("--expect-windows-no-driver", runtime_smoke)
        self.assertLess(steps.index(windows), steps.index(windows_embedded))
        windows_smoke = "./tools/python-packaging/coverage/smoke_source_bundle.ps1"
        self.assertEqual(windows["run"], windows_smoke)
        source_smoke = (ROOT / "tools/python-packaging/coverage/smoke_source_bundle.sh").read_text()
        self.assertIn('$exported_tool/coverage/verify_independent_app.py', source_smoke)
        self.assertIn('$coverage/verify_public_bundle.py', source_smoke)
        smoke_script = (ROOT / windows_smoke).read_text(encoding="utf-8")
        for check in ("launch.ps1", "--check", "--list", "unknown_app", "probe_chrono_import.py",
                      "verify_pulse_bundle.py", "$sourceTool/coverage/verify_independent_app.py",
                      "workflow_apps.tsv", "mat-objects", "video-source", "$sourceTool/coverage/verify_public_bundle.py"):
            self.assertIn(check, smoke_script)

    def test_scope_includes_earlier_pr_commits_and_excludes_base_only_changes(self):
        selector = ROOT / ".github/scripts/pr_scope.py"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def git(*args):
                subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

            def commit(path):
                file = root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("fixture", encoding="utf-8")
                git("add", path)
                git("commit", "-m", "fixture")

            git("init", "-b", "main")
            git("config", "user.name", "Fixture")
            git("config", "user.email", "fixture@example.invalid")
            old = "docs/old guide.md"
            commit(old)
            git("switch", "-c", "topic")
            git("mv", old, "docs/guide.md")
            git("commit", "-m", "rename guide")
            app = "apps/example/sample/+sample/definition.m"
            commit(app)
            git("switch", "main")
            commit("+labkit/shared.m")
            git("merge", "--no-ff", "topic", "-m", "merge fixture")
            paths = root / "paths.txt"
            actual = subprocess.check_output(
                [sys.executable, selector, "--paths-file", paths], cwd=root, text=True)
            self.assertEqual(json.loads(actual), {"matlab": "focused", "python": "linked", "docs": True})
            self.assertEqual(set(paths.read_text().splitlines()), {app, old, "docs/guide.md"})

    def test_platform_coverage_and_profile_dispatch_agree(self):
        jobs = workflow("ci")["jobs"]
        platform = jobs["platform-matrix"]
        self.assertIn("policy", platform["needs"])
        self.assertEqual(jobs["docs-check"]["needs"], "policy")
        matrix = platform["strategy"]["matrix"]["include"]
        self.assertTrue({("linux", "R2022b"), ("windows", "R2022b"),
                         ("linux", "latest"), ("windows", "latest"),
                         ("macos", "latest")} <= {(r["id"], r["release"]) for r in matrix})
        for row in matrix:
            profiles = {p for p in ("headless", "apps") if row[f"run_{p}"]}
            self.assertEqual(profiles, set(row["profiles"].split(",")))
            self.assertIn("apps", profiles)
            if row["release"] == "R2022b" or row["id"] == "linux":
                self.assertIn("headless", profiles)
        builds = action_steps(platform, "matlab-actions/run-build")
        self.assertTrue({"headless", "apps"} <= {s["with"]["tasks"] for s in builds})
        for step in builds:
            self.assertEqual(step["if"], "matrix.run_" + step["with"]["tasks"])
        self.assertEqual(action_steps(jobs["docs-check"], "matlab-actions/run-build")[0]["with"]["tasks"], "docsCheck")

    def test_matlab_runtimes_do_not_request_optional_toolboxes(self):
        for name in ("ci", "development-feedback", "docs-pages"):
            for job in workflow(name)["jobs"].values():
                for step in action_steps(job, "matlab-actions/setup-matlab"):
                    self.assertNotIn("products", step.get("with", {}))

    def test_mac_app_partitions_are_complete_and_dispatch_their_indices(self):
        platform = workflow("ci")["jobs"]["platform-matrix"]
        rows = [r for r in platform["strategy"]["matrix"]["include"] if r["id"] == "macos"]
        counts = {r.get("apps_shard_count", 1) for r in rows}
        self.assertEqual(len(counts), 1)
        count = counts.pop()
        self.assertGreater(count, 1)
        self.assertEqual(sorted(r["apps_shard_index"] for r in rows), list(range(1, count + 1)))
        self.assertEqual(len({r["shard_id"] for r in rows}), count)
        for row in rows:
            self.assertEqual(row["profiles"], "apps")
            self.assertFalse(row["run_headless"])
            self.assertTrue(row["run_apps"])
        apps = next(s for s in platform["steps"] if s.get("id") == "apps")
        self.assertEqual(apps["env"]["LABKIT_TEST_SHARD_INDEX"], "${{ matrix.apps_shard_index || 1 }}")
        self.assertEqual(apps["env"]["LABKIT_TEST_SHARD_COUNT"], "${{ matrix.apps_shard_count || 1 }}")
        self.assertEqual(apps["env"]["LABKIT_TEST_SHARD_TIMINGS"],
                         "${{ matrix.id == 'macos' && '.github/app-test-costs.json' || '' }}")

    def test_feedback_can_cancel_and_hands_off_before_matlab(self):
        spec = workflow("development-feedback")
        # PyYAML's YAML 1.1 resolver reads the GitHub key `on` as True.
        self.assertIn("main", spec[True]["push"]["branches-ignore"])
        self.assertTrue(spec["concurrency"]["cancel-in-progress"])
        group = spec["concurrency"]["group"]
        self.assertIn("development-feedback-${{ github.ref }}", group)
        self.assertIn("github.event_name == 'workflow_dispatch' && (", group)
        release = group.index("inputs.python_release_profile != 'none' && format('python-release-{0}', inputs.python_release_profile)")
        packaging = group.index("inputs.python_packaging && 'python-packaging'")
        self.assertLess(release, packaging)
        self.assertTrue(group.endswith(") || 'matlab' }}"))
        for job in spec["jobs"].values():
            for step in job.get("steps", []):
                if step.get("uses", "").startswith("matlab-actions/"):
                    self.assertEqual(step["if"], "steps.handoff.outputs.should_run == 'true'")

    def test_feedback_routes_governance_and_python_only_before_matlab(self):
        steps = workflow("development-feedback")["jobs"]["focused-feedback"]["steps"]
        handoff = next(step["run"] for step in steps if step.get("id") == "handoff")
        guidance = ("AGENTS.md\n"
                    "+labkit/AGENTS.override.md\n"
                    ".agents/skills/labkit-pr-integrator/agents/openai.yaml\n"
                    ".agents/skills/behavior-evals.json\n")
        cases = [
            ("push", guidance, "false"),
            ("push", guidance + "+labkit/+biosignal/readRecording.m\n", "true\nrun_python=true"),
            ("push", ".agents/skills/example/scripts/test_example.py\n", "true\nrun_python=true"),
            ("push", ".agents/skills/example/scripts/fixture.json\n", "true\nrun_python=true"),
            ("push", "", "true\nrun_python=true"),
            ("push", "tools/python-packaging/translate_ast.py\n", "false\nrun_python=true"),
            ("push", "tools/python-packaging/translate_ast.py\ndocs/develop/testing.md\n", "true\nrun_python=true"),
            ("workflow_dispatch", guidance, "true"),
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".github").mkdir()
            (root / ".github/scripts").symlink_to(ROOT / ".github/scripts")
            paths = root / "artifacts/development-feedback/changed-paths.txt"
            paths.parent.mkdir(parents=True)
            mock_gh = root / "gh"
            mock_gh.write_text("#!/bin/bash\necho 0\n", encoding="utf-8")
            mock_gh.chmod(0o755)
            mock_git = root / "git"
            mock_git.write_text("#!/bin/bash\ntr '\\n' '\\000' <artifacts/development-feedback/changed-paths.txt\n",
                                encoding="utf-8")
            mock_git.chmod(0o755)
            (paths.parent / "base-sha.txt").write_text("base\n", encoding="utf-8")
            (paths.parent / "head-sha.txt").write_text("head\n", encoding="utf-8")
            output = root / "github-output"
            env = dict(os.environ, GITHUB_OUTPUT=str(output),
                       GITHUB_REPOSITORY="owner/repo", GITHUB_REPOSITORY_OWNER="owner",
                       HEAD_BRANCH="task",
                       PATH=os.pathsep.join([folder, str(Path(sys.executable).parent),
                                            os.environ["PATH"]]))
            for event, changed_paths, should_run in cases:
                with self.subTest(event=event, changed_paths=changed_paths):
                    paths.write_text(changed_paths, encoding="utf-8")
                    output.write_text("", encoding="utf-8")
                    subprocess.run(["bash", "-e", "-c", handoff], cwd=root,
                                   env=dict(env, EVENT_NAME=event), check=True,
                                   capture_output=True, text=True)
                    self.assertEqual(output.read_text(encoding="utf-8"),
                                     f"should_run={should_run}\n")

    def test_pages_deploys_generated_site(self):
        spec = workflow("docs-pages")
        self.assertEqual(spec[True]["push"]["branches"], ["main"])
        self.assertIn("site/", (ROOT / ".gitignore").read_text().splitlines())
        deploy = spec["jobs"]["deploy"]
        build = spec["jobs"][deploy["needs"]]
        self.assertIsNot(build, deploy)
        self.assertEqual(action_steps(build, "matlab-actions/run-build")[0]["with"]["tasks"], "docs")
        self.assertEqual(action_steps(build, "actions/upload-pages-artifact")[0]["with"]["path"], "site")
        self.assertFalse(action_steps(build, "actions/deploy-pages"))
        self.assertTrue(action_steps(deploy, "actions/deploy-pages"))
        for action in ("matlab-actions/setup-matlab", "matlab-actions/run-build",
                       "actions/upload-pages-artifact"):
            self.assertFalse(action_steps(deploy, action))


if __name__ == "__main__":
    unittest.main()
