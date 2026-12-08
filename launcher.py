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
STUDIO_COMMAND = "labkit_FigureStudio_app"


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


def prepare_bundle(manifest, app, *, all_apps=False, managed_runtime=False):
    args = [str(ROOT / "launcher.py"), "--prepared", *([app] if app else [])]
    runtime = manifest.get("embeddedRuntime")
    if runtime and runtime["target"] != runtime_platform():
        raise ValueError(f"This archive requires {runtime['target']}")
    if runtime and not managed_runtime:
        if sys.platform == "darwin" and PAYLOAD != ROOT:
            return subprocess.call(["/bin/sh", str(ROOT / "launch.sh"),
                                    *([app] if app else [])], cwd=ROOT)
        executable = ROOT / runtime["entrypoint"]
        return subprocess.call([str(executable), "-E", "-s", "-B", *args], cwd=ROOT)

    if managed_runtime:
        args.append("--managed-runtime")
    uv, env = uv_environment()
    env["UV_PROJECT_ENVIRONMENT"] = str(PAYLOAD / ".venv")
    version = (PAYLOAD / ".python-version").read_text(encoding="ascii").strip()
    command = [uv, "run", "--project", str(PAYLOAD), "--locked", "--python", version]
    apps = manifest["apps"]
    if all_apps:
        entries = apps.values()
    elif app:
        # The in-process plot handoff uses the same locked environment as
        # the selected App. Prepare Studio only when the archive includes it.
        entries = (apps[name] for name in dict.fromkeys((app, "figure_studio")) if name in apps)
    else:
        entries = ()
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


def cached_input(sources):
    from package_labkit_app import source_commit

    digest = sha256(source_commit().encode())
    for base in (*sources, ROOT / "+labkit", BUILDER):
        digest.update(base.name.encode() + b"\0")
        for directory, folders, files in os.walk(base):
            folders[:] = sorted(folder for folder in folders
                                if not folder.startswith(".") and folder != "__pycache__")
            for filename in sorted(files):
                path = Path(directory) / filename
                relative = path.relative_to(base).as_posix()
                digest.update(relative.encode() + b"\0")
                with path.open("rb") as stream:
                    digest.update(file_digest(stream, "sha256").digest())
    for filename in ("launcher.py", "launch.sh", "launch.command", "launch.cmd", "launch.ps1", "LICENSE", "tools/docs/assets/labkit-perspective.svg"):
        digest.update((ROOT / filename).read_bytes())
    return digest.hexdigest()


def source_build(command, source, *, studio=None):
    sources = (source,) if studio is None else (source, studio)
    commands = (command,) if studio is None else (command, STUDIO_COMMAND)
    cache = LABKIT_HOME / "builds"
    cache.mkdir(parents=True, exist_ok=True)
    fingerprint = cached_input(sources)
    installed = cache / fingerprint
    if (installed / "manifest.json").is_file():
        say(f"Using the existing build for {command}.")
        return installed
    with TemporaryDirectory(dir=cache, prefix=".build-") as staging:
        stage = Path(staging)
        builder, env = builder_command(commands, ["--output-dir", str(stage)])
        try:
            subprocess.run(builder, cwd=ROOT, env=env, check=True)
        except subprocess.CalledProcessError:
            if studio is None:
                raise
            say("Figure Studio could not be prepared with this App. Building the selected App on its own.")
            return source_build(command, source)
        archive, = stage.glob("*.zip")
        folder = extract_bundle(archive, stage)
        verify_build(folder)
        if fingerprint != cached_input(sources):
            raise ValueError("The source changed during the build. Run the Launcher again.")
        try:
            folder.rename(installed)
        except OSError:
            if not installed.is_dir():
                raise
            verify_build(installed)
    return installed


