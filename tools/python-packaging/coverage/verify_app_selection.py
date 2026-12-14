"""Build by Launcher command from public and synthetic independent App roots."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from ast_probe import ParsedSources, TranslationError
from bundle_runtime import (
    PYTHON, RUNTIME_UV_VERSION, locked_distributions, locked_versions,
    runtime_entrypoint, runtime_uv_command,
)
from declaration_plan import source_plan
from link_matlab import FacadeLink, link
from matlab_source import SourceResolutionError, resolve_source
from package_labkit_app import build_package, check_public_sources, compile_payload, compile_selection, main
from verify_release import verify_compiled_payload

tool = Path(__file__).resolve().parents[1]
repository = tool.parents[1]
public = repository / "apps" / "electrochem" / "chrono_overlay"
environment = dict(os.environ)
environment.pop("LABKIT_PRIVATE_APP_ROOTS", None)


def build(*options, output, env=environment, valid=True):
    result = subprocess.run([sys.executable, str(tool / "package_labkit_app.py"), *options,
                             "--output-dir", str(output)], env=env, check=valid, capture_output=True,
                            text=True)
    if not valid:
        assert result.returncode == 2, result.stderr
    return result


ttest = source_plan(repository / "apps" / "statistics" / "ttest_wizard", "fixture")
controls = {node["Id"]: node["Configuration"] for node in ttest["nodes"]}
assert controls["testMethod"]["Choices"] == [
    "Independent t-test - Welch", "Independent t-test - equal variances", "Paired t-test",
]
assert controls["alternative"]["Choices"] == [
    "Different (two-sided)", "A greater than B", "A less than B",
]
assert controls["alpha"]["Limits"] == [sys.float_info.epsilon, 1 - sys.float_info.epsilon]

studio = repository / "apps" / "labkit_core" / "figure_studio"
studio_manifest, _, _, _ = compile_selection([studio], mat_objects=True)
assert studio_manifest["apps"]["figure_studio"]["displayName"] == "Figure Studio"

python_request = "cpython-3.13.18-macos-aarch64-none"
catalog = subprocess.CompletedProcess([], 0, json.dumps([{"key": python_request}]), "")
obsolete_catalog = subprocess.CompletedProcess([], 0, "[]", "")
with patch("bundle_runtime.subprocess.run", return_value=catalog) as catalog_call:
    assert runtime_uv_command("system uv", python_request) == ["system uv"]
    catalog_call.assert_called_once()
with patch("bundle_runtime.subprocess.run", side_effect=[obsolete_catalog, catalog]) as catalog_call:
    command = runtime_uv_command("system uv", python_request)
    assert command == ["system uv", "tool", "run", "--from", f"uv=={RUNTIME_UV_VERSION}", "uv"]
    assert catalog_call.call_args.args[0][:len(command)] == command
    assert python_request in catalog_call.call_args.args[0]
offline = subprocess.CompletedProcess([], 1, "", "Synthetic offline error")
with patch("bundle_runtime.subprocess.run", side_effect=[obsolete_catalog, offline]):
    try:
        runtime_uv_command("system uv", python_request)
    except ValueError as error:
        assert python_request in str(error) and offline.stderr in str(error)
    else:
        raise AssertionError("An unavailable embedded interpreter passed toolchain discovery")

with patch("bundle_runtime.distribution", return_value=SimpleNamespace(version="0.0.0")):
    try:
        locked_distributions(locked_versions(tool / "target", ()))
    except ValueError as error:
        assert "Builder has numpy==0.0.0; target uv.lock requires" in str(error)
    else:
        raise AssertionError("Accepted a builder distribution outside the target lock")

with TemporaryDirectory(prefix="LabKit App selection ") as folder:
    root = Path(folder)
    helper = root / "+MixedCase" / "helper.m"
    helper.parent.mkdir()
    helper.write_text("function helper()\nend\n", encoding="utf-8")
    requested = root / "+mixedcase" / "helper.m"
    is_file = Path.is_file
    with patch.object(Path, "is_file", lambda path: path != requested and is_file(path)):
        try:
            resolve_source("mixedcase.helper", [root])
        except SourceResolutionError as error:
            assert error.code == "source-case-mismatch" and error.symbol == "mixedcase.helper"
        else:
            raise AssertionError("Expected a source-case diagnostic for a misspelt package")
    assert resolve_source("mixedcase.absent", [root]) is None

    sdk = (root / "fixture SDK").resolve()
    facade = sdk / "+labkit" / "+fixture_library"
    facade.mkdir(parents=True)
    (facade / "version.m").write_text(
        'function info = version()\n'
        'info = labkit.contract.versionInfo("fixture_library", "1.0.0", ">=1 <2", "stable", "Fixture");\n'
        'end\n', encoding="utf-8",
    )
    facade_source = facade / "doubleValue.m"
    facade_source.write_text("function out = doubleValue(value)\nout = 2*value;\nend\n", encoding="utf-8")
    (root / "fixtureLibraryCaller.m").write_text(
        "function out = fixtureLibraryCaller()\nout = labkit.fixture_library.doubleValue(3);\nend\n",
        encoding="utf-8",
    )
    linked_sources = set()
    with patch("link_matlab.SDK_ROOT", sdk):
        code, _ = link(["fixtureLibraryCaller"], [root], source_files=linked_sources)
    scope = {}
    exec(code, scope)
    assert scope["ENTRIES"]["fixtureLibraryCaller"]() == 6
    assert facade_source in linked_sources

    source = root / "snapshotProbe.m"
    original_bytes = b"function out = snapshotProbe()\r\nout = 1;\r\nend\r\n"
    source.write_bytes(original_bytes)
    parsed = ParsedSources()
    first_parse = parsed.functions(source)
    revised_bytes = original_bytes.replace(b"out = 1", b"out = 2")
    source.write_bytes(revised_bytes)
    assert parsed.functions(source) is first_parse
    assert parsed.digest(source) == sha256(original_bytes).hexdigest()
    assert ParsedSources().digest(source) == sha256(revised_bytes).hexdigest()

    with patch.dict("link_matlab.LINKS", {"labkit.app.source.paths": FacadeLink("missing_fixture_adapter", 1)}):
        try:
            compile_selection([public])
        except ValueError as error:
            assert "createSession.m:" in str(error) and "missing Python target _m_sdk.missing_fixture_adapter" in str(error)
        else:
            raise AssertionError("Accepted a missing runtime target")

    for facade, expected in (
        (FacadeLink("source_paths", 1, modules=("missing_fixture_runtime.py",)),
         "Missing Python package files: missing_fixture_runtime.py"),
        (FacadeLink("source_paths", 1, groups=("missing_fixture_group",)),
         "Target uv.lock is missing dependency group missing_fixture_group"),
    ):
        with patch.dict("link_matlab.LINKS", {"labkit.app.source.paths": facade}):
            try:
                compile_selection([public])
            except ValueError as error:
                assert str(error) == expected, error
            else:
                raise AssertionError("Accepted an incomplete fixture runtime")

    is_file = Path.is_file
    with patch.object(Path, "is_file", lambda path: path != repository / "LICENSE" and is_file(path)):
        for operation in (compile_selection, build_package):
            try:
                operation([public])
            except ValueError as error:
                assert str(error) == "Missing Python package files: LICENSE", error
            else:
                raise AssertionError("Accepted a package with missing LabKit license input")

    with patch("bundle_runtime.distribution", side_effect=AssertionError("Source checking inspected installed packages")):
        checked_manifest, modules, _, _ = compile_selection([public])
        assert "file_stream_runtime.py" not in modules
        assert checked_manifest["dependencies"] == locked_versions(tool / "target", ())

    with patch("bundle_runtime.platform.system", return_value="Windows"), patch(
            "bundle_runtime.platform.machine", return_value="AMD64"):
        embedded_manifest, _, _, _ = compile_selection([public], with_runtime=True)
        assert embedded_manifest["embeddedRuntime"] == {
            "target": "windows-x64", "python": PYTHON, "entrypoint": "app/runtime/python.exe",
        }

    with patch("bundle_runtime.platform.system", return_value="Darwin"), patch(
            "bundle_runtime.platform.machine", return_value="arm64"):
        embedded_manifest, _, _, _ = compile_selection([public], with_runtime=True)
        assert embedded_manifest["embeddedRuntime"] == {
            "target": "macos-arm64", "python": PYTHON, "entrypoint": "app/runtime/bin/python3.14",
        }

    with patch("bundle_runtime.platform.system", return_value="Linux"), patch(
            "bundle_runtime.platform.machine", return_value="x86_64"):
        embedded_manifest, _, _, _ = compile_selection([public], with_runtime=True)
        assert embedded_manifest["embeddedRuntime"] == {
            "target": "linux-x64", "python": PYTHON, "entrypoint": "app/runtime/bin/python3.14",
        }

    _, runtime, _, _ = compile_selection([repository / "apps/image_measurement/image_match"])
    assert "matlab_numeric.py" in runtime
    assert {"chrono.py", "dta_link.py", "dta_tables.py", "graphics_export.py"}.isdisjoint(runtime)
    _, runtime, _, _ = compile_selection([repository / "apps/electrochem/cic"])
    assert {"chrono.py", "dta_link.py", "dta_tables.py"} <= runtime
    assert "file_paths_runtime.py" not in runtime
    ecg = repository / "apps/wearable/ecg_print"
    ecg_manifest, _, ecg_entries, ecg_groups = compile_selection([ecg], mat_objects=True)
    assert "mat-objects" in ecg_groups
    ecg_plan = json.loads(ecg_entries[ecg_manifest["apps"]["ecg_print"]["declaration"]])
    ecg_nodes = {node["Id"] for node in ecg_plan["nodes"]}
    assert "exportRegionFile" in ecg_nodes and "exportRegionWorkspace" in ecg_nodes

    independent = root / "Independent checkout"
    app = independent / "apps" / "electrochem" / "selection"
    shutil.copytree(public, app)
    command = "labkit_SelectionFixture_app"
    entrypoint = app / "labkit_ChronoOverlay_app.m"
    entrypoint.write_text(entrypoint.read_text().replace("labkit_ChronoOverlay_app", command),
                          encoding="utf-8")
    entrypoint.rename(app / f"{command}.m")
    definition = app / "+chrono_overlay" / "definition.m"
    definition.write_text(definition.read_text().replace("labkit_ChronoOverlay_app", command)
                          .replace('AppId="chrono_overlay"', 'AppId="selection_fixture"')
                          .replace('DisplayName="Chrono Overlay"', 'DisplayName=fixtureLabel()')
                          .replace("if isempty(initialInput)",
                                   'if isempty(initialInput) && fixtureLabel() == "Chrono Overlay"'),
                          encoding="utf-8")
    asset = definition.parent / "assets" / "calibration.txt"
    asset.parent.mkdir()
    asset.write_text("synthetic calibration v1", encoding="utf-8")
    (asset.parent / "unused.txt").write_text("synthetic scratch", encoding="utf-8")
    definition.write_text(definition.read_text().replace(
        '"session", chrono_overlay.createSession(project, context));',
        '"session", chrono_overlay.createSession(project, context));\n'
        'metadata = chrono_overlay.definition();\n'
        'state.session.fixtureVersion = metadata.AppVersion;\n'
        'state.session.fixtureCalibration = fileread(fullfile(fileparts(mfilename("fullpath")), '
        '"assets", "calibration.txt"));'), encoding="utf-8")
    asset_member = f"app/apps/selection_fixture/assets/{asset.relative_to(app).as_posix()}"
    private_helpers = definition.parent / "private"
    private_helpers.mkdir()
    label_helper = private_helpers / "fixtureLabel.m"
    label_source = 'function label = fixtureLabel()\nlabel = "Chrono Overlay";\nend\n'
    label_helper.write_text(label_source, encoding="utf-8")
    public_command = "labkit_CIC_app"
    source_check = [sys.executable, str(tool / "package_labkit_app.py"), "--check-source",
                    "--app", public_command, "--app", command, "--private-root", str(independent)]
    files_before = set(root.rglob("*"))
    checked = subprocess.run(source_check, cwd=root, env=environment, check=True,
                             capture_output=True, text=True)
    assert set(root.rglob("*")) == files_before
    assert set(json.loads(checked.stdout)) == {"cic", "selection_fixture"}
    layout = definition.parent / "+workbench" / "buildLayout.m"
    invalid_declarations = (
        (definition, "app = labkit.app.Definition( ...",
         "app = labkit.app.Definition(UnsupportedFixtureOption=true, ...",
         "invalid-definition-options", "labkit.app.Definition"),
        (definition, 'AppVersion="1.9.0", ...', 'AppVersion="01.9.0", ...',
         "invalid-definition-options", "AppVersion"),
        (definition, 'Title="Gamry Multi-DTA Plot Export GUI", ...\n', '',
         "invalid-definition-options", "Title"),
        (definition, 'DisplayName=fixtureLabel()', 'DisplayName=""',
         "invalid-definition-options", "DisplayName"),
        (definition, 'Updated="2026-11-25"', 'Updated="2025-02-29"',
         "invalid-definition-options", "Updated"),
        (layout, 'files = labkit.app.layout.fileList("files", ...',
         'files = labkit.app.layout.fileList("files", UnsupportedFixtureOption=true, ...',
         "invalid-layout-options", "labkit.app.layout.fileList"),
        (layout, 'Title="Overlay Plots", Layout="stack", ...',
         'Interactions={labkit.app.interaction.rectangle("fixture", @chrono_overlay.overlayPlot.draw, Axis="absent")}, ...\n'
         '            Title="Overlay Plots", Layout="stack", ...',
         "invalid-interaction-options", "labkit.app.interaction.rectangle"),
    )
    for path, original_call, invalid_call, expected_code, expected_symbol in invalid_declarations:
        original_source = path.read_text(encoding="utf-8")
        locator = "app = labkit.app.Definition(" if path == definition else original_call
        line, = (number for number, text in enumerate(original_source.splitlines(), 1) if locator in text)
        path.write_text(original_source.replace(original_call, invalid_call), encoding="utf-8")
        try:
            result = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                    capture_output=True, text=True)
            assert result.returncode == 1, result.stderr
            records = {row["app"]: row for row in map(json.loads, result.stdout.splitlines())}
            assert records[public_command]["status"] == "pass"
            diagnostic = records[command]
            assert (diagnostic["phase"], diagnostic["code"], diagnostic["symbol"],
                    diagnostic["location"]) == (
                "declaration", expected_code, expected_symbol, f"{path.resolve()}:{line}"), diagnostic
        finally:
            path.write_text(original_source, encoding="utf-8")

    entry_source = (app / f"{command}.m").read_bytes()
    selected_entry = app / f"{command}.m"
    selected_entry.write_bytes(entry_source.replace(command.encode(), b"wrongEntry", 1))
    malformed_entry = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert malformed_entry.returncode == 2 and f"{command}.m:1: declaration:" in malformed_entry.stderr
    per_app = subprocess.run([*source_check, "--each", "--app", "labkit_missing_fixture_app"],
                             cwd=root, env=environment, capture_output=True, text=True)
    records = {row["app"]: row for row in map(json.loads, per_app.stdout.splitlines())}
    assert per_app.returncode == 1
    assert records[public_command]["status"] == "pass"
    assert records[command]["status"] == "fail" and "primary function" in records[command]["diagnostic"]
    assert records[command]["phase"] == "declaration"
    assert records[command]["code"] == "invalid-app-entrypoint" and records[command]["symbol"] == command
    assert records[command]["location"] == f"{selected_entry.resolve()}:1"
    assert records["labkit_missing_fixture_app"]["status"] == "fail"
    assert "No App entry point" in records["labkit_missing_fixture_app"]["diagnostic"]
    assert set(root.rglob("*")) == files_before
    assert f"primary function must match {command}" in malformed_entry.stderr
    selected_entry.write_bytes(entry_source.replace(b"[varargout", b"unlinkedStartup();\n[varargout", 1))
    try:
        source_plan(app, "fixture")
    except TranslationError as error:
        assert error.code == "invalid-app-entrypoint"
    else:
        raise AssertionError("A startup action was silently discarded")
    selected_entry.write_text("function [", encoding="utf-8")
    inventory = StringIO()
    with patch("package_labkit_app.app_candidates", return_value={command: {app}}), redirect_stdout(inventory):
        assert check_public_sources() == 1
    record = json.loads(inventory.getvalue())
    assert record["app"] == command and record["status"] == "fail"
    assert record["phase"] == "parse" and record["location"].endswith(f"{command}.m:1")
    assert record["diagnostic"].startswith(record["location"] + ": parse:")
    selected_entry.write_bytes(entry_source)
    definition_source = definition.read_text(encoding="utf-8")
    definition.write_text(definition_source.replace('AppId="selection_fixture",',
                                                    'AppId="selection_fixture", AppId="duplicate",'),
                          encoding="utf-8")
    rejected_options = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                      capture_output=True, text=True)
    assert rejected_options.returncode == 1, rejected_options.stderr
    records = {row["app"]: row for row in map(json.loads, rejected_options.stdout.splitlines())}
    rejected_option = records[command]
    assert (rejected_option["phase"], rejected_option["code"], rejected_option["symbol"]) == (
        "declaration", "duplicate-named-option", "AppId"), rejected_option
    assert rejected_option["location"].startswith(f"{definition.resolve()}:"), rejected_option
    missing_handle = "fixtureMissingStateFactory"
    definition.write_text(definition_source.replace("@createInitialState", "@" + missing_handle), encoding="utf-8")
    unlinked_handle = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                     capture_output=True, text=True)
    assert unlinked_handle.returncode == 1, unlinked_handle.stderr
    records = {row["app"]: row for row in map(json.loads, unlinked_handle.stdout.splitlines())}
    assert records[public_command]["status"] == "pass"
    record = records[command]
    assert record["status"] == "fail" and record["phase"] == "declaration"
    assert record["code"] == "unresolved-function-handle" and record["symbol"] == missing_handle
    line, = (number for number, text in enumerate(definition_source.splitlines(), 1)
             if "@createInitialState" in text)
    assert record["location"] == f"{definition.resolve()}:{line}", record
    definition.write_text(definition_source, encoding="utf-8")
    all_public = root / "all public build"
    with patch("package_labkit_app.app_candidates", return_value={command: {app}}) as discover:
        with redirect_stdout(StringIO()):
            assert main(["--all-public", "--output-dir", str(all_public)]) is None
    discover.assert_called_once_with(repository, (), public_only=True)
    all_public_zip, = all_public.glob("*.zip")
    with ZipFile(all_public_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        assert set(json.loads(bundle.read(manifest_name))["apps"]) == {"selection_fixture"}
    video = repository / "apps" / "image_measurement" / "video_marker"
    video_command = "labkit_VideoMarker_app"
    video_inventory = {video_command: {video}}
    with patch("package_labkit_app.app_candidates", return_value=video_inventory):
        source_inventory, runtime_inventory = StringIO(), StringIO()
        with redirect_stdout(source_inventory):
            assert main(["--check-source", "--all-public"]) == 0
        with redirect_stdout(runtime_inventory):
            assert main(["--check-source", "--all-public", "--with-runtime"]) == 1
    assert json.loads(source_inventory.getvalue())["status"] == "pass"
    runtime_record = json.loads(runtime_inventory.getvalue())
    assert runtime_record["app"] == video_command and runtime_record["status"] == "fail"
    assert "uv-managed source form" in runtime_record["diagnostic"]
    explicit = subprocess.run([sys.executable, str(tool / "package_labkit_app.py"), "--check-source", "--each",
                               "--app-root", str(app)], cwd=root, env=environment, check=True,
                              capture_output=True, text=True)
    explicit_record = json.loads(explicit.stdout)
    assert explicit_record["status"] == "pass" and explicit_record["sourceRoot"] == str(app)
    incomplete = root / "Missing Definition"
    incomplete.mkdir()
    (incomplete / f"{command}.m").write_bytes(entry_source)
    # A directory with a MATLAB-looking name is not an entrypoint or Definition.
    (incomplete / "labkit_Directory_app.m").mkdir()
    (incomplete / "+fixture" / "definition.m").mkdir(parents=True)
    rejected_root = subprocess.run(
        [sys.executable, str(tool / "package_labkit_app.py"), "--check-source", "--each",
         "--app-root", str(app), "--app-root", str(incomplete)],
        cwd=root, env=environment, capture_output=True, text=True)
    assert rejected_root.returncode == 1, rejected_root.stderr
    valid_root, bad_root = map(json.loads, rejected_root.stdout.splitlines())
    assert valid_root["status"] == "pass"
    assert (bad_root["phase"], bad_root["code"], bad_root["location"]) == (
        "declaration", "app-source-root", str(incomplete.resolve()))
    assert "found 1 and 0" in bad_root["diagnostic"]
    first = root / "first"
    build("--app", public_command, "--app", command, "--private-root", str(independent), output=first)
    first_zip, = first.glob("*.zip")
    with ZipFile(first_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        manifest = bundle.read(manifest_name)
        decoded = json.loads(manifest)
        assert set(decoded["apps"]) == {"cic", "selection_fixture"}
        root_entries = {name.split("/")[1] for name in bundle.namelist()}
        assert root_entries == {"app", "manifest.json", "launcher.py", "launch.sh", "launch.command", "launch.cmd",
                                "launch.ps1", "README.md"}
        assert any(name.endswith("/file_paths_runtime.py") for name in bundle.namelist())
        expected, entries, _ = compile_payload([repository / "apps" / "electrochem" / "cic", app])
        verify_compiled_payload(decoded, expected, entries)
        payload = decoded["payloadSha256"]
        uv_files = {"app/.python-version", "app/pyproject.toml", "app/uv.lock"}
        assert uv_files <= payload.keys()
        assert decoded["schema"] == 2
        assert {"app/apps/cic/compiled.py", "app/apps/cic/declaration.json",
                "app/apps/selection_fixture/compiled.py", asset_member,
                "app/labkit/declared_runtime.py"} <= payload.keys()
        assert not any(name.startswith("app/") and name.endswith(".py") and name.count("/") == 1
                       for name in payload)
        embedded = dict(decoded, embeddedRuntime={}, payloadSha256={
            name: digest for name, digest in payload.items() if name not in uv_files})
        verify_compiled_payload(embedded, expected, entries)
        macos_runtime = dict(embedded, embeddedRuntime={"target": "macos-arm64"})
        verify_compiled_payload(dict(macos_runtime, payloadSha256=payload), expected, entries)
        try:
            verify_compiled_payload(macos_runtime, expected, entries)
        except ValueError as error:
            assert "differs from the release source" in str(error)
        else:
            raise AssertionError("Release verification accepted a macOS runtime without its fallback lock")
        try:
            verify_compiled_payload(dict(embedded, payloadSha256=payload), expected, entries)
        except ValueError as error:
            assert "Unexpected release payload" in str(error) and "uv.lock" in str(error)
        else:
            raise AssertionError("Release verification accepted the uv project in an embedded archive")
        for omitted in ("app/labkit/chrono.py", "app/labkit/dta_link.py", "app/labkit/matlab_reductions.py", decoded["apps"]["cic"]["declaration"]):
            assert omitted in payload
            missing = {name: digest for name, digest in payload.items() if name != omitted}
            try:
                verify_compiled_payload(dict(decoded, payloadSha256=missing), expected, entries)
            except ValueError as error:
                assert f"Archived {omitted} differs" in str(error)
            else:
                raise AssertionError(f"Release verification accepted missing {omitted}")
        assert json.loads(checked.stdout) == {app_id: item["functions"] for app_id, item in decoded["apps"].items()}
        assert decoded["apps"]["cic"]["displayName"] == "CIC"
        cic = decoded["apps"]["cic"]
        sources = dict(cic["sourceSha256"], **{next(iter(cic["sourceSha256"])): "0" * 64})
        changed_apps = dict(decoded["apps"], cic=dict(cic, sourceSha256=sources))
        try:
            verify_compiled_payload(dict(decoded, apps=changed_apps), expected, entries)
        except ValueError as error:
            assert "source fingerprints" in str(error)
        else:
            raise AssertionError("Release accepted an App fingerprint from different source bytes")
        assert decoded["apps"]["selection_fixture"]["displayName"] == "Chrono Overlay"
        assert decoded["apps"]["selection_fixture"]["sourceSha256"][label_helper.relative_to(app).as_posix()] == (
            sha256(label_helper.read_bytes()).hexdigest())
        assert decoded["apps"]["selection_fixture"]["sourceSha256"][selected_entry.name] == (
            sha256(entry_source).hexdigest())
        assert set(decoded["dependencies"]) == {"numpy", "PySide6-Essentials", "shiboken6"}
        assert not any(name.endswith(("/biosignal_link.py", "/matlab_numeric.py"))
                       for name in bundle.namelist())
        assert not any(name.endswith(("/workbook_runtime.py", "/mat_archive.py", "/image_files.py")) for name in bundle.namelist())
        assert str(independent).encode() not in manifest
        assert decoded["payloadSha256"][asset_member] == sha256(asset.read_bytes()).hexdigest()
        replaced = dict(payload, **{asset_member: sha256(b"substituted asset").hexdigest()})
        try:
            verify_compiled_payload(dict(decoded, payloadSha256=replaced), expected, entries)
        except ValueError as error:
            assert str(error) == f"Archived {asset_member} differs from the release source", error
        else:
            raise AssertionError("Release accepted an asset fingerprint from different source bytes")
        assert not any(name.endswith("/unused.txt") for name in bundle.namelist())
    extracted = root / "relocated package"
    with ZipFile(first_zip) as bundle:
        bundle.extractall(extracted)
    bundle_path, = extracted.iterdir()
    picker_probe = """
