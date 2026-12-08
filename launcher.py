"""Discover, launch, and package LabKit Apps using Python."""
import argparse
from collections import Counter
from hashlib import file_digest, sha256
from importlib import import_module
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parent
PAYLOAD = ROOT / "app" if (ROOT / "manifest.json").is_file() and (ROOT / "app").is_dir() else ROOT
if PAYLOAD != ROOT:
    sys.path.insert(0, str(PAYLOAD))
    if (PAYLOAD / "labkit").is_dir():
        sys.path.insert(0, str(PAYLOAD / "labkit"))
BUILDER = ROOT / "tools" / "python-packaging"
LABKIT_HOME = Path(os.environ.get("LABKIT_LAUNCHER_HOME", Path.home() / ".labkit")).resolve()
RELEASE_API = "https://api.github.com/repos/Pluze/LabKit-MATLAB-Workbench/releases"
REPOSITORY = "https://github.com/Pluze/LabKit-MATLAB-Workbench"
RELEASE_TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
UV_VERSION = "0.13.10"


def decode_manifest(contents):
    # Bundle clients use the same manifest validator as the packaging backend.
    from bundle_manifest import decode_manifest as decode
    return decode(contents)


def runtime_platform():
    machine = platform.machine().lower()
    architecture = {"aarch64": "arm64", "amd64": "x64", "x86_64": "x64"}.get(machine, machine)
    system = {"darwin": "macos"}.get(sys.platform, platform.system().lower())
    return f"{system}-{architecture}"


def say(message):
    print(message, flush=True)


def uv_environment():
    env = os.environ.copy()
    env.pop("UV_NO_SYNC", None)
    binary = "uv.exe" if os.name == "nt" else "uv"
    cached_uv = LABKIT_HOME / "bin" / binary
    uv = shutil.which("uv")
    if not uv and cached_uv.is_file():
        uv = str(cached_uv)
    if not uv:
        user_bin = Path.home() / ".local" / "bin"
        candidate = user_bin / binary
        if candidate.is_file():
            uv = str(candidate)
    if not uv:
        folder = LABKIT_HOME / f"uv-{UV_VERSION}"
        scripts = folder / ("Scripts" if os.name == "nt" else "bin")
        candidate = scripts / binary
        if not candidate.is_file():
            say(f"Preparing uv {UV_VERSION} in {folder} (requires internet access).")
            subprocess.run([sys.executable, "-m", "venv", str(folder)], check=True)
            python = scripts / ("python.exe" if os.name == "nt" else "python")
            subprocess.run([str(python), "-m", "pip", "install", f"uv=={UV_VERSION}"], check=True)
        uv = str(candidate)
    env["PATH"] = str(Path(uv).resolve().parent) + os.pathsep + env.get("PATH", "")
    return uv, env


def launch_bundle(folder, arguments):
    return subprocess.call([sys.executable, "-E", "-s", "-B", str(folder / "launcher.py"),
                            *arguments], cwd=folder)


def prepare_bundle(manifest, app, *, all_apps=False):
    args = [str(ROOT / "launcher.py"), "--prepared", *([app] if app else [])]
    runtime = manifest.get("embeddedRuntime")
    if runtime:
        if runtime["target"] != runtime_platform():
            raise ValueError(f"This archive requires {runtime['target']}")
        if sys.platform == "darwin" and PAYLOAD != ROOT:
            return subprocess.call(["/bin/sh", str(ROOT / "launch.sh"),
                                    *([app] if app else [])], cwd=ROOT)
        executable = ROOT / runtime["entrypoint"]
        return subprocess.call([str(executable), "-E", "-s", "-B", *args], cwd=ROOT)

    uv, env = uv_environment()
    env["UV_PROJECT_ENVIRONMENT"] = str(PAYLOAD / ".venv")
    version = (PAYLOAD / ".python-version").read_text(encoding="ascii").strip()
    command = [uv, "run", "--project", str(PAYLOAD), "--locked", "--python", version]
    if all_apps:
        entries = manifest["apps"].values()
    else:
        entries = (manifest["apps"][app],) if app else ()
    groups = sorted({group for info in entries for group in info["dependencyGroups"]})
    if "mat-objects" in groups:
        if runtime_platform() == "linux-arm64":
            for name in sorted(manifest["dependencies"].keys() - {"mat-io"}):
                command.extend(["--no-build-package", name])
        else:
            command.append("--no-build")
    for group in groups:
        command.extend(["--group", group])
    if all_apps:
        args = ["-c", "print('Prepared the locked Python environment.')"]
    elif app is None:
        args.append("--pick")
    return subprocess.call([*command, "python", "-E", "-s", "-B", *args], cwd=ROOT, env=env)


