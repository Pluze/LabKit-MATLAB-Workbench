"""Build a deterministic Python archive from selected LabKit MATLAB Apps."""
import argparse
import ast
from contextlib import ExitStack
from functools import cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from bundle_runtime import (
    MAT_OBJECTS_PYTHON, PYTHON, dependency_license_files, license_files, locked_distributions,
    locked_versions, prepare_runtime, runtime_entrypoint, runtime_target,
)
from target.bundle_manifest import (
    BUNDLE_SCHEMA, MANIFEST_NAME, PAYLOAD_FOLDER, RUNTIME_FOLDER, app_entrypoints, package_app_key,
)
from workflow_catalog import release_app_paths

folder = Path(__file__).resolve().parent
root = folder.parents[1]
runtime_root = "declared_runtime.py"
launcher_files = ("launcher.py", "launch.ps1", "launch.sh", "launch.command", "launch.cmd")
uv_project_files = (".python-version", "pyproject.toml", "uv.lock")


def app_candidates(repository, private_roots, *, public_only=False):
    """Discover source entry points without invoking an App."""
    from matlab_source import APP_ENTRYPOINT
    roots = [repository / "apps"]
    if not public_only:
        roots.append(repository / "private_apps" / "apps")
    for private_root in private_roots:
        roots.append(private_root if private_root.name == "apps" else private_root / "apps")
    candidates = {}
    for app_root in dict.fromkeys(path.resolve() for path in roots):
        for path, directories, filenames in os.walk(app_root):
            directories[:] = sorted(name for name in directories
                                    if name != "private" and not name.startswith((".", "+", "@")))
            directory = Path(path)
            for filename in filenames:
                if not APP_ENTRYPOINT.fullmatch(filename):
                    continue
                entry = directory / filename
                if entry.is_file() and entry.resolve().parent == directory:
                    candidates.setdefault(entry.stem, set()).add(directory)
    return candidates


def app_sources(commands, candidates):
    selected = []
    for command in dict.fromkeys(commands):
        matches = candidates.get(command, ())
        if not matches:
            raise ValueError(f"No App entry point for {command}")
        if len(matches) != 1:
            raise ValueError(f"Multiple App entry points for {command}; select an explicit --app-root")
        selected.append(next(iter(matches)))
    return selected


def load_package_request(path):
    """Read a Launcher request without interpreting executable text."""
    request = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(request, dict) or type(request.get("schema")) is not int
            or request["schema"] != 1):
        raise ValueError("Expected a version 1 Python package request")
    target, apps = request.get("target"), request.get("apps")
    if target not in ("python", "python-runtime") or not isinstance(apps, list) or not apps:
        raise ValueError("A package request needs a Python target and selected Apps")
    roots = []
    for app in apps:
        if not isinstance(app, dict):
            raise ValueError("Invalid App in package request")
        command, source = app.get("command"), app.get("root")
        if (not isinstance(command, str) or not re.fullmatch(r"labkit_[A-Za-z0-9_]+_app", command)
                or not isinstance(source, str) or not Path(source).is_absolute()):
            raise ValueError("A requested App needs a Launcher command and an absolute source root")
        folder = Path(source).resolve()
        entry = folder / f"{command}.m"
        if not entry.is_file() or entry.resolve().parent != folder:
            raise ValueError(f"App entry point no longer matches the request: {command}")
        roots.append(folder)
    if len(set(roots)) != len(roots):
        raise ValueError("Duplicate App source roots in package request")
    return roots, target == "python-runtime"


def source_commit():
    """Read LabKit provenance from its checkout or Git-generated source archive."""
    if (root / ".git").exists():
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    commit = (folder / "source-commit.txt").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise ValueError("Build from a LabKit Git checkout or a Git-generated LabKit source archive")
    return commit


def local_runtime_imports(name):
    """Read eager local imports. Function-local imports are selected by the linker."""
    source = folder / name
    if not source.is_file():
        return ()  # The package file check reports missing explicit roots.
    dependencies = set()
    for node in ast.parse(source.read_bytes(), filename=str(source)).body:
        if isinstance(node, ast.Import):
            imports = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            imports = [node.module]
        else:
            continue
        for module in imports:
            filename = f"{module}.py"
            if (folder / filename).is_file():
                dependencies.add(filename)
    return frozenset(dependencies)