import runpy
import sys
from unittest.mock import patch
from PySide6.QtWidgets import QInputDialog
expected = sys.argv[1:]
sys.argv = ["launcher.py", "--prepared"]
with patch.object(QInputDialog, "getItem", return_value=("", False)) as picker:
    try:
        runpy.run_path("launcher.py", run_name="__main__")
    except SystemExit as result:
        assert result.code == 0
    else:
        raise AssertionError("Cancelling the picker should exit")
    assert picker.call_args.args[1:3] == ("LabKit Python", "App")
    assert picker.call_args.args[3] == expected
"""
    versions = decoded["apps"]
    subprocess.run(
        [sys.executable, "-c", picker_probe,
         f"Chrono Overlay · {versions['selection_fixture']['version']}", f"CIC · {versions['cic']['version']}"],
        cwd=bundle_path, check=True,
    )
    check = [sys.executable, str(bundle_path / "launcher.py"), "--check"]
    subprocess.run(check, cwd=root, check=True, capture_output=True)
    manifest_file = bundle_path / "manifest.json"
    version = [sys.executable, str(bundle_path / "launcher.py"), "--version"]
    for modified in (False, True):
        provenance = json.loads(manifest)
        provenance["sourceModified"] = modified
        manifest_file.write_text(json.dumps(provenance), encoding="utf-8")
        displayed = subprocess.check_output(version, cwd=root, text=True).strip()
        expected_version = provenance["sourceCommit"] + (" (modified checkout)" if modified else "")
        assert displayed == expected_version
    altered = json.loads(manifest)
    module = altered["apps"]["cic"]["module"]
    del altered["payloadSha256"][f"app/{module.replace('.', '/')}.py"]
    manifest_file.write_text(json.dumps(altered), encoding="utf-8")
    missing_module = subprocess.run(check, cwd=root, capture_output=True, text=True)
    assert missing_module.returncode == 2
    assert "Missing declaration or compiled module fingerprint for App cic" in missing_module.stderr
    altered = json.loads(manifest)
    altered["apps"]["cic"]["module"] = altered["apps"]["selection_fixture"]["module"]
    manifest_file.write_text(json.dumps(altered), encoding="utf-8")
    mismatched_module = subprocess.run(check, cwd=root, capture_output=True, text=True)
    assert mismatched_module.returncode == 2 and "Invalid launch metadata for App cic" in mismatched_module.stderr
    manifest_file.write_bytes(manifest)
    asset_probe = """
