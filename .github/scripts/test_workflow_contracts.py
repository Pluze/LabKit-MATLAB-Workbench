"""Protect executable CI obligations without copying workflow prose or layout."""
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

import yaml

ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    return yaml.safe_load((ROOT / ".github/workflows" / f"{name}.yml").read_text())


def action_steps(job, action):
    return [s for s in job.get("steps", []) if s.get("uses", "").split("@")[0] == action]


class WorkflowContracts(unittest.TestCase):
    def test_ci_gate_requires_scheduled_jobs_to_succeed(self):
        # Execute the actual gate over controlled GitHub outcomes. Removing a
        # failure check must fail this test, independent of names/formatting.
        jobs = workflow("ci")["jobs"]
        gate = jobs["ci-gate"]
        self.assertEqual(gate["name"], "CI Gate")
        self.assertEqual(gate["if"], "always()")
        self.assertEqual(set(gate["needs"]), {"policy", "platform-matrix", "docs-check", "affected-apps", "python-packaging"})
        for event, scope, required, python_packaging in (
            ("push", "", [], False),
            ("pull_request", "policy", [], False),
            ("pull_request", "docs", ["docs-check"], False),
            ("pull_request", "apps", ["docs-check", "affected-apps"], False),
            ("pull_request", "apps", ["docs-check", "affected-apps"], True),
            ("pull_request", "full", ["docs-check", "platform-matrix"], True),
            ("pull_request", "", [], False),
        ):
            required = {"policy", *required}
            if event == "push" or python_packaging:
                required.add("python-packaging")
            cases = [(None, "success")] + [(job, outcome) for job in required
                                           for outcome in ("failure", "skipped", "cancelled")]
            for failed_job, outcome in cases:
                with self.subTest(event=event, scope=scope, job=failed_job, outcome=outcome):
                    script = gate["steps"][0]["run"].replace("${{ github.event_name }}", event)
                    script = script.replace("${{ needs.policy.outputs.scope }}", scope)
                    script = script.replace("${{ needs.policy.outputs.python-packaging }}",
                                            "true" if python_packaging else "false")
                    for job in gate["needs"]:
                        value = "success" if job in required else "skipped"
                        if job == failed_job:
                            value = outcome
                        script = script.replace("${{ needs." + job + ".result }}", value)
                    result = subprocess.run(["bash", "-e", "-c", script], capture_output=True)
                    valid_scope = event == "push" or bool(scope)
                    self.assertEqual(result.returncode == 0, failed_job is None and valid_scope)

    def test_release_checks_python_provenance_before_tagging(self):
        spec = workflow("release")
        self.assertFalse(spec[True]["workflow_dispatch"]["inputs"]["include_python"]["default"])
        jobs = spec["jobs"]
        self.assertEqual(jobs["python-assets"]["needs"], "validate-request")
        self.assertEqual(jobs["python-assets"]["if"], "inputs.include_python")
        self.assertEqual({row["platform"] for row in jobs["python-assets"]["strategy"]["matrix"]["include"]},
                         {"macos-arm64", "linux-arm64", "linux-x64", "windows-x64"})
        draft = jobs["create-draft"]
        self.assertIn("python-assets", draft["needs"])
        self.assertIn("needs.python-assets.result == 'success'", draft["if"])
        steps = draft["steps"]
        verify_index, verify = next((i, step) for i, step in enumerate(steps)
                                    if step["name"].startswith("Verify Python archive"))
        tag_index = next(i for i, step in enumerate(steps) if step["name"] == "Push validated tag")
        self.assertLess(verify_index, tag_index)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "artifacts/python-release"
            output.mkdir(parents=True)

            catalog = ROOT / "tools/python-packaging/coverage/workflow_apps.tsv"
            def app_fixture(app_path, groups=()):
                app_root = ROOT / "apps" / app_path
                definition, = app_root.glob("+*/definition.m")
                sdk = ROOT / "+labkit/+app/version.m"
                app = app_root.name
                return {"dependencyGroups": list(groups), "version": "1.0.0",
                        "declaration": f"{app}.json", "module": f"compiled_{app}",
                        "sourceSha256": {definition.relative_to(app_root).as_posix():
                                         sha256(definition.read_bytes()).hexdigest()},
                        "sdkSourceSha256": {sdk.relative_to(ROOT).as_posix():
                                            sha256(sdk.read_bytes()).hexdigest()}}

            suites = [line.split("\t") for line in catalog.read_text(encoding="utf-8").splitlines()]
            apps = {path.rsplit("/", 1)[1]: app_fixture(path)
                    for suite, path, _ in suites if suite in {"combined", "standalone"}}

            tool = catalog.parent.parent
            lock_data = (tool / "target/uv.lock").read_bytes()
            locked_profiles = json.loads(subprocess.check_output([
                sys.executable, "-c",
                "import json, pathlib; from bundle_runtime import locked_versions; "
                "print(json.dumps({str(objects): locked_versions(pathlib.Path('target'), "
                "['mat-objects'] if objects else []) for objects in (False, True)}))",
            ], cwd=tool, text=True))

            static_profiles = json.loads(subprocess.check_output([
                sys.executable, "-c",
                "import json; from package_probe import package_files, runtime_import_closure, runtime_root; "
                "runtime = runtime_import_closure({runtime_root}); "
                "print(json.dumps({str(objects): {name: str(path) for name, path in "
                "package_files(runtime, ['mat-objects'] if objects else []).items()} "
                "for objects in (False, True)}))",
            ], cwd=tool, text=True))

            def archive(suffix, *, source="expected", target=None, code=None, write=None,
                        runtime_write=None, extra=False, omit_app=None, include_object_apps=False,
                        mat_objects=False, version="v1.2.3", include_video=False, numpy=None, lock_override=None, executable=True,
                        runtime_version=None, interpreter=None, python_pin=None, altered_sdk=False,
                        launch_override=None, foreign_asset=False):
                name = output / f"LabKit-Python-v1.2.3{suffix}.zip"
                license_text = suffix.encode()
                expected_python = "3.13.18" if mat_objects else "3.14.4"
                default_pin = expected_python if mat_objects else (tool / "target/.python-version").read_text().strip()
                pin_data = f"{python_pin or default_pin}\n".encode()
                native_entrypoint = ("runtime/python.exe" if target == "windows-x64"
                                     else f"runtime/bin/python{expected_python.rsplit('.', 1)[0]}")
                interpreter = interpreter or native_entrypoint
                actual_lock = lock_data if lock_override is None else lock_override
                groups = ["mat-objects"] if mat_objects else []
                dependencies = locked_profiles[str(mat_objects)].copy()
                if numpy is not None:
                    dependencies["numpy"] = numpy
                files = {member: Path(path).read_bytes()
                         for member, path in static_profiles[str(mat_objects)].items()}
                files.update({"LICENSES/example.txt": license_text, "uv.lock": actual_lock,
                              ".python-version": pin_data})
                if mat_objects:
                    for script in ("launch.sh", "launch.ps1"):
                        files[script] = files[script].replace(
                            b"uv run --locked", b"uv run --locked --python 3.13.18 --no-build --group mat-objects",
                        )
                    files["launch.sh"] = files["launch.sh"].replace(b"runtime/bin/python3.14", b"runtime/bin/python3.13")
                if launch_override is not None:
                    files["launch.sh"] = launch_override
                if foreign_asset:
                    files["assets/cic/assets/release-fixture-absent.txt"] = b"foreign App asset"
                if code is not None:
                    files["launcher.py"] = code
                manifest = {"schema": 1, "sourceCommit": source, "releaseVersion": version,
                            "apps": {app: value for app, value in apps.items() if app != omit_app},
                            "dependencies": dependencies}
                if include_object_apps:
                    manifest["apps"].update({path.rsplit("/", 1)[1]: app_fixture(path, groups)
                                             for suite, path, _ in suites if suite == "mat-objects"})
                if altered_sdk:
                    manifest["apps"]["cic"] = {
                        **apps["cic"], "sdkSourceSha256": {"+labkit/+app/version.m": "0" * 64},
                    }
                if include_video:
                    manifest["apps"]["video_marker"] = {}
                for details in manifest["apps"].values():
                    if details:
                        files[details["declaration"]] = b"{}"
                        files[details["module"] + ".py"] = b"ENTRIES = {}"
                manifest["payloadSha256"] = {member: sha256(data).hexdigest() for member, data in files.items()}
                runtime = suffix.encode()
                if target:
                    manifest["embeddedRuntime"] = {"target": target, "entrypoint": interpreter,
                                                   "python": runtime_version or expected_python,
                                                   "payloadSha256": {interpreter: sha256(runtime).hexdigest()}}
                prefix = "LabKit Python/"
                with ZipFile(name, "w") as bundle:
                    bundle.writestr(prefix + "manifest.json", json.dumps(manifest))
                    if write is not None:
                        files["launcher.py"] = write
                    for member, data in files.items():
                        bundle.writestr(prefix + member, data)
                    if target:
                        runtime_info = ZipInfo(prefix + interpreter)
                        runtime_info.create_system = 3
                        runtime_info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
                        bundle.writestr(runtime_info, runtime if runtime_write is None else runtime_write)
                    if extra:
                        bundle.writestr(prefix + "undeclared.txt", b"unlisted")

            archive("")
            archive("-macOS-arm64", target="macos-arm64")
            archive("-Linux-x64", target="linux-x64")
            archive("-Windows-x64", target="windows-x64", executable=False)
            subprocess_options = {"cwd": folder, "capture_output": True,
                                  "env": {**os.environ, "RELEASE_TAG": "v1.2.3", "RELEASE_SHA": "expected",
                                          "RUNNER_TEMP": folder}}
            command = verify["run"].strip().replace(
                "tools/python-packaging/verify_release.py",
                f'"{ROOT / "tools/python-packaging/verify_release.py"}"',
            )
            for edited, expected_code in (
                ({}, 0),
                ({"source": "different"}, 1),
                ({"version": "v1.2.4"}, 1),
                ({"target": "linux-x64"}, 1),
                ({"executable": False}, 1),
                ({"runtime_version": "3.14.5"}, 1),
                ({"interpreter": "runtime/bin/python"}, 1),
                ({"python_pin": "3.14.5"}, 1),
                ({"code": b"different-payload"}, 1),
                ({"numpy": "2.4.3"}, 1),
                ({"write": b"tampered executable"}, 1),
                ({"runtime_write": b"tampered runtime"}, 1),
                ({"extra": True}, 1),
                ({"omit_app": "image_match"}, 1),
                ({"include_object_apps": True}, 1),
                ({"include_video": True}, 1),
            ):
                with self.subTest(edited=edited):
                    archive("-Linux-arm64", **({"target": "linux-arm64"} | edited))
                    result = subprocess.run(["bash", "-e", "-c", command], **subprocess_options)
                    self.assertEqual(result.returncode == 0, expected_code == 0, result.stderr)
                    published = (Path(folder) / "labkit-python-release-assets.txt").read_text().splitlines()
                    if expected_code == 0:
                        self.assertEqual(set(published), {
                            f"artifacts/python-release/{path.name}" for path in output.glob("*.zip")
                        })
                    else:
                        self.assertEqual(published, [])

            archive("-Linux-arm64", target="linux-arm64")
            (output / "LabKit-Python-v1.2.3-Linux-x64.zip").unlink()
            missing_runtime = subprocess.run(["bash", "-e", "-c", command], **subprocess_options)
            self.assertNotEqual(missing_runtime.returncode, 0)
            self.assertIn(b"LabKit-Python-v1.2.3-Linux-x64.zip", missing_runtime.stderr)

            for edited, diagnostic in (
                ({"numpy": "2.4.3"}, "Release dependencies differ from the source lock"),
                ({"lock_override": b"foreign lockfile"}, "Archived uv.lock differs from the release source"),
                ({"altered_sdk": True}, "cic: Invalid payload fingerprint: +labkit/+app/version.m"),
                ({"code": b"foreign launcher"}, "Archived launcher.py differs from the release source"),
                ({"launch_override": b"foreign launch script"}, "Archived launch.sh differs from the release source"),
                ({"foreign_asset": True}, "Missing or linked release App asset: assets/cic/assets/release-fixture-absent.txt"),
            ):
                for suffix, runtime in (("", None), ("-macOS-arm64", "macos-arm64"),
                                        ("-Linux-arm64", "linux-arm64"), ("-Linux-x64", "linux-x64"),
                                        ("-Windows-x64", "windows-x64")):
                    archive(suffix, target=runtime, **edited)
                result = subprocess.run(["bash", "-e", "-c", command], **subprocess_options)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stderr.decode())

            archive("", include_object_apps=True, mat_objects=True)
            archive("-macOS-arm64", target="macos-arm64", include_object_apps=True, mat_objects=True)
            archive("-Linux-x64", target="linux-x64", include_object_apps=True, mat_objects=True)
            archive("-Windows-x64", target="windows-x64", include_object_apps=True, mat_objects=True)
            for include_object_apps, mat_objects in ((True, True), (False, True), (True, False)):
                with self.subTest(mat_objects=mat_objects, include_object_apps=include_object_apps):
                    archive("-Linux-arm64", target="linux-arm64", include_object_apps=include_object_apps,
                            mat_objects=mat_objects)
                    result = subprocess.run(["bash", "-e", "-c", command + " --mat-objects"],
                                            **subprocess_options)
                    self.assertEqual(result.returncode == 0, include_object_apps and mat_objects, result.stderr)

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

    def test_pr_scope_combines_all_changed_paths(self):
        from pr_scope import validation_scope

        source = "apps/electrochem/csc/+csc/definition.m"
        guide = "docs/use/apps/electrochemistry/csc/README.md"
        for paths, expected in (
            ([], "full"), (["AGENTS.md"], "policy"), ([guide, "AGENTS.md"], "docs"),
            (["README.md"], "docs"), (["docs/AGENTS.md"], "docs"),
            ([guide, source], "apps"), ([source, guide], "apps"),
            ([source, "+labkit/shared.m"], "full"),
            (["apps/electrochem/csc/deleted.m", source], "full"),
            ([".github/workflows/ci.yml"], "full"),
        ):
            with self.subTest(paths=paths):
                self.assertEqual(validation_scope(paths), expected)

    def test_python_packaging_selection(self):
        from pr_scope import needs_python_packaging, validation_scope

        for path, expected in (
            ("apps/electrochem/chrono_overlay/+chrono_overlay/definition.m", True),
            ("apps/electrochem/csc/+csc/definition.m", True),
            ("apps/electrochem/cic/+cic/definition.m", True),
            ("apps/electrochem/vt_resistance/+vt_resistance/definition.m", True),
            ("apps/dic/dic_postprocess/+dic_postprocess/definition.m", True),
            ("apps/wearable/emg_review/+emg_review/+analysisRun/drawSpectrum.m", True),
            ("apps/dic/dic_preprocess/+dic_preprocess/definition.m", True),
            ("apps/image_measurement/roi_analyzer/+roi_analyzer/definition.m", True),
            ("apps/image_measurement/video_marker/+video_marker/definition.m", True),
            ("apps/gait/gait_analysis/+gait_analysis/definition.m", True),
            ("apps/electrochem/eis/+eis/definition.m", True),
            ("apps/neurophysiology/rhs_preview/+rhs_preview/definition.m", True),
            ("apps/neurophysiology/response_review_stats/+response_review_stats/definition.m", True),
            ("tools/python-packaging/declaration_plan.py", True),
            ("+labkit/+app/Definition.m", True),
            ("docs/develop/testing.md", False),
        ):
            with self.subTest(path=path):
                paths = [path]
                self.assertEqual(needs_python_packaging(paths, validation_scope(paths)), expected)

    def test_python_packaging_checks_source_and_embedded_targets(self):
        reusable = "./.github/workflows/python-packaging.yml"
        required_job = workflow("ci")["jobs"]["python-packaging"]
        self.assertEqual(required_job["uses"], reusable)
        self.assertEqual(required_job["needs"], "policy")
        self.assertIn("needs.policy.outputs.python-packaging", required_job["if"])
        feedback = workflow("development-feedback")
        self.assertFalse(feedback[True]["workflow_dispatch"]["inputs"]["python_packaging"]["default"])
        self.assertEqual(feedback["jobs"]["python-packaging"]["uses"], reusable)
        self.assertEqual(feedback["jobs"]["python-packaging"]["if"],
                         "github.event_name == 'workflow_dispatch' && inputs.python_packaging")
        self.assertEqual(feedback["jobs"]["focused-feedback"]["if"],
                         "github.event_name != 'workflow_dispatch' || !inputs.python_packaging")
        spec = workflow("python-packaging")
        self.assertIn("workflow_call", spec[True])
        job = spec["jobs"]["python-packaging"]
        self.assertEqual(job["runs-on"], "${{ matrix.runner }}")
        self.assertEqual({item["runner"]: item.get("target") for item in job["strategy"]["matrix"]["include"]},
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
        self.assertIn("--verified --mat-objects", preflight["run"])
        self.assertNotIn("if", preflight)
        self.assertLess(steps.index(preflight), steps.index(smoke))
        embedded = next(step for step in steps if "coverage/smoke_runtime_bundle.sh" in step.get("run", ""))
        self.assertIn("--verified --with-runtime", embedded["run"])
        self.assertEqual(embedded["env"]["LABKIT_RUNTIME_TARGET"], "${{ matrix.target }}")
        self.assertLess(steps.index(smoke), steps.index(embedded))
        self.assertEqual(smoke["if"], "runner.os != 'Windows'")
        self.assertEqual(embedded["if"], "runner.os != 'Windows'")
        windows = next(step for step in steps if step.get("shell") == "pwsh")
        self.assertEqual(windows["if"], "runner.os == 'Windows'")
        windows_embedded = next(step for step in steps if "coverage/smoke_runtime_bundle.ps1" in step.get("run", ""))
        self.assertIn("--verified --with-runtime", windows_embedded["run"])
        self.assertEqual(windows_embedded["if"], "runner.os == 'Windows'")
        self.assertLess(steps.index(windows), steps.index(windows_embedded))
        windows_smoke = "./tools/python-packaging/coverage/smoke_source_bundle.ps1"
        self.assertEqual(windows["run"], windows_smoke)
        smoke_script = (ROOT / windows_smoke).read_text(encoding="utf-8")
        for check in ("launch.ps1", "--check", "--list", "unknown_app", "probe_chrono_import.py",
                      "verify_pulse_bundle.py", "workflow_apps.tsv", "mat-objects", "video-source"):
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
            commit("README.md")
            git("switch", "-c", "topic")
            app = "apps/example/sample/+sample/definition.m"
            commit(app)
            commit("docs/guide.md")
            git("switch", "main")
            commit("+labkit/shared.m")
            git("merge", "--no-ff", "topic", "-m", "merge fixture")
            for options, expected in (([], "apps"), (["--app-paths"], app),
                                      (["--python-packaging"], "false")):
                actual = subprocess.check_output([sys.executable, selector, *options], cwd=root, text=True)
                self.assertEqual(actual.strip(), expected)

    def test_platform_coverage_and_profile_dispatch_agree(self):
        jobs = workflow("ci")["jobs"]
        platform = jobs["platform-matrix"]
        self.assertEqual(platform["needs"], "policy")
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
        for job in spec["jobs"].values():
            for step in job.get("steps", []):
                if step.get("uses", "").startswith("matlab-actions/"):
                    self.assertEqual(step["if"], "steps.handoff.outputs.should_run == 'true'")

    def test_feedback_skips_matlab_only_for_governance_text(self):
        steps = workflow("development-feedback")["jobs"]["focused-feedback"]["steps"]
        handoff = next(step["run"] for step in steps if step.get("id") == "handoff")
        guidance = ("AGENTS.md\n"
                    "+labkit/AGENTS.override.md\n"
                    ".agents/skills/labkit-pr-integrator/agents/openai.yaml\n"
                    ".agents/skills/behavior-evals.json\n")
        cases = [
            ("push", guidance, "false"),
            ("push", guidance + "+labkit/+biosignal/readRecording.m\n", "true"),
            ("push", ".agents/skills/example/scripts/test_example.py\n", "true"),
            ("push", ".agents/skills/example/scripts/fixture.json\n", "true"),
            ("push", "", "true"),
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