def source_window(candidates, compatible):
    """Build the desktop front end for the existing source Launcher commands."""
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

    window = W.QDialog()
    window.setWindowTitle("LabKit Python")
    window.resize(570, 520)
    layout = W.QVBoxLayout(window)
    layout.addWidget(W.QLabel("Choose an App to open, or select several to create an archive."))
    apps = W.QListWidget()
    apps.setObjectName("sourceApps")
    apps.setSelectionMode(W.QAbstractItemView.SelectionMode.ExtendedSelection)
    for command, folders in sorted(candidates.items(), key=lambda entry: entry[0].casefold()):
        if len(folders) != 1:
            continue
        source, = folders
        # Preserve the actual MATLAB command for environments with external Apps.
        label = source.name.replace("_", " ").title()
        if source not in compatible:
            label += " (checked when built)"
        item = W.QListWidgetItem(label)
        item.setData(C.Qt.ItemDataRole.UserRole, command)
        apps.addItem(item)
    layout.addWidget(apps, 1)

    runtime = W.QCheckBox("Include Python Runtime for this computer")
    layout.addWidget(runtime)
    actions = W.QHBoxLayout()
    layout.addLayout(actions)
    open_button = W.QPushButton("Open App")
    package_button = W.QPushButton("Create Archive…")
    folder_button = W.QPushButton("Open Save Folder")
    for button in (open_button, package_button, folder_button):
        actions.addWidget(button)
    folder_button.hide()
    status = W.QLabel()
    status.setWordWrap(True)
    layout.addWidget(status)
    details = W.QPlainTextEdit()
    details.setReadOnly(True)
    details.setMaximumBlockCount(150)
    details.setMaximumHeight(100)
    details.hide()
    layout.addWidget(details)
    process = C.QProcess(window)
    process.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels)
    process.setWorkingDirectory(str(ROOT))
    saved_folder = None
    building = False

    def refresh():
        available = process.state() == C.QProcess.ProcessState.NotRunning
        selected = len(apps.selectedItems())
        apps.setEnabled(available)
        runtime.setEnabled(available)
        open_button.setEnabled(available and selected == 1)
        package_button.setEnabled(available and selected > 0)

    def receive():
        output = bytes(process.readAll()).decode("utf-8", errors="replace").strip()
        if output:
            details.appendPlainText(output)

    def ended(code, exit_status=None):
        receive()
        refresh()
        if code or exit_status == C.QProcess.ExitStatus.CrashExit:
            status.setText("LabKit could not complete this action. See the details below, then try again.")
            details.show()
        elif building:
            status.setText("Archive created. Open the save folder to find the ZIP.")
            folder_button.show()
        else:
            status.setText("Choose an App to open.")

    def start(package):
        nonlocal saved_folder, building
        selected = [item.data(C.Qt.ItemDataRole.UserRole) for item in apps.selectedItems()]
        if process.state() != C.QProcess.ProcessState.NotRunning or not selected:
            return
        if not package and len(selected) != 1:
            return
        if package:
            initial = C.QStandardPaths.writableLocation(C.QStandardPaths.StandardLocation.DocumentsLocation)
            output = W.QFileDialog.getExistingDirectory(window, "Save Python Archive", initial)
            if not output:
                return
            saved_folder = Path(output)
            args = ["--package", *selected, "--output-dir", output]
            if runtime.isChecked():
                args.append("--with-runtime")
        else:
            args = selected
        building = package
        folder_button.hide()
        details.clear()
        details.setVisible(package)
        status.setText("Creating your archive…" if package else "Opening your App… First launch may take a moment.")
        process.start(sys.executable, ["-E", "-s", "-B", str(ROOT / "launcher.py"), *args])

    def open_folder():
        if saved_folder is not None:
            G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(saved_folder)))

    apps.itemSelectionChanged.connect(refresh)
    apps.itemDoubleClicked.connect(lambda _: start(False))
    open_button.clicked.connect(lambda: start(False))
    package_button.clicked.connect(lambda: start(True))
    folder_button.clicked.connect(open_folder)
    process.stateChanged.connect(refresh)
    process.readyRead.connect(receive)
    process.finished.connect(ended)
    process.errorOccurred.connect(lambda error: ended(1) if error == C.QProcess.ProcessError.FailedToStart else None)
    refresh()
    return window


def workbench_application():
    from PySide6 import QtCore as C, QtWidgets as W

    prefix = Path(sys.prefix).resolve()
    environments = (PAYLOAD / ".venv", PAYLOAD / "runtime", ROOT / "artifacts" / "python-build-env")
    if sys.platform == "darwin" and prefix in environments:
        plugins = Path(C.QLibraryInfo.path(C.QLibraryInfo.LibraryPath.PluginsPath)).resolve()
        if plugins.is_relative_to(prefix):
            reveal_qt_plugins(plugins)

    app = W.QApplication([])
    app.setStyle("Fusion")
    app.setPalette(app.style().standardPalette())
    return app