def runtime_import_closure(roots, read_imports=local_runtime_imports):
    runtime = set()
    pending = set(roots)
    while pending:
        name = pending.pop()
        runtime.add(name)
        pending.update(set(read_imports(name)) - runtime)
    return runtime


def package_files(runtime, dependency_groups, *, runtime_platform=None):
    """Map archive members to the static inputs required by checks and builds."""
    files = {f"{RUNTIME_FOLDER}/{name}": folder / name for name in runtime}
    files["README.md"] = folder / "target" / "README.md"
    files[f"{RUNTIME_FOLDER}/bundle_manifest.py"] = folder / "target" / "bundle_manifest.py"
    files[f"{RUNTIME_FOLDER}/labkit-perspective.svg"] = root / "tools/docs/assets/labkit-perspective.svg"
    files.update({name: root / name for name in launcher_files})
    files["LICENSES/LabKit.txt"] = root / "LICENSE"
    if "turbo_colors.py" in runtime:
        files["LICENSES/Turbo-Apache-2.0.txt"] = folder / "licenses" / "Turbo-Apache-2.0.txt"
    if "nidmm" in dependency_groups:
        files["LICENSES/nidmm/MIT.txt"] = folder / "licenses" / "nidmm-MIT.txt"
    if "serial" in dependency_groups:
        files["LICENSES/pyserial/BSD-3-Clause.txt"] = folder / "licenses" / "pyserial-BSD-3-Clause.txt"
    if runtime_platform in (None, "macos-arm64"):
        files.update({name: folder / "target" / name for name in uv_project_files})
    root_members = {*launcher_files, "README.md"}
    return {name if name in root_members else f"{PAYLOAD_FOLDER}/{name}": path
            for name, path in files.items()}


def package_file_bytes(name, source, groups):
    """Read a static input and apply the selected Python launch profile."""
    data = source.read_bytes()
    object_reader = "mat-objects" in groups
    if name == f"{PAYLOAD_FOLDER}/.python-version" and object_reader:
        return f"{MAT_OBJECTS_PYTHON}\n".encode()
    if name == "launch.sh" and object_reader:
        data = data.replace(runtime_entrypoint(PYTHON).encode(),
                            runtime_entrypoint(MAT_OBJECTS_PYTHON).encode())
    return data