import importlib
import json
from pathlib import Path
import sys
bundle = Path(sys.argv[1])
sys.path[:0] = [str(bundle / "app"), str(bundle / "app" / "labkit")]
app_id = sys.argv[3] if len(sys.argv) > 3 else "selection_fixture"
manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
module = importlib.import_module(manifest["apps"][app_id]["module"])
session = module.ENTRIES["lifecycle.CreateState"](None, [])["session"]
assert session["fixtureCalibration"] == sys.argv[2]
assert session["fixtureVersion"] == manifest["apps"][app_id]["version"]
"""
    subprocess.run([sys.executable, "-c", asset_probe, str(bundle_path), asset.read_text()], cwd=root, check=True)
    compiled = bundle_path / "app" / "apps" / "selection_fixture" / "compiled.py"
    content = bytearray(compiled.read_bytes())
    content[-1] ^= 1
    compiled.write_bytes(content)
    failed = subprocess.run(check, cwd=root, capture_output=True, text=True)
    assert failed.returncode == 2 and "Invalid payload fingerprint: app/apps/selection_fixture/compiled.py" in failed.stderr
    launch_damaged = subprocess.run(
        [sys.executable, "-S", str(bundle_path / "launcher.py"), "--prepared", "selection_fixture"],
        cwd=root, capture_output=True, text=True,
    )
    assert launch_damaged.returncode == 2
    assert "Invalid payload fingerprint: app/apps/selection_fixture/compiled.py" in launch_damaged.stderr
    assert "usage:" not in launch_damaged.stderr
    second = root / "second"
    env = {**environment, "LABKIT_PRIVATE_APP_ROOTS": str(independent / "apps")}
    build("--app", public_command, "--app", command, output=second, env=env)
    second_zip, = second.glob("*.zip")
    assert first_zip.read_bytes() == second_zip.read_bytes()
    asset.write_text("synthetic calibration v2", encoding="utf-8")
    revised = root / "revised"
    build("--app", public_command, "--app", command, output=revised, env=env)
    revised_zip, = revised.glob("*.zip")
    with ZipFile(revised_zip) as bundle:
        prefix = bundle.namelist()[0].split("/", 1)[0]
        updated = json.loads(bundle.read(f"{prefix}/manifest.json"))
        assert updated["apps"] == decoded["apps"]
        assert {name for name, digest in updated["payloadSha256"].items()
                if digest != decoded["payloadSha256"][name]} == {asset_member}
        bundle.extractall(revised)
    expected, entries, _ = compile_payload([repository / "apps" / "electrochem" / "cic", app])
    verify_compiled_payload(updated, expected, entries)
    subprocess.run([sys.executable, "-c", asset_probe, str(revised / prefix), asset.read_text()], cwd=root, check=True)
    asset.unlink()
    missing_asset = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert missing_asset.returncode == 2 and "missing or linked App asset assets/calibration.txt" in missing_asset.stderr
    if os.name != "nt":
        outside_asset = root / "calibration.txt"
        outside_asset.write_text("external synthetic calibration", encoding="utf-8")
        asset.symlink_to(outside_asset)
        linked_asset = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
        assert linked_asset.returncode == 2 and "missing or linked App asset assets/calibration.txt" in linked_asset.stderr
        asset.unlink()
    asset.write_text("synthetic calibration v1", encoding="utf-8")
    asset_source = definition.read_text()
    definition.write_text(asset_source.replace('"calibration.txt"', '"NUL.txt"'), encoding="utf-8")
    reserved = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert reserved.returncode == 2 and "nonportable App asset path:" in reserved.stderr
    assert "assets/NUL.txt" in reserved.stderr and "definition.m:" in reserved.stderr
    alias = asset.with_name("Calibration.txt")
    if alias.exists():
        definition.write_text(asset_source.replace('"calibration.txt"', '"Calibration.txt"'), encoding="utf-8")
        mismatch = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
        assert mismatch.returncode == 2 and "assets/Calibration.txt" in mismatch.stderr
        assert "App asset path must match filesystem spelling" in mismatch.stderr
    calibration_line = next(line for line in asset_source.splitlines() if "state.session.fixtureCalibration" in line)
    definition.write_text(asset_source.replace(
        calibration_line, calibration_line + "\n" +
        calibration_line.replace("fixtureCalibration", "fixtureAlias").replace("calibration.txt", "Calibration.txt")),
        encoding="utf-8")
    distinct_alias = not alias.exists()
    if distinct_alias:
        alias.write_text("synthetic calibration alias", encoding="utf-8")
    try:
        collision = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
        assert collision.returncode == 2 and "App asset paths collide" in collision.stderr
        assert "calibration.txt" in collision.stderr and "Calibration.txt" in collision.stderr
    finally:
        if distinct_alias:
            alias.unlink()
        definition.write_text(asset_source, encoding="utf-8")

    request = root / "Package request.json"
    request_data = {"schema": 1, "target": "python", "apps": [
        {"command": public_command, "root": str(repository / "apps/electrochem/cic")},
        {"command": command, "root": str(app)},
    ]}
    request.write_text(json.dumps(request_data), encoding="utf-8")
    request_check = [sys.executable, str(tool / "package_labkit_app.py"), "--check-source", "--request", str(request)]
    files_before = set(root.rglob("*"))
    checked_request = subprocess.run(request_check, cwd=root, env=environment, check=True,
                                     capture_output=True, text=True)
    assert json.loads(checked_request.stdout) == json.loads(checked.stdout)
    assert set(root.rglob("*")) == files_before

    video_root = repository / "apps/image_measurement/video_marker"
    request.write_text(json.dumps({"schema": 1, "target": "python-runtime", "apps": [
        {"command": "labkit_VideoMarker_app", "root": str(video_root)},
    ]}), encoding="utf-8")
    unsupported_target = subprocess.run([*request_check, "--mat-objects"], cwd=root, env=environment,
                                        capture_output=True, text=True)
    assert unsupported_target.returncode == 2
    failure = build("--request", str(request), "--mat-objects", output=root / "unsupported runtime", valid=False)
    assert failure.stderr == unsupported_target.stderr
    assert "Video packages require the uv-managed source form" in failure.stderr
    assert set(root.rglob("*")) == files_before
    request.write_text(json.dumps({"schema": 1, "target": "python-runtime", "apps": [
        {"command": "labkit_VideoMarker_app", "root": str(video_root)},
        request_data["apps"][0],
    ]}), encoding="utf-8")
    preflight = subprocess.run([sys.executable, str(tool / "package_labkit_app.py"),
                                "--request", str(request), "--preflight", "--progress", "--auto-profile",
                                "--output-dir", str(root / "failed preflight")],
                               cwd=root, env=environment, capture_output=True, text=True)
    assert preflight.returncode == 1, preflight
    assert "Compatibility: video_marker — failed:" in preflight.stdout, preflight
    assert "Compatibility: cic — passed" in preflight.stdout, preflight
    assert "No archive was created" in preflight.stderr, preflight
    assert "Translating and linking selected" not in preflight.stdout
    assert set(root.rglob("*")) == files_before

    request.write_text(json.dumps(request_data), encoding="utf-8")
    third = root / "third"
    build_result = root / "Package result.json"
    preflight = subprocess.run([sys.executable, "-B", str(repository / "launcher.py"),
                                "--package-request", str(request), "--output-dir", str(third),
                                "--result-file", str(build_result)],
                               cwd=root, env=dict(environment, UV_NO_SYNC="1"),
                               check=True, capture_output=True, text=True)
    assert preflight.stdout.count(" — passed") == 2
    assert preflight.stdout.rindex(" — passed") < preflight.stdout.index("Translating and linking selected")
    requested_zip, = third.glob("*.zip")
    recorded_archive = Path(json.loads(build_result.read_text(encoding="utf-8"))["archive"])
    assert recorded_archive.resolve() == requested_zip.resolve()
    assert first_zip.read_bytes() == requested_zip.read_bytes()
    direct_zip, _ = build_package([repository / "apps/electrochem/cic", app],
                                  output_dir=root / "direct build")
    original_zip = direct_zip.read_bytes()
    assert original_zip == requested_zip.read_bytes()
    write_member = ZipFile.writestr

    def fail_candidate(self, member, *args, **options):
        if member.filename.endswith("/manifest.json"):
            raise OSError("fixture archive write failure")
        return write_member(self, member, *args, **options)

    with patch.object(ZipFile, "writestr", fail_candidate):
        try:
            build_package([repository / "apps/electrochem/cic", app],
                          output_dir=direct_zip.parent)
        except OSError as error:
            assert str(error) == "fixture archive write failure"
        else:
            raise AssertionError("The failed ZIP write must propagate to the caller")
    assert list(direct_zip.parent.iterdir()) == [direct_zip]
    assert direct_zip.read_bytes() == original_zip
    with ZipFile(direct_zip) as bundle:
        assert any(name.endswith("/file_stream_runtime.py") for name in bundle.namelist())
    def staged_runtime_with_finder_metadata(_project, staging, *, version, **_options):
        interpreter = staging / runtime_entrypoint(version, "macos-arm64")
        interpreter.parent.mkdir(parents=True)
        interpreter.write_bytes(b"Fixture interpreter")
        site = staging / "runtime" / "site-packages"
        site.mkdir()
        (site / ".DS_Store").write_bytes(b"Mutable Finder metadata")
        return staging / "runtime", site

    with (patch("package_labkit_app.runtime_target", return_value=("macos-arm64", "macos-aarch64-none")),
          patch("package_labkit_app.prepare_runtime", side_effect=staged_runtime_with_finder_metadata),
          patch("package_labkit_app.locked_distributions", return_value={})):
        runtime_zip, _ = build_package([repository / "apps/electrochem/cic"], with_runtime=True,
                                       output_dir=root / "runtime metadata fixture")
    with ZipFile(runtime_zip) as bundle:
        members = bundle.namelist()
        manifest_file, = (name for name in members if name.endswith("/manifest.json"))
        runtime = json.loads(bundle.read(manifest_file))["embeddedRuntime"]
        assert runtime["payloadSha256"] == {
            runtime["entrypoint"]: sha256(b"Fixture interpreter").hexdigest(),
        }
        assert not any(name.endswith("/.DS_Store") for name in members)

    error = build("--request", str(request), "--app", public_command, output=third, valid=False)
    assert "supplies both the App selection and target" in error.stderr
    request_data["apps"][1]["command"] = "labkit_MovedFixture_app"
    request.write_text(json.dumps(request_data), encoding="utf-8")
    error = build("--request", str(request), output=third, valid=False)
    assert "no longer matches the request" in error.stderr
    hidden = app / "private"
    hidden.mkdir()
    (hidden / "labkit_HiddenFixture_app.m").touch()
    error = build("--app", "labkit_HiddenFixture_app", output=first, env=env, valid=False)
    assert "No App entry point" in error.stderr
    catalog_command = [sys.executable, str(tool / "package_labkit_app.py"), "--list-apps"]
    listed = subprocess.run(catalog_command, env=env, check=True, capture_output=True, text=True)
    commands = listed.stdout.splitlines()
    assert commands == sorted(commands)
    assert {public_command, command} <= set(commands)
    assert "labkit_HiddenFixture_app" not in commands
    assert str(independent) not in listed.stdout
    duplicate = root / "duplicate" / "apps" / "other"
    duplicate.mkdir(parents=True)
    (duplicate / f"{command}.m").touch()
    private_options = ("--private-root", str(duplicate.parents[1]))
    listed = subprocess.run([*catalog_command, *private_options], env=env, check=True,
                            capture_output=True, text=True)
    assert f"{command}\tambiguous" in listed.stdout.splitlines()
    error = build("--app", command, *private_options, output=first, env=env, valid=False)
    assert "Multiple App entry points" in error.stderr
    if os.name != "nt":
        outside_helper = root / label_helper.name
        outside_helper.write_text(label_source, encoding="utf-8")
        label_helper.unlink()
        label_helper.symlink_to(outside_helper)
        escaped = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
        assert escaped.returncode == 2 and "resolves outside its owning folder" in escaped.stderr, escaped
        original_definition = definition.read_text(encoding="utf-8")
        for phase in ("declaration", "link"):
            if phase == "link":
                definition.write_text(original_definition.replace(
                    'DisplayName=fixtureLabel()', 'DisplayName="Chrono Overlay"'), encoding="utf-8")
            escaped_each = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                          capture_output=True, text=True)
            assert escaped_each.returncode == 1, escaped_each.stderr
            records = {row["app"]: row for row in map(json.loads, escaped_each.stdout.splitlines())}
            assert records[public_command]["status"] == "pass"
            record = records[command]
            assert (record["phase"], record["code"], record["symbol"]) == (
                phase, "source-outside-root", "fixtureLabel"), record
            fragment = "DisplayName=fixtureLabel()" if phase == "declaration" else "&& fixtureLabel()"
            line, = (number for number, text in enumerate(original_definition.splitlines(), 1)
                     if fragment in text)
            assert record["location"] == f"{definition.resolve()}:{line}", record
        definition.write_text(original_definition, encoding="utf-8")
        label_helper.unlink()
        label_helper.write_text(label_source, encoding="utf-8")
    original = definition.read_text()
    definition.write_text(original.replace("DisplayName=fixtureLabel()", "DisplayName=fixturelabel()"),
                          encoding="utf-8")
    spelling = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                              capture_output=True, text=True)
    assert spelling.returncode == 1, spelling.stderr
    records = {row["app"]: row for row in map(json.loads, spelling.stdout.splitlines())}
    assert records[public_command]["status"] == "pass"
    record = records[command]
    assert (record["status"], record["phase"], record["code"], record["symbol"]) == (
        "fail", "declaration", "source-case-mismatch", "fixturelabel"), record
    definition.write_text(original, encoding="utf-8")
    case_variant = label_helper.with_name("FIXTURELABEL.m")
    if not case_variant.exists():
        case_variant.write_text(label_source.replace("fixtureLabel", "FIXTURELABEL"), encoding="utf-8")
        collision = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                   capture_output=True, text=True)
        assert collision.returncode == 1, collision.stderr
        records = {row["app"]: row for row in map(json.loads, collision.stdout.splitlines())}
        assert (records[command]["phase"], records[command]["code"]) == (
            "declaration", "ambiguous-source-case"), records[command]
        case_variant.unlink()
    for name, version_range, diagnostic, code in (
        ("app", ">=999", "does not satisfy", "incompatible-facade"),
        ("fixture_unknown", ">=1", "unknown LabKit facade", "unknown-facade"),
        ("app", "not-a-range", "Invalid facade version constraint", "invalid-facade-range"),
        ("labkit.DTA", ">=1", "duplicate facade requirement: dta", None),
    ):
        definition.write_text(original.replace('"app", ">=3.7 <4"', f'"{name}", "{version_range}"'),
                              encoding="utf-8")
        rejected = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
        assert rejected.returncode == 2 and diagnostic in rejected.stderr and not rejected.stdout
        if code is not None:
            rejected_each = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                           capture_output=True, text=True)
            assert rejected_each.returncode == 1, rejected_each.stderr
            records = {row["app"]: row for row in map(json.loads, rejected_each.stdout.splitlines())}
            record = records[command]
            assert records[public_command]["status"] == "pass"
            assert (record["phase"], record["code"], record["symbol"]) == (
                "requirements", code, f"labkit.{name}")
            assert record["location"].startswith(f"{definition.resolve()}:"), record
    definition.write_text(original.replace('"app", ">=3.7 <4"', '" LABKIT.APP ", ">=3.7 <4"'), encoding="utf-8")
    normalized = subprocess.run(source_check, cwd=root, env=environment, check=True, capture_output=True, text=True)
    assert json.loads(normalized.stdout) == json.loads(checked.stdout)
    definition.write_text(original.replace("project = initialInput;", "project = missingHelper(initialInput);"),
                          encoding="utf-8")
    failed = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert failed.returncode == 2 and "unlinked call missingHelper" in failed.stderr, failed
    assert "definition.m:23: semantic:" in failed.stderr
    assert not failed.stdout
    link_checks = subprocess.run([*source_check, "--each"],
                                 cwd=root, env=environment, capture_output=True, text=True)
    assert link_checks.returncode == 1
    records = {row["app"]: row for row in map(json.loads, link_checks.stdout.splitlines())}
    assert records[public_command]["status"] == "pass"
    assert (records[command]["code"], records[command]["symbol"]) == ("unlinked-call", "missingHelper")
    definition.write_text(original.replace(
        "project = initialInput;", 'assignin("base","fixtureResult",42);\nproject = initialInput;'),
        encoding="utf-8")
    workspace_check = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                     capture_output=True, text=True)
    assert workspace_check.returncode == 1
    workspace = next(row for row in map(json.loads, workspace_check.stdout.splitlines()) if row["app"] == command)
    assert (workspace["code"], workspace["symbol"]) == ("matlab-workspace-required", "assignin")
    definition.write_text(original.replace("project = initialInput;", "project = @;"),
                          encoding="utf-8")
    malformed = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert malformed.returncode == 2 and "definition.m:23: parse:" in malformed.stderr, malformed
    assert "Traceback" not in malformed.stderr and not malformed.stdout
    definition.write_text(original.replace(
        "project = initialInput;", 'project = struct("message", "_m_mat.load_mat(");'),
        encoding="utf-8")
    large_selection = []
    large_ids = [f"selection_independent_long_named_fixture_{index:02d}" for index in range(8)]
    for app_id in large_ids:
        copy = root / app_id
        shutil.copytree(app, copy)
        (copy / definition.relative_to(app)).write_text(
            original.replace("selection_fixture", app_id), encoding="utf-8")
        large_selection.append(copy)
    large_zip, _ = build_package(large_selection, output_dir=root / "large selection")
    assert large_zip.name.startswith("LabKit-Python-APPS--8-")
    with ZipFile(large_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        assert set(json.loads(bundle.read(manifest_name))["apps"]) == set(large_ids)
    reversed_zip, _ = build_package(reversed(large_selection), output_dir=root / "reversed selection")
    assert reversed_zip.name == large_zip.name
    assert reversed_zip.read_bytes() == large_zip.read_bytes()
    literal_output = root / "runtime name in text"
    literal_zip, _ = build_package([app], output_dir=literal_output)
    with ZipFile(literal_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        compiled_name, = (name for name in bundle.namelist() if name.endswith("/apps/selection_fixture/compiled.py"))
        assert b"_m_mat.load_mat(" in bundle.read(compiled_name)
        assert json.loads(bundle.read(manifest_name))["apps"]["selection_fixture"]["dependencyGroups"] == []
    definition.write_text(original, encoding="utf-8")
    definition.write_text(definition.read_text().replace(
        "project = initialInput;", 'project = load(initialInput, "project");'),
        encoding="utf-8")
    mat_output = root / "with mat"
    build("--app-root", str(app), output=mat_output)
    mat_zip, = mat_output.glob("*.zip")
    with ZipFile(mat_zip) as bundle:
        prefix = bundle.namelist()[0].split("/", 1)[0] + "/"
        mat_manifest = json.loads(bundle.read(prefix + "manifest.json"))
        assert mat_manifest["dependencies"]["scipy"] == "1.17.1"
        assert mat_manifest["apps"]["selection_fixture"]["dependencyGroups"] == ["mat"]
        assert prefix + "app/LICENSES/scipy/LICENSE.txt" in bundle.namelist()
        assert prefix + "app/labkit/mat_archive.py" in bundle.namelist()
    nested_definition = original.replace("project = initialInput;", "project = readProject(initialInput);")
    nested_definition = nested_definition.replace(
        '\nend\n\nfunction state = refreshState',
        '\n'
        '    function data = readProject(path)\n'
        '        data = load(path, "project");\n'
        '    end\nend\n\nfunction state = refreshState',
    )
    definition.write_text(nested_definition, encoding="utf-8")
    nested_output = root / "with nested mat"
    build("--app-root", str(app), output=nested_output)
    nested_zip, = nested_output.glob("*.zip")
    with ZipFile(nested_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        nested_manifest = json.loads(bundle.read(manifest_name))
        assert nested_manifest["apps"]["selection_fixture"]["dependencyGroups"] == ["mat"]
    facade_definition = original.replace(
        "project = initialInput;", "project = labkit.image.fileDialogFilter();")
    definition.write_text(facade_definition, encoding="utf-8")
    missing_facade = subprocess.run([*source_check, "--each"], cwd=root, env=environment,
                                    capture_output=True, text=True)
    assert missing_facade.returncode == 1, missing_facade
    facade_failure, = (record for record in map(json.loads, missing_facade.stdout.splitlines())
                       if record["status"] == "fail")
    assert facade_failure["code"] == "undeclared-facade"
    assert facade_failure["symbol"] == "labkit.image.fileDialogFilter"
    assert facade_failure["location"].rsplit(":", 1)[0].endswith("definition.m")
    definition.write_text(facade_definition.replace(
        'labkit.contract.requirements(', 'labkit.contract.requirements("image", ">=1", '),
        encoding="utf-8")
    subprocess.run(source_check, cwd=root, env=environment, check=True, capture_output=True, text=True)
    definition.write_text(original.replace(
        "project = initialInput;", 'project = load(initialInput, "project");'), encoding="utf-8")
    layout = definition.parent / "+workbench" / "buildLayout.m"
    layout.write_text(layout.read_text().replace(
        'Filters=["*.DTA;*.dta", "Gamry DTA (*.DTA)", "*.*", "All files"]',
        'Filters=labkit.image.fileDialogFilter(IncludeAll=true)'), encoding="utf-8")
    rejected_filter = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert rejected_filter.returncode == 2 and not rejected_filter.stdout
    assert "buildLayout.m:" in rejected_filter.stderr
    assert "declaration: undeclared LabKit facade 'image'" in rejected_filter.stderr
    original = original.replace(
        'labkit.contract.requirements(', 'labkit.contract.requirements("image", ">=2 <3", ')
    definition.write_text(original.replace(
        "project = initialInput;", 'project = load(initialInput, "project");'), encoding="utf-8")
    filter_output = root / "with SDK filters"
    build("--app-root", str(app), output=filter_output)
    filter_zip, = filter_output.glob("*.zip")
    with ZipFile(filter_zip) as bundle:
        prefix = bundle.namelist()[0].split("/", 1)[0] + "/"
        app_manifest = json.loads(bundle.read(prefix + "manifest.json"))["apps"]["selection_fixture"]
        facade = "+labkit/+image/fileDialogFilter.m"
        plot_tools = "+labkit/+app/+internal/+native/private/applyAxesStyleCommand.m"
        facade_files = (facade, plot_tools, "+labkit/+app/version.m", "+labkit/+dta/version.m", "+labkit/+image/version.m")
        assert app_manifest["sdkSourceSha256"] == {
            name: sha256((repository / name).read_bytes()).hexdigest() for name in facade_files}
        declaration = json.loads(bundle.read(prefix + "app/apps/selection_fixture/declaration.json"))
        panel, = (node for node in declaration["nodes"] if node["Kind"] == "fileList")
        assert panel["Configuration"]["Filters"][1] == ["*.*", "All files (*.*)"]
    filter_layout = layout.read_text()
    layout.write_text(filter_layout.replace("IncludeAll=true", "include=true"), encoding="utf-8")
    abbreviated = source_plan(app, "fixture")
    abbreviated_panel, = (node for node in abbreviated["nodes"] if node["Kind"] == "fileList")
    assert abbreviated_panel["Configuration"]["Filters"] == panel["Configuration"]["Filters"]
    layout.write_text(filter_layout.replace("IncludeAll=true", 'IncludeAll="invalid"'), encoding="utf-8")
    rejected_filter = subprocess.run(source_check, cwd=root, env=environment, capture_output=True, text=True)
    assert rejected_filter.returncode == 2 and not rejected_filter.stdout
    assert "fileDialogFilter.m:" in rejected_filter.stderr
    assert "MATLAB:InputParser:ArgumentFailedValidation" in rejected_filter.stderr
    layout.write_text(filter_layout, encoding="utf-8")
    signal_definition = original.replace(
        "project = initialInput;", "project = labkit.biosignal.readRecording(initialInput);")
    definition.write_text(signal_definition.replace(
        'labkit.contract.requirements(', 'labkit.contract.requirements("biosignal", ">=3 <4", '),
        encoding="utf-8")
    signal_output = root / "with biosignal"
    build("--app-root", str(app), output=signal_output)
    signal_zip, = signal_output.glob("*.zip")
    with ZipFile(signal_zip) as bundle:
        prefix = bundle.namelist()[0].split("/", 1)[0] + "/"
        assert prefix + "app/labkit/biosignal_link.py" in bundle.namelist()
        assert json.loads(bundle.read(prefix + "manifest.json"))["dependencies"]["scipy"] == "1.17.1"
    collision_directory = root / "archive naming"
    definition.write_text(original, encoding="utf-8")
    single, _ = build_package([app], output_dir=collision_directory)
    single_payload = single.read_bytes()
    collision_sources = []
    for app_id in ("selection", "fixture"):
        copy = root / f"archive naming {app_id}"
        shutil.copytree(app, copy)
        (copy / definition.relative_to(app)).write_text(
            original.replace('AppId="selection_fixture"', f'AppId="{app_id}"'), encoding="utf-8")
        collision_sources.append(copy)
    combined, _ = build_package(collision_sources, output_dir=collision_directory)
    assert single != combined and single.read_bytes() == single_payload
    assert combined.name.startswith("LabKit-Python-APPS--2-")
    assert {path.name for path in collision_directory.iterdir()} == {single.name, combined.name}

    protected = (root / "protected builds").resolve()
    first_label, _ = build_package([app], output_dir=protected, bundle_label="CHECKPOINT", no_clobber=True)
    first_label_payload = first_label.read_bytes()
    error = build("--app-root", str(collision_sources[0]), "--bundle-label", "CHECKPOINT", "--no-clobber",
                  output=protected, valid=False)
    assert "Archive already exists" in error.stderr
    assert list(protected.iterdir()) == [first_label]
    assert first_label.read_bytes() == first_label_payload

    # Make another publisher claim the filename immediately before installation.
    actual_link = os.link
    concurrent = root / "concurrent publish"
    def publish_first(candidate, destination):
        destination.write_bytes(first_label_payload)
        return actual_link(candidate, destination)

    with patch("package_labkit_app.os.link", side_effect=publish_first):
        try:
            build_package(collision_sources, output_dir=concurrent, bundle_label="CHECKPOINT", no_clobber=True)
        except FileExistsError:
            pass
        else:
            raise AssertionError("A concurrent publication must preserve the winning archive")
    assert list(concurrent.iterdir()) == [concurrent / first_label.name]
    assert (concurrent / first_label.name).read_bytes() == first_label_payload

    ids = ("Facility.Pulse-v2", "facility.pulse-v2", "manifest")
    other = root / "other App source"
    definition.write_text(original.replace('AppId="selection_fixture"', f'AppId="{ids[0]}"'), encoding="utf-8")
    shutil.copytree(app, other)
    (other / definition.relative_to(app)).write_text(
        original.replace('AppId="selection_fixture"', f'AppId="{ids[1]}"'), encoding="utf-8")
    reserved = root / "reserved archive name App source"
    shutil.copytree(app, reserved)
    (reserved / definition.relative_to(app)).write_text(
        original.replace('AppId="selection_fixture"', f'AppId="{ids[2]}"'), encoding="utf-8")
    portable_zip, _ = build_package([app, other, reserved], output_dir=root / "encoded IDs")
    unpacked = root / "encoded Apps extracted"
    with ZipFile(portable_zip) as bundle:
        names = bundle.namelist()
        assert len(set(name.casefold() for name in names)) == len(names)
        prefix = names[0].split("/", 1)[0]
        manifest = json.loads(bundle.read(f"{prefix}/manifest.json"))
        assert set(manifest["apps"]) == set(ids)
        for app_id in ids:
            item = manifest["apps"][app_id]
            assert all(part.isidentifier() for part in item["module"].split("."))
            declaration = json.loads(bundle.read(f"{prefix}/{item['declaration']}"))
            assert declaration["definition"]["AppId"] == app_id
        bundle.extractall(unpacked)
    for app_id in ids:
        subprocess.run([sys.executable, "-c", asset_probe, str(unpacked / prefix), asset.read_text(), app_id],
                       cwd=root, check=True)
    launch = [sys.executable, str(unpacked / prefix / "launcher.py"), "--prepared"]
    subprocess.run([*launch, "--check"], cwd=root, check=True, capture_output=True)
    listed = subprocess.check_output([*launch, "--list"], cwd=root, text=True)
    assert tuple(line.split()[0] for line in listed.splitlines()) == ids

    shutil.copytree(public, independent / "apps" / "duplicate")
    error = build("--app", "labkit_ChronoOverlay_app", output=first, env=env, valid=False)
    assert "Multiple App entry points" in error.stderr
print("PASS Launcher requests, command selection, independent roots, direct builds and locked dependencies")
