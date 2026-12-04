"""Verify all discovered public Apps together in an isolated source archive."""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from package_labkit_app import public_app_candidates

TOOL = Path(__file__).resolve().parents[1]
PROBE = """
from PySide6.QtWidgets import QApplication
from launcher import ROOT, decode_manifest, open_app

qt = QApplication([])
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
for app, entry in manifest["apps"].items():
    window = open_app(entry)
    assert not window.isVisible() and window.close(), app
    qt.processEvents()
    print(f"PASS hidden public source bundle startup and close: {app}", flush=True)
"""


def verify():
    expected_count = len(public_app_candidates())
    with TemporaryDirectory(prefix="LabKit all public source ") as folder:
        stage = Path(folder)
        subprocess.run([sys.executable, str(TOOL / "package_labkit_app.py"), "--all-public", "--mat-objects",
                        "--bundle-label", "ALL-PUBLIC", "--output-dir", str(stage)], cwd=stage, check=True)
        archive, = stage.glob("*.zip")
        with ZipFile(archive) as container:
            container.extractall(stage)
        bundle, = (path for path in stage.iterdir() if path.is_dir())
        manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
        assert len(manifest["apps"]) == expected_count, (expected_count, sorted(manifest["apps"]))

        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONDONTWRITEBYTECODE="1")
        for key in ("PYTHONPATH", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_NO_SYNC"):
            env.pop(key, None)
        runtime = bundle / ".venv"
        executable = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if platform.system() == "Linux" and platform.machine() == "aarch64":
            # The locked MAT object group needs a source build on Linux ARM64.
            groups = sorted({group for entry in manifest["apps"].values() for group in entry["dependencyGroups"]})
            version = (bundle / ".python-version").read_text(encoding="ascii").strip()
            requirements = stage / "requirements.txt"
            subprocess.run(["uv", "venv", "--python", version, str(runtime)], cwd=bundle, env=env, check=True)
            with requirements.open("wb") as stream:
                subprocess.run(["uv", "export", "--locked", "--no-emit-project",
                                *(arg for group in groups for arg in ("--group", group))],
                               cwd=bundle, env=env, stdout=stream, check=True)
            subprocess.run(["uv", "pip", "install", "--python", str(executable), "--require-hashes",
                            "--build-constraint", "mat-io-build-constraints.txt", "-r", str(requirements)],
                           cwd=bundle, env=env, check=True)
            env["UV_NO_SYNC"] = "1"

        launcher = (["pwsh", "-NoProfile", "-File", str(bundle / "launch.ps1")] if os.name == "nt"
                    else ["sh", str(bundle / "launch.sh")])
        subprocess.run([*launcher, "--check"], cwd=stage, env=env, check=True)
        listed = subprocess.check_output([*launcher, "--list"], cwd=stage, env=env, text=True)
        assert [line.split()[0] for line in listed.splitlines()] == sorted(manifest["apps"])
        subprocess.run([str(executable), "-E", "-s", "-B", "-c", PROBE], cwd=bundle, env=env, check=True)
        print(f"PASS {expected_count} Apps in one isolated uv-managed source archive")


if __name__ == "__main__":
    verify()