def compile_selection(source_roots, *, mat_objects=False, with_runtime=False, parsed_sources=None,
                      read_runtime_imports=local_runtime_imports):
    """Extract, translate and link using the same acceptance path for checks and builds."""
    from ast_probe import ParsedSources
    from declaration_plan import source_plan
    from declared_package import compile_declared
    from link_matlab import runtime_requirements

    source = source_commit()
    manifest = {"schema": BUNDLE_SCHEMA, "sourceCommit": source, "apps": {}, "payloadFolder": PAYLOAD_FOLDER,
                "verifiedTargetEvidence": "See tools/python-packaging/README.md"}
    runtime = {runtime_root}
    compiled_entries = {}
    dependency_groups = set()
    if parsed_sources is None:
        parsed_sources = ParsedSources()

    for source_root in source_roots:
        source_root = Path(source_root).resolve()
        source_files = set()
        document = source_plan(source_root, source, source_files=source_files,
                               parsed_sources=parsed_sources)
        definition = document["definition"]
        required_facades = frozenset(entry["facade"] for entry in definition["Requirements"]["facades"])
        target_references = set()
        app, declaration, code, closure = compile_declared(
            document, source_root, source_files=source_files, target_references=target_references,
            parsed_sources=parsed_sources, assets=compiled_entries, required_facades=required_facades)
        if app in manifest["apps"]:
            raise ValueError(f"Duplicate App identifier: {app}")
        name, module = app_entrypoints(app)
        plan_bytes = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
        manifest["apps"][app] = {"displayName": declaration["definition"]["DisplayName"],
                                "version": declaration["definition"]["AppVersion"], "declaration": f"{PAYLOAD_FOLDER}/{name}",
                                "module": module, "mode": "declared", "functions": len(closure),
                                "planSha256": sha256(plan_bytes).hexdigest(),
                                "sourceSha256": {path.relative_to(source_root).as_posix():
                                                 parsed_sources.digest(path)
                                                 for path in sorted(source_files) if path.is_relative_to(source_root)}}
        facade_sources = {path.relative_to(root).as_posix(): parsed_sources.digest(path)
                          for path in sorted(source_files) if not path.is_relative_to(source_root)}
        if facade_sources:
            manifest["apps"][app]["sdkSourceSha256"] = facade_sources
        modules, groups = runtime_requirements(target_references, mat_objects=mat_objects)
        runtime.update(modules)
        dependency_groups.update(groups)
        manifest["apps"][app]["dependencyGroups"] = groups
        compiled_entries[name] = json.dumps(declaration, sort_keys=True).encode()
        compiled_entries[f"{module.replace('.', '/')}.py"] = code.encode()
    if not compiled_entries:
        raise ValueError("Select one or more Apps to build")
    compiled_entries["apps/__init__.py"] = b'"""Generated LabKit Apps."""\n'
    runtime = runtime_import_closure(runtime, read_runtime_imports)
    files = package_files(runtime, dependency_groups)
    missing = sorted(path.relative_to(folder if path.is_relative_to(folder) else root).as_posix()
                     for path in files.values() if not path.is_file())
    if missing:
        raise ValueError(f"Missing Python package files: {', '.join(missing)}")
    if with_runtime:
        if "video" in dependency_groups:
            raise ValueError(
                "Video packages require the uv-managed source form because the locked PyAV wheel "
                "contains FFmpeg codec binaries")
        target, _ = runtime_target()
        version = MAT_OBJECTS_PYTHON if "mat-objects" in dependency_groups else PYTHON
        manifest["embeddedRuntime"] = {"target": target, "python": version,
                                       "entrypoint": f"{PAYLOAD_FOLDER}/{runtime_entrypoint(version, target)}"}
    manifest["dependencies"] = locked_versions(folder / "target", sorted(dependency_groups))
    entries = {f"{PAYLOAD_FOLDER}/{name}": data for name, data in compiled_entries.items()}
    return manifest, runtime, entries, dependency_groups


def compile_payload(source_roots, *, mat_objects=False, with_runtime=False):
    """Build the platform-independent payload shared by packager and release verification."""
    manifest, runtime, compiled_entries, groups = compile_selection(
        source_roots, mat_objects=mat_objects, with_runtime=with_runtime)
    target = manifest.get("embeddedRuntime", {}).get("target")
    entries = {name: package_file_bytes(name, path, groups)
               for name, path in package_files(runtime, groups, runtime_platform=target).items()}
    entries.update(compiled_entries)
    return manifest, entries, groups


