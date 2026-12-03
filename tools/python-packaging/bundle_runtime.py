"""Assemble a host-matched runtime using uv's Python and lock."""
import csv
import platform
import shutil
import subprocess

PYTHON = "3.14.4"
MAT_OBJECTS_PYTHON = "3.13.18"
HOST_TARGETS = {
    ("Darwin", "arm64"): ("macos-arm64", "macos-aarch64-none"),
    ("Linux", "aarch64"): ("linux-arm64", "linux-aarch64-gnu"),
}


def runtime_target():
    host = (platform.system(), platform.machine())
    if host not in HOST_TARGETS:
        raise ValueError(f"Bundled Python is unavailable for {host[0]} {host[1]}")
    return HOST_TARGETS[host]


def prepare_runtime(project, staging, *, groups=(), version=PYTHON):
    target, uv_platform = runtime_target()
    uv = shutil.which("uv")
    if uv is None:
        raise ValueError("uv is required to assemble the bundled runtime")
    executable = f"python{version.rsplit('.', 1)[0]}"
    managed = staging / "managed"
    subprocess.run([uv, "python", "install", version, "--no-bin", "--install-dir", str(managed)], check=True)
    interpreter = managed / f"cpython-{version}-{uv_platform}"
    runtime = staging / "runtime"
    interpreter.rename(runtime)
    normalize_interpreter(runtime, interpreter, target, executable)
    python = runtime / "bin" / executable
    site_packages = runtime / "lib" / executable / "site-packages"
    requirements = staging / "requirements.txt"
    group_options = [argument for group in groups for argument in ("--group", group)]
    with requirements.open("wb") as stream:
        subprocess.run([uv, "export", "--locked", "--no-dev", "--no-emit-project", *group_options],
                       cwd=project, stdout=stream, check=True)
    subprocess.run([uv, "pip", "install", "--python", str(python), "--target", str(site_packages),
                    "--require-hashes", "--only-binary", ":all:", "-r", str(requirements)], check=True)
    # Wheel entry scripts are unused and may contain staging-relative shebangs.
    scripts = site_packages / "bin"
    if scripts.is_dir():
        shutil.rmtree(scripts)
        for record in site_packages.glob("*.dist-info/RECORD"):
            with record.open(newline="", encoding="utf-8") as stream:
                rows = [row for row in csv.reader(stream) if not row[0].startswith("bin/")]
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