def extract_bundle(archive_path, destination):
    """Extract a single-root bundle, preserving regular-file executable bits."""
    with ZipFile(archive_path) as archive:
        entries = archive.infolist()
        paths = [Path(info.filename) for info in entries]
        roots = {path.parts[0] for path in paths if path.parts}
        if len(roots) != 1:
            raise ValueError("Expected one archive root")
        names = set()
        for info, path in zip(entries, paths):
            mode = info.external_attr >> 16
            if (path.is_absolute() or not path.parts or ".." in path.parts
                    or "\\" in info.filename or ":" in info.filename
                    or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or path.as_posix().casefold() in names):
                raise ValueError(f"Invalid archive member: {info.filename}")
            names.add(path.as_posix().casefold())
            target = destination / path
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as original, target.open("xb") as output:
                    shutil.copyfileobj(original, output)
                if mode & stat.S_IXUSR:
                    target.chmod(0o755)
    return destination / next(iter(roots))


def verify_build(folder, release=None):
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if release and (manifest.get("releaseVersion") != release or manifest.get("sourceModified")
                    or not re.fullmatch(r"[a-f0-9]{40}", manifest.get("sourceCommit", ""))):
        raise ValueError("Build provenance does not match the official release")
    result = subprocess.run([sys.executable, "-I", "-B", "-c",
                             "import runpy,sys; sys.path.insert(0, sys.argv[1]); "
                             "sys.argv=['launcher.py','--check']; runpy.run_path('launcher.py', run_name='__main__')",
                             str(folder)], cwd=folder, check=True, capture_output=True, text=True)
    say(result.stdout.strip())


def official_build(tag, refresh):
    installs = LABKIT_HOME / "releases"
    installs.mkdir(parents=True, exist_ok=True)
    selection = installs / f"{tag or 'default'}.json"
    if not refresh and selection.is_file():
        name = json.loads(selection.read_bytes())["build"]
        if Path(name).name != name or name in ("", ".", ".."):
            raise ValueError("Invalid saved LabKit installation path")
        installed = installs / name
        if (installed / "manifest.json").is_file():
            return installed
    say(f"Checking the official LabKit release {tag or 'latest'}…")
    url = f"{RELEASE_API}/tags/{tag}" if tag else f"{RELEASE_API}/latest"
    with urlopen(Request(url, headers={"Accept": "application/vnd.github+json"}), timeout=45) as response:
        release = json.load(response)
    version = release.get("tag_name", "")
    if (not RELEASE_TAG.fullmatch(version) or tag and version != tag
            or release.get("draft") or release.get("prerelease")):
        raise ValueError("Expected a published stable LabKit release")
    filename = f"LabKit-Python-{version}.zip"
    asset = next((asset for asset in release["assets"] if asset["name"] == filename), None)
    if not asset:
        raise ValueError(f"{version} has no official Python build. Choose a release with a Python build "
                         "or run this Launcher from a LabKit source checkout.")
    digest = asset.get("digest") or ""
    download = f"{REPOSITORY}/releases/download/{version}/{filename}"
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest) or asset.get("browser_download_url") != download:
        raise ValueError("Release has no verifiable Python archive")
    name = f"{version}-{digest[7:]}"
    installed = installs / name
    with TemporaryDirectory(dir=installs, prefix=".stage-") as stage_name:
        stage = Path(stage_name)
        if not installed.exists():
            archive = stage / filename
            say(f"Downloading {filename}…")
            with urlopen(download, timeout=60) as response, archive.open("wb") as output:
                shutil.copyfileobj(response, output)
            with archive.open("rb") as stream:
                actual = file_digest(stream, "sha256").hexdigest()
            if f"sha256:{actual}" != digest or archive.stat().st_size != asset["size"]:
                raise ValueError("Official build download failed its SHA-256 or size check")
            folder = extract_bundle(archive, stage)
            verify_build(folder, version)
            try:
                folder.rename(installed)
            except OSError:
                if not installed.is_dir():
                    raise
                verify_build(installed, version)
        else:
            verify_build(installed, version)
        pointer = stage / "selection.json"
        pointer.write_text(json.dumps({"build": name}), encoding="utf-8")
        pointer.replace(selection)
    return installed