def build_package(source_roots, *, output_dir=None, mat_objects=False, with_runtime=False, bundle_label=None,
                  release_version=None, no_clobber=False, progress=None):
    """Compile the selected declarations and atomically publish one archive."""
    if bundle_label is not None and not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{0,39}", bundle_label):
        raise ValueError("Bundle label must contain 1–40 uppercase ASCII letters, digits or hyphens")
    if release_version is not None and not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", release_version):
        raise ValueError("Expected a vX.Y.Z release version")

    modified = (root / ".git").exists() and bool(subprocess.check_output(
        ["git", "status", "--porcelain", "--untracked-files=normal"], cwd=root))
    if modified and release_version is not None:
        raise ValueError("A release archive requires a clean LabKit checkout")

    if progress:
        progress("1/4 Translating and linking selected MATLAB Apps")
    manifest, entries, dependency_groups = compile_payload(
        source_roots, mat_objects=mat_objects, with_runtime=with_runtime)
    if modified:
        manifest["sourceModified"] = True
    if release_version is not None:
        manifest["releaseVersion"] = release_version

    object_reader = "mat-objects" in dependency_groups
    version = MAT_OBJECTS_PYTHON if object_reader else PYTHON
    selected_groups = sorted(dependency_groups)
    app_ids = sorted(manifest["apps"])
    if len(app_ids) == 1 and package_app_key(app_ids[0]) == app_ids[0]:
        slug = app_ids[0].upper().replace("_", "-")
    else:
        digest = sha256(json.dumps(app_ids).encode()).hexdigest()[:16].upper()
        slug = f"APPS--{len(app_ids)}-{digest}"
    if bundle_label is not None:
        slug = bundle_label
    suffix = "-mat-objects" if object_reader else ""
    if with_runtime:
        suffix += f"-{manifest['embeddedRuntime']['target']}"
    output_dir = output_dir or Path(mkdtemp(prefix="labkit-python-bundle-"))
    destination = output_dir.resolve() / f"LabKit-Python-{slug}{suffix}.zip"
    if no_clobber and os.path.lexists(destination):
        raise FileExistsError(f"Archive already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)

    def member(name, mode):
        entry = ZipInfo(f"LabKit Python {slug}/{name}")
        entry.create_system = 3
        entry.external_attr = (stat.S_IFREG | mode) << 16
        entry.compress_type = ZIP_DEFLATED
        return entry

    with ExitStack() as cleanup:
        embedded = None
        if progress:
            progress("2/4 Preparing Python runtime and dependency metadata" if with_runtime
                     else "2/4 Collecting locked dependency metadata")
        if with_runtime:
            runtime_stage = Path(cleanup.enter_context(TemporaryDirectory(prefix="LabKit runtime "))).resolve()
            embedded, site_packages = prepare_runtime(folder / "target", runtime_stage, groups=selected_groups,
                                                      version=version, locked_names=manifest["dependencies"])
            licenses = license_files(locked_distributions(manifest["dependencies"], site_packages))
        else:
            licenses = dependency_license_files(folder / "target", manifest["dependencies"], selected_groups, version)
        entries.update({f"{PAYLOAD_FOLDER}/{name}": data for name, data in licenses.items()})
        manifest["payloadSha256"] = {name: sha256(contents).hexdigest()
                                     for name, contents in entries.items()}
        if embedded is None:
            entries[MANIFEST_NAME] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
        if progress:
            progress("3/4 Writing and fingerprinting archive")
        # Publish the completed archive using one operation on the destination filesystem.
        archive_stage = Path(cleanup.enter_context(
            TemporaryDirectory(prefix="LabKit package ", dir=destination.parent)))
        candidate = archive_stage / destination.name
        with ZipFile(candidate, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
            for name, contents in sorted(entries.items()):
                mode = 0o755 if name in ("launch.sh", "launch.command") else 0o644
                archive.writestr(member(name, mode), contents)
            if embedded is not None:
                runtime_hashes = {}
                for path in sorted(embedded.rglob("*")):
                    # Finder can change these files after archive extraction.
                    if path.name == ".DS_Store":
                        continue
                    if not path.is_file():
                        if path.is_symlink():
                            raise ValueError(f"Unsupported bundled runtime link: {path.name}")
                        continue
                    resolved = path.resolve()
                    if not resolved.is_relative_to(embedded):
                        raise ValueError(f"Bundled runtime file points outside its root: {path.name}")
                    mode = 0o755 if resolved.stat().st_mode & stat.S_IXUSR else 0o644
                    name = f"{PAYLOAD_FOLDER}/{path.relative_to(runtime_stage).as_posix()}"
                    digest = sha256()
                    with resolved.open("rb") as infile, archive.open(member(name, mode), "w") as outfile:
                        while chunk := infile.read(256 * 1024):
                            outfile.write(chunk)
                            digest.update(chunk)
                    runtime_hashes[name] = digest.hexdigest()
                manifest["embeddedRuntime"]["payloadSha256"] = runtime_hashes
                archive.writestr(member(MANIFEST_NAME, 0o644),
                                 (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode())
            members = len(archive.namelist())
        if progress:
            progress("4/4 Publishing archive")
        if no_clobber:
            os.link(candidate, destination)
        else:
            candidate.replace(destination)
    return destination, members


def check_sources_independently(commands, candidates, source_roots=(), *, mat_objects=False,
                                with_runtime=False, report=None):
    """Report each selected App using the normal single-App compiler path."""
    from ast_probe import ParsedSources, TranslationError

    parsed_sources = ParsedSources()
    read_runtime_imports = cache(local_runtime_imports)
    failed = False
    selections = [(command, None) for command in dict.fromkeys(commands)]
    selections.extend((source.name, source) for source in dict.fromkeys(source_roots))
    for label, explicit_root in selections:
        try:
            source = explicit_root
            if source is None:
                source, = app_sources([label], candidates)
            manifest, _, _, _ = compile_selection(
                [source], mat_objects=mat_objects, with_runtime=with_runtime, parsed_sources=parsed_sources,
                read_runtime_imports=read_runtime_imports)
            details, = manifest["apps"].values()
            result = {"app": label, "status": "pass", "functions": details["functions"]}
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            failed = True
            result = {"app": label, "status": "fail", "diagnostic": str(error).replace(str(root) + os.sep, "")}
            if isinstance(error, TranslationError):
                if error.phase is not None:
                    result["phase"] = error.phase
                    result["location"] = error.location.removeprefix(str(root) + os.sep)
                if error.code is not None:
                    result["code"] = error.code
                    result["symbol"] = error.symbol
        finally:
            parsed_sources.retain_under(root / "+labkit")
        if explicit_root is not None:
            result["sourceRoot"] = str(explicit_root)
        if report is None:
            print(json.dumps(result, sort_keys=True), flush=True)
        else:
            report(result)
    return int(failed)


def public_app_candidates():
    candidates = app_candidates(root, (), public_only=True)
    if not candidates:
        raise ValueError("No public App entry points found")
    return candidates


def check_public_sources(*, mat_objects=False, with_runtime=False):
    candidates = public_app_candidates()
    return check_sources_independently(sorted(candidates), candidates, mat_objects=mat_objects,
                                       with_runtime=with_runtime)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, help="read a Python package request saved by the MATLAB Launcher")
    parser.add_argument("--list-apps", action="store_true", help="list discoverable MATLAB App commands")
    parser.add_argument("--check-source", action="store_true",
                        help="check declaration, translation and linking without writing an archive")
    parser.add_argument("--each", action="store_true",
                        help="report one independent source check per selected App")
    parser.add_argument("--all-public", action="store_true",
                        help="select all public Apps; with --check-source, report each independently")
    parser.add_argument("--verified", action="store_true",
                        help="select verified Apps for the requested dependency profile")
    parser.add_argument("--app", action="append", default=[], metavar="COMMAND",
                        help="select a MATLAB Launcher App command")
    parser.add_argument("--private-root", type=Path, action="append", default=[],
                        help="add a trusted private app checkout or its apps folder for command selection")
    parser.add_argument("--app-root", type=Path, action="append", default=[],
                        help="derive the declaration directly from one trusted App source folder")
    parser.add_argument("--mat-objects", action="store_true",
                        help="include MATLAB object archive reading for selected Apps that use load")
    parser.add_argument("--with-runtime", action="store_true",
                        help="include host-matched Python and dependencies (macOS ARM64, Linux ARM64/x64, or Windows x64)")
    parser.add_argument("--bundle-label", help="use a short explicit label for the ZIP and its root directory")
    parser.add_argument("--release-version", help="record the vX.Y.Z release version in the bundle")
    parser.add_argument("--output-dir", type=Path,
                        help="archive destination directory (defaults to a new system temporary directory)")
    parser.add_argument("--no-clobber", action="store_true", help="fail if the destination archive already exists")
    parser.add_argument("--auto-profile", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--preflight", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--progress", action="store_true", help="print build stages as they start")
    parser.add_argument("--result-file", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.preflight and (not args.request or args.check_source):
            parser.error("--preflight requires a Launcher package request")
        if args.each and (not args.check_source or args.all_public):
            parser.error("--each requires --check-source and an explicit selection")
        if args.list_apps and (args.check_source or args.request or args.verified or args.app or args.app_root
                               or args.with_runtime or args.mat_objects or args.bundle_label
                               or args.release_version or args.output_dir or args.no_clobber):
            parser.error("--list-apps only supports source discovery options")
        if args.check_source and (args.bundle_label or args.release_version or args.output_dir or args.no_clobber):
            parser.error("--check-source requires source selection and accepts no archive output options")
        if args.all_public:
            if args.list_apps or args.request or args.verified or args.app or args.app_root or args.private_root:
                parser.error("--all-public supplies the complete public App selection")
            if args.check_source:
                return check_public_sources(mat_objects=args.mat_objects, with_runtime=args.with_runtime)
            public = public_app_candidates()
            args.app_root = app_sources(sorted(public), public)
        candidates = {}
        if args.app or args.list_apps:
            configured_roots = [Path(path) for path in os.environ.get("LABKIT_PRIVATE_APP_ROOTS", "").split(os.pathsep)
                                if path]
            candidates = app_candidates(root, [*args.private_root, *configured_roots])
            if args.list_apps:
                for command, matches in sorted(candidates.items()):
                    print(command if len(matches) == 1 else f"{command}\tambiguous")
                return
        if args.request:
            if args.verified or args.app or args.app_root or args.private_root or args.with_runtime:
                parser.error("--request supplies both the App selection and target")
            args.app_root, args.with_runtime = load_package_request(args.request)
        if args.verified:
            if args.app or args.app_root:
                parser.error("--verified supplies the complete App selection")
            args.app_root = [root / "apps" / path
                             for path in release_app_paths(mat_objects=args.mat_objects,
                                                           with_runtime=args.with_runtime)]
        if not args.app_root and not args.app:
            parser.error("Select Apps via --all-public, --verified, --request, --app, or --app-root")
        if args.private_root and not args.app:
            parser.error("--private-root requires --app or --list-apps")
        if args.each:
            return check_sources_independently(args.app, candidates, args.app_root,
                                               mat_objects=args.mat_objects, with_runtime=args.with_runtime)
        if args.app:
            discovered = app_sources(args.app, candidates)
            args.app_root = list(dict.fromkeys(path.resolve() for path in [*args.app_root, *discovered]))

        if args.auto_profile:
            standard = set(release_app_paths())
            optional = set(release_app_paths(mat_objects=True)) - standard
            args.mat_objects |= bool({path.resolve() for path in args.app_root}
                                     & {root / "apps" / path for path in optional})
        if args.check_source:
            manifest, _, _, _ = compile_selection(
                args.app_root, mat_objects=args.mat_objects, with_runtime=args.with_runtime)
            print(json.dumps({app: details["functions"] for app, details in manifest["apps"].items()},
                             sort_keys=True))
            return
        if args.preflight:
            total = len(args.app_root)
            print(f"Checking Python source compatibility for {total} App(s) before packaging.", flush=True)

            def report_compatibility(result):
                if result["status"] == "pass":
                    print(f"Compatibility: {result['app']} — passed", flush=True)
                else:
                    print(f"Compatibility: {result['app']} — failed: {result['diagnostic']}", flush=True)

            status = check_sources_independently([], {}, args.app_root, mat_objects=args.mat_objects,
                                                 with_runtime=args.with_runtime, report=report_compatibility)
            if status:
                print("No archive was created. Correct the reported issues or change the selection.",
                      file=sys.stderr, flush=True)
                return status
        destination, members = build_package(args.app_root, output_dir=args.output_dir,
                                             mat_objects=args.mat_objects, with_runtime=args.with_runtime,
                                             bundle_label=args.bundle_label, release_version=args.release_version,
                                             no_clobber=args.no_clobber,
                                             progress=(lambda message: print(message, flush=True))
                                             if args.progress else None)
        if args.result_file:
            args.result_file.write_text(json.dumps({"archive": str(destination)}), encoding="utf-8")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(f"{destination}: {destination.stat().st_size} bytes, {members} files")


if __name__ == "__main__":
    sys.exit(main())
