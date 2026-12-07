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
import sys
sys.path.insert(0, "..")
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
        runtime = bundle / "app" / ".venv"
        executable = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if platform.system() == "Linux" and platform.machine() == "aarch64":
            # Exercise the launcher from a cold wheel cache, independently of the builder.
            env["UV_CACHE_DIR"] = str(stage / "runtime-cache")

        launcher = (["pwsh", "-NoProfile", "-File", str(bundle / "launch.ps1")] if os.name == "nt"
                    else ["sh", str(bundle / "launch.sh")])
        subprocess.run([*launcher, "--check"], cwd=stage, env=env, check=True)
        listed = subprocess.check_output([*launcher, "--list"], cwd=stage, env=env, text=True)
        assert [line.split()[0] for line in listed.splitlines()] == sorted(manifest["apps"])
        subprocess.run([*launcher, "--prepare"], cwd=stage, env=env, check=True)
        subprocess.run([str(executable), "-E", "-s", "-B", "-c", PROBE], cwd=bundle / "app", env=env, check=True)
        print(f"PASS {expected_count} Apps in one isolated uv-managed source archive")


if __name__ == "__main__":
    verify()