def source_catalog():
    sys.path.insert(0, str(BUILDER))
    from package_labkit_app import app_candidates
    from workflow_catalog import release_app_paths

    private = [Path(item) for item in os.environ.get("LABKIT_PRIVATE_APP_ROOTS", "").split(os.pathsep) if item]
    candidates = app_candidates(ROOT, private)
    compatible = {ROOT / "apps" / item for item in release_app_paths(mat_objects=True)}
    return candidates, compatible


def builder_environment():
    uv, env = uv_environment()
    env["UV_PROJECT_ENVIRONMENT"] = str(ROOT / "artifacts" / "python-build-env")
    return uv, env


def builder_command(commands, arguments=()):
    uv, env = builder_environment()
    return ([uv, "run", "--project", str(BUILDER), "--locked", "python", "-E", "-s", "-B",
             str(BUILDER / "package_labkit_app.py"), "--auto-profile", "--progress",
             *(flag for command in commands for flag in ("--app", command)), *arguments], env)


def cached_input(source):
    from package_labkit_app import source_commit

    digest = sha256(source_commit().encode())
    for base in (source, ROOT / "+labkit", BUILDER):
        for directory, folders, files in os.walk(base):
            folders[:] = sorted(folder for folder in folders
                                if not folder.startswith(".") and folder != "__pycache__")
            for filename in sorted(files):
                path = Path(directory) / filename
                relative = path.relative_to(base).as_posix()
                digest.update(relative.encode() + b"\0")
                with path.open("rb") as stream:
                    digest.update(file_digest(stream, "sha256").digest())
    for filename in ("launcher.py", "launch.sh", "launch.ps1", "LICENSE"):
        digest.update((ROOT / filename).read_bytes())
    return digest.hexdigest()


def source_build(command, source):
    cache = LABKIT_HOME / "builds"
    cache.mkdir(parents=True, exist_ok=True)
    fingerprint = cached_input(source)
    installed = cache / fingerprint
    if (installed / "manifest.json").is_file():
        say(f"Using the existing build for {command}.")
        return installed
    with TemporaryDirectory(dir=cache, prefix=".build-") as staging:
        stage = Path(staging)
        builder, env = builder_command([command], ["--output-dir", str(stage)])
        subprocess.run(builder, cwd=ROOT, env=env, check=True)
        archive, = stage.glob("*.zip")
        folder = extract_bundle(archive, stage)
        verify_build(folder)
        if fingerprint != cached_input(source):
            raise ValueError("The source changed during the build. Run the Launcher again.")
        try:
            folder.rename(installed)
        except OSError:
            if not installed.is_dir():
                raise
            verify_build(installed)
    return installed