def reveal_qt_plugins(plugins):
    # Qt's discovery ignores plug-ins with the Finder hidden flag. A macOS
    # copy from a hidden cache can preserve that flag even in a new environment.
    for directory, _, files in os.walk(plugins):
        for path in (Path(directory), *(Path(directory) / name for name in files)):
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not metadata.st_flags & stat.UF_HIDDEN:
                continue
            flags = metadata.st_flags & ~stat.UF_HIDDEN
            if stat.S_ISREG(metadata.st_mode) and metadata.st_nlink > 1:
                # Detach an installed hard link without modifying its cache entry.
                with TemporaryDirectory(dir=path.parent) as staging:
                    copy = Path(staging) / path.name
                    subprocess.run(["/bin/cp", "-p", str(path), str(copy)], check=True)
                    os.chflags(copy, flags)
                    copy.replace(path)
            else:
                os.chflags(path, flags, follow_symlinks=False)


def show_source_window(candidates, compatible):
    from PySide6 import QtWidgets as W

    app = workbench_application()
    window = source_window(candidates, compatible)
    if os.environ.get("LABKIT_GUI_TEST_MODE") == "hidden":
        if not window.findChild(W.QListWidget, "sourceApps").count():
            raise ValueError("No source Apps are available")
        window.close()
        say("Opened the source Launcher in hidden mode.")
        return 0
    window.show()
    return app.exec()


def run_source(args):
    if args.release or args.update:
        raise ValueError("This source folder is managed separately. Use a standalone Launcher for official updates.")
    if args.prepare:
        uv, env = builder_environment()
        return subprocess.call([uv, "sync", "--locked", "--project", str(BUILDER)], cwd=ROOT, env=env)

    if args.package_request:
        command, env = builder_command((), [
            "--request", str(args.package_request.resolve()), "--preflight", "--no-clobber",
            "--output-dir", str(args.output_dir.resolve()), "--result-file", str(args.result_file.resolve()),
        ])
        return subprocess.call(command, cwd=ROOT, env=env)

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

    if not (args.app or args.package):
        if args.gui_ready:
            return show_source_window(candidates, compatible)
        uv, env = builder_environment()
        return subprocess.call([uv, "run", "--project", str(BUILDER), "--locked", "python", "-E", "-s", "-B",
                                str(ROOT / "launcher.py"), "--gui-ready"], cwd=ROOT, env=env)
    if args.package:
        app_sources(args.package, candidates)
        output = (args.output_dir or Path.cwd()).resolve()
        command, env = builder_command(args.package, ["--output-dir", str(output), "--no-clobber"])
        if args.with_runtime:
            command.append("--with-runtime")
        return subprocess.call(command, cwd=ROOT, env=env)
    source, = app_sources([args.app], candidates)
    studio_candidates = candidates.get(STUDIO_COMMAND, ())
    studio = next(iter(studio_candidates)) if len(studio_candidates) == 1 else None
    if studio == source or studio not in compatible:
        studio = None
    build = source_build(args.app, source, studio=studio)
    manifest = json.loads((build / "manifest.json").read_bytes())
    matches = []
    for app_id, info in manifest["apps"].items():
        definition = json.loads((build / info["declaration"]).read_bytes())["definition"]
        if definition["Entrypoint"].casefold() == args.app.casefold():
            matches.append(app_id)
    if len(matches) != 1:
        raise ValueError(f"The prepared build does not identify the selected App: {args.app}")
    return launch_bundle(build, matches)


def open_app(app_info, *, open_plot_in_studio=None, studio_plot=None):
    """Create an App window in the current Qt application."""
    from PySide6 import QtWidgets as W
    from declared_runtime import declared_window
    from matlab_values import Cell

    document = json.loads((ROOT / app_info["declaration"]).read_text(encoding="utf-8"))
    compiled = import_module(app_info["module"])
    initial_input = None
    if studio_plot is not None:
        handoff = compiled.ENTRIES.get("launcher.PlotHandoff")
        if handoff is None:
            raise ValueError("This Figure Studio build cannot import a workbench plot.")
        initial_input, _ = handoff(Cell(("axes", studio_plot)), _m_nargout=2)
    window = declared_window(document, compiled.ENTRIES, initial_input=initial_input,
                             open_plot_in_studio=open_plot_in_studio)
    _, _, width, height = document.get("layoutPolicy", {}).get("InitialFigurePosition", (0, 0, 1440, 900))
    screen = W.QApplication.primaryScreen()
    if screen:
        available = screen.availableGeometry()
        width, height = min(width, available.width()), min(height, available.height())
    window.resize(width, height)
    return window


