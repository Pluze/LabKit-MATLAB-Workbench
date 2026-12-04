"""Assemble a host-matched runtime using uv's Python and lock."""
import csv
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
import platform
import shutil
import subprocess
import tomllib

PYTHON = "3.14.4"
MAT_OBJECTS_PYTHON = "3.13.18"
HOST_TARGETS = {
    ("Darwin", "arm64"): ("macos-arm64", "macos-aarch64-none"),
    ("Linux", "aarch64"): ("linux-arm64", "linux-aarch64-gnu"),
    ("Linux", "x86_64"): ("linux-x64", "linux-x86_64-gnu"),
    ("Windows", "AMD64"): ("windows-x64", "windows-x86_64-none"),
}
RELEASE_ARCHIVE_LABELS = {
    "macos-arm64": "macOS-arm64",
    "linux-arm64": "Linux-arm64",
    "linux-x64": "Linux-x64",
    "windows-x64": "Windows-x64",
}


def locked_versions(project, groups):
    """Resolve the selected lock closure without requiring installed distributions."""
    lock = tomllib.loads((project / "uv.lock").read_text(encoding="utf-8"))
    packages = {}
    for package in lock["package"]:
        packages.setdefault(package["name"], []).append(package)
    roots = [package for candidates in packages.values() for package in candidates
             if package["source"] == {"virtual": "."}]
    if len(roots) != 1:
        raise ValueError("The target lock must describe exactly one local project")
    root, = roots
    group_entries = root.get("dev-dependencies", {})
    pending = list(root.get("dependencies", ()))
    for group in groups:
        if group not in group_entries:
            raise ValueError(f"Target uv.lock is missing dependency group {group}")
        pending.extend(group_entries[group])

    selected = {}
    while pending:
        dependency = pending.pop()
        name = dependency["name"]
        if name in selected:
            continue
        candidates = packages.get(name, ())
        if len(candidates) != 1:
            raise ValueError(f"Expected one locked version for target package {name}")
        package, = candidates
        selected[name] = package["version"]
        # A source archive can run on any supported host. Retain the union of
        # locked license material while uv applies platform markers at install.
        pending.extend(package.get("dependencies", ()))

    return {"PySide6-Essentials" if name == "pyside6-essentials" else name: version
            for name, version in sorted(selected.items())}


def locked_distributions(versions):
    """Locate matching installed distributions for packaging and license collection."""
    wheels = {}
    for name, version in versions.items():
        try:
            wheel = distribution(name)
        except PackageNotFoundError as error:
            raise ValueError(f"Builder is missing locked target package {name}=={version}") from error
        if wheel.version != version:
            raise ValueError(f"Builder has {name}=={wheel.version}; target uv.lock requires {version}")
        wheels[name] = wheel
    return wheels


def runtime_entrypoint(version, target=None):
    if target == "windows-x64":
        return "runtime/python.exe"
    return f"runtime/bin/python{version.rsplit('.', 1)[0]}"


def runtime_target():
    host = (platform.system(), platform.machine())
    if host not in HOST_TARGETS:
        raise ValueError(f"Bundled Python is unavailable for {host[0]} {host[1]}")
    return HOST_TARGETS[host]


def prepare_runtime(project, staging, *, locked_names, groups=(), version=PYTHON):
    target, uv_platform = runtime_target()
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("uv is required to assemble the bundled runtime")
    executable = f"python{version.rsplit('.', 1)[0]}"
    managed = staging / "managed"
    python_request = f"cpython-{version}-{uv_platform}"
    subprocess.run([uv, "python", "install", python_request, "--no-bin", "--install-dir", str(managed)], check=True)
    interpreter = managed / python_request
    runtime = staging / "runtime"
    interpreter.rename(runtime)
    python = staging / runtime_entrypoint(version, target)
    if target == "windows-x64":
        site_packages = runtime / "Lib" / "site-packages"
    else:
        normalize_interpreter(runtime, interpreter, target, executable)
        site_packages = runtime / "lib" / executable / "site-packages"
    if not python.is_file() or not site_packages.is_dir():
        raise ValueError(f"Bundled Python installation has an unexpected layout for {target}")
    requirements = staging / "requirements.txt"
    group_options = [argument for group in groups for argument in ("--group", group)]
    with requirements.open("wb") as stream:
        subprocess.run([uv, "export", "--locked", "--no-dev", "--no-emit-project", *group_options],
                       cwd=project, stdout=stream, check=True)
    wheel_policy = ["--only-binary", ":all:"]
    if target == "linux-arm64" and "mat-objects" in groups:
        # The pinned release has no Linux ARM64 wheel. Build only that dependency.
        wheel_policy = ["--no-binary", "mat-io", "--build-constraint",
                        str(Path(__file__).with_name("mat-io-build-constraints.txt"))]
        wheel_policy += [option for name in locked_names if name != "mat-io"
                         for option in ("--only-binary", name)]
    subprocess.run([uv, "pip", "install", "--python", str(python), "--target", str(site_packages),
                    "--require-hashes", *wheel_policy, "-r", str(requirements)], check=True)
    # Wheel entry scripts are unused and may contain staging-relative shebangs.
    script_folders = [name for name in ("bin", "Scripts") if (site_packages / name).is_dir()]
    if script_folders:
        for name in script_folders:
            shutil.rmtree(site_packages / name)
        prefixes = tuple(name + "/" for name in script_folders)
        for record in site_packages.glob("*.dist-info/RECORD"):
            with record.open(newline="", encoding="utf-8") as stream:
                rows = [row for row in csv.reader(stream) if not row[0].startswith(prefixes)]
            with record.open("w", newline="", encoding="utf-8") as stream:
                csv.writer(stream).writerows(rows)
    return runtime


def normalize_interpreter(runtime, original_prefix, target, executable):
    if target == "macos-arm64":
        dylib = runtime / "lib" / f"lib{executable}.dylib"
        subprocess.run(["install_name_tool", "-id", f"@rpath/lib{executable}.dylib", str(dylib)], check=True)
        subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", str(dylib)], check=True)
    configs = sorted((runtime / "lib" / executable).glob("_sysconfigdata_*.py"))
    if not configs:
        raise ValueError("Bundled Python installation is missing sysconfig data")
    for config in configs:
        content = config.read_text(encoding="utf-8").replace(str(original_prefix), "__LABKIT_RUNTIME_PREFIX__")
        if "__LABKIT_RUNTIME_PREFIX__" not in content:
            continue
        config.write_text(content + """
from pathlib import Path as _Path
_prefix = str(_Path(__file__).resolve().parents[2])
build_time_vars = {
    key: value.replace("__LABKIT_RUNTIME_PREFIX__", _prefix) if isinstance(value, str) else value
    for key, value in build_time_vars.items()
}
""", encoding="utf-8")