def choose_items(options, *, multiple=False):
    for index, (label, _) in enumerate(options, 1):
        say(f"  {index}. {label}")
    response = input("Choose numbers separated by spaces (Enter to exit): " if multiple
                     else "Choose a number (Enter to exit): ").split()
    if not response:
        return []
    if (not multiple and len(response) != 1
            or any(not value.isascii() or not value.isdecimal()
                   or not 1 <= int(value) <= len(options) for value in response)):
        raise ValueError("Choose from the listed numbers")
    return list(dict.fromkeys(options[int(value) - 1][1] for value in response))


def run_source(args):
    if args.release or args.update:
        raise ValueError("This source folder is managed separately. Use a standalone Launcher for official updates.")
    if args.prepare:
        uv, env = builder_environment()
        return subprocess.call([uv, "sync", "--locked", "--project", str(BUILDER)], cwd=ROOT, env=env)

    candidates, compatible = source_catalog()
    from package_labkit_app import app_sources, source_commit

    verified = [(next(iter(folders)).name, command)
                for command, folders in sorted(candidates.items())
                if len(folders) == 1 and next(iter(folders)) in compatible]
    if args.list:
        verified_commands = {command for _, command in verified}
        for command in sorted(candidates):
            status = "verified" if command in verified_commands else "not verified for Python"
            say(f"{command}  {status}")
        return 0
    if args.version or args.check:
        say(source_commit())
        if args.check:
            say(f"{len(verified)} verified Python Apps. Use --list for compatibility.")
        return 0

    actions = [("Open an App", "open"), ("Create a Python archive", "package"),
               ("Create a Python archive with Runtime", "runtime")]
    if not (args.app or args.package):
        if not sys.stdin.isatty():
            raise ValueError("Choose an App with --list and its command, or select Apps with --package.")
        action = choose_items(actions)
        if not action:
            return 0
        choice = choose_items(verified, multiple=action[0] != "open")
        if not choice:
            return 0
        if action[0] == "open":
            args.app, = choice
        else:
            args.package = choice
            args.with_runtime = action[0] == "runtime"
    if args.package:
        app_sources(args.package, candidates)
        output = (args.output_dir or Path.cwd()).resolve()
        command, env = builder_command(args.package, ["--output-dir", str(output), "--no-clobber"])
        if args.with_runtime:
            command.append("--with-runtime")
        return subprocess.call(command, cwd=ROOT, env=env)
    source, = app_sources([args.app], candidates)
    build = source_build(args.app, source)
    manifest = json.loads((build / "manifest.json").read_bytes())
    app_id, = manifest["apps"]
    return launch_bundle(build, [app_id])
def open_app(app_info):
    """Create an App window in the current Qt application."""
    from declared_runtime import declared_window

    document = json.loads((ROOT / app_info["declaration"]).read_text(encoding="utf-8"))
    compiled = import_module(app_info["module"])
    window = declared_window(document, compiled.ENTRIES)
    window.resize(1100, 720)
    return window