def studio_plot_opener(apps):
    """Open editable plots using the Figure Studio already in this archive."""
    from PySide6 import QtCore as C

    studio_windows = set()

    def open_plot_in_studio(plot):
        studio = apps.get("figure_studio")
        if studio is None:
            raise ValueError("Figure Studio is not available in this LabKit installation.")
        editor = open_app(studio, open_plot_in_studio=open_plot_in_studio, studio_plot=plot)
        editor.setAttribute(C.Qt.WidgetAttribute.WA_DeleteOnClose)
        studio_windows.add(editor)
        editor.destroyed.connect(lambda: studio_windows.discard(editor))
        if os.environ.get("LABKIT_GUI_TEST_MODE") != "hidden":
            editor.show()
        return editor

    return open_plot_in_studio


def run_bundle(args):
    from bundle_manifest import MANIFEST_NAME, verify_payload
    try:
        manifest = decode_manifest((ROOT / MANIFEST_NAME).read_bytes())
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read bundle manifest: {error}") from error
    apps = manifest["apps"]
    if args.package or args.package_request or args.update or args.release or args.with_runtime or args.output_dir:
        raise ValueError("Packaging and updates are available from the source or standalone Launcher")
    if args.app and args.app not in apps:
        raise ValueError(f"App is not in this build: {args.app}. Use --list to see available Apps.")
    if args.managed_runtime and manifest.get("embeddedRuntime", {}).get("target") != "macos-arm64":
        raise ValueError("Managed fallback requires a macOS ARM64 Runtime archive")
    if args.prepare and "embeddedRuntime" in manifest and not args.managed_runtime:
        verify_payload(manifest, lambda name: (ROOT / name).open("rb"), include_runtime=False)
        print("This archive includes its Python environment.")
        return 0
    if not (args.check or args.list or args.version or args.prepared):
        verify_payload(manifest, lambda name: (ROOT / name).open("rb"), include_runtime=False)
        return prepare_bundle(manifest, args.app, all_apps=args.prepare, managed_runtime=args.managed_runtime)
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

    app = workbench_application()
    selected = args.app
    if selected is None and len(apps) == 1:
        selected, = apps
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
        return prepare_bundle(manifest, selected, managed_runtime=args.managed_runtime)
    window = open_app(apps[selected], open_plot_in_studio=studio_plot_opener(apps))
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
    action.add_argument("--package-request", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--result-file", type=Path, help=argparse.SUPPRESS)
    action.add_argument("--prepare", action="store_true", help="prepare the build environment or all bundled Apps")
    parser.add_argument("--with-runtime", action="store_true", help="include host-matched Python")
    parser.add_argument("--output-dir", type=Path, help="choose a folder for the archive")
    parser.add_argument("--update", action="store_true", help="check and install the latest official build")
    parser.add_argument("--release", type=str, help="use an exact official release, such as v10.0.0")
    parser.add_argument("--gui-ready", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--managed-runtime", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--prepared", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--pick", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.release and not RELEASE_TAG.fullmatch(args.release):
        parser.error("Expected a release tag in vX.Y.Z form")
    if args.prepare and args.app:
        parser.error("--prepare sets up all Apps. Run it without an App ID")
    package = args.package or args.package_request
    if (args.app and package or args.with_runtime and not args.package
            or args.output_dir and not package):
        parser.error("Packaging options require a package action without a positional App")
    if args.package_request and not (args.output_dir and args.result_file):
        parser.error("Use --package-request together with --output-dir and --result-file")
    if args.result_file and not args.package_request:
        parser.error("Use --result-file with --package-request")
    try:
        if (ROOT / "manifest.json").is_file():
            return run_bundle(args)
        if (BUILDER / "package_labkit_app.py").is_file() and (ROOT / "apps").is_dir():
            return run_source(args)
        if package:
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
        parser.exit(2, f"LabKit: {error}\n")
    except (OSError, KeyError, EOFError, BadZipFile) as error:
        parser.exit(1, f"LabKit: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