def run_bundle(args):
    from bundle_manifest import MANIFEST_NAME, verify_payload
    try:
        manifest = decode_manifest((ROOT / MANIFEST_NAME).read_bytes())
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read bundle manifest: {error}") from error
    apps = manifest["apps"]
    if args.package or args.update or args.release or args.with_runtime or args.output_dir:
        raise ValueError("Packaging and updates are available from the source or standalone Launcher")
    if args.app and args.app not in apps:
        raise ValueError(f"App is not in this build: {args.app}. Use --list to see available Apps.")
    if args.prepare and "embeddedRuntime" in manifest:
        verify_payload(manifest, lambda name: (ROOT / name).open("rb"), include_runtime=False)
        print("This archive includes its Python environment.")
        return 0
    if not (args.check or args.list or args.version or args.prepared):
        verify_payload(manifest, lambda name: (ROOT / name).open("rb"), include_runtime=False)
        return prepare_bundle(manifest, args.app, all_apps=args.prepare)
    if args.check or not (args.list or args.version):
        count = verify_payload(manifest, lambda name: (ROOT / name).open("rb"),
                               include_runtime=args.check)
    if args.check:
        print(f"PASS {count} bundle payload files")
        return 0
    if args.list:
        for app_id, app_info in apps.items():
            print(app_id, app_info["version"])
        return 0
    if args.version:
        version = [manifest[key] for key in ("releaseVersion", "sourceCommit") if key in manifest]
        if manifest.get("sourceModified"):
            version.append("(modified checkout)")
        print(*version)
        return 0

    from PySide6 import QtWidgets as W

    app = W.QApplication([])
    selected = args.app
    if selected is None:
        labels = {app_id: f"{info.get('displayName') or app_id} · {info['version']}"
                  for app_id, info in apps.items()}
        counts = Counter(labels.values())
        choices = {f"{label} ({app_id})" if counts[label] > 1 else label: app_id
                   for app_id, label in labels.items()}
        release = manifest.get("releaseVersion")
        title = f"LabKit Python {release}" if release else "LabKit Python"
        choice, accepted = W.QInputDialog.getItem(
            None, title, "App", sorted(choices, key=str.casefold), editable=False)
        if not accepted:
            return 0
        selected = choices[choice]
        if args.pick:
            return prepare_bundle(manifest, selected)
    window = open_app(apps[selected])
    if os.environ.get("LABKIT_GUI_TEST_MODE") == "hidden":
        window.close()
        print(f"Opened and closed {selected} with the Launcher in hidden mode.")
        return 0
    window.show()
    return app.exec()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", nargs="?", help="App command in a checkout, or App ID in a build")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--list", action="store_true", help="list Apps and availability")
    action.add_argument("--version", action="store_true", help="show build provenance")
    action.add_argument("--check", action="store_true", help="check the extracted build fingerprints")
    action.add_argument("--package", nargs="+", metavar="APP", help="package one or more source Apps")
    action.add_argument("--prepare", action="store_true", help="prepare the build environment or all bundled Apps")
    parser.add_argument("--with-runtime", action="store_true", help="include host-matched Python")
    parser.add_argument("--output-dir", type=Path, help="choose a folder for the archive")
    parser.add_argument("--update", action="store_true", help="check and install the latest official build")
    parser.add_argument("--release", type=str, help="use an exact official release, such as v10.0.0")
    parser.add_argument("--prepared", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--pick", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.release and not RELEASE_TAG.fullmatch(args.release):
        parser.error("Expected a release tag in vX.Y.Z form")
    if args.prepare and args.app:
        parser.error("--prepare sets up all Apps. Run it without an App ID")
    if args.app and args.package or not args.package and (args.with_runtime or args.output_dir):
        parser.error("Use --with-runtime or --output-dir with --package, without a positional App")
    try:
        if (ROOT / "manifest.json").is_file():
            return run_bundle(args)
        if (BUILDER / "package_labkit_app.py").is_file() and (ROOT / "apps").is_dir():
            return run_source(args)
        if args.package:
            raise ValueError("Use the Launcher from a LabKit source checkout to package Apps.")
        folder = official_build(args.release, args.update)
        flags = [name for name in ("--list", "--version", "--check", "--prepare") if getattr(args, name[2:])]
        if flags:
            return subprocess.call([sys.executable, str(folder / "launcher.py"), *flags], cwd=folder)
        return launch_bundle(folder, [args.app] if args.app else [])
    except subprocess.CalledProcessError as error:
        if error.stderr:
            print(error.stderr, file=sys.stderr)
        parser.exit(error.returncode or 1, f"LabKit command failed (exit {error.returncode}).\n")
    except ValueError as error:
        parser.error(str(error))
    except (OSError, KeyError, EOFError, BadZipFile) as error:
        parser.exit(1, f"LabKit: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
