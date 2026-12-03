"""Build by Launcher command from public and synthetic independent App roots."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

tool = Path(__file__).resolve().parents[1]
repository = tool.parents[1]
public = repository / "apps" / "electrochem" / "chrono_overlay"
environment = dict(os.environ)
environment.pop("LABKIT_PRIVATE_APP_ROOTS", None)


def build(*options, output, env=environment, valid=True):
    result = subprocess.run([sys.executable, str(tool / "package_probe.py"), *options,
                             "--output-dir", str(output)], env=env, check=valid, capture_output=True,
                            text=True)
    if not valid:
        assert result.returncode == 2, result.stderr
    return result


with TemporaryDirectory(prefix="LabKit App selection ") as folder:
    root = Path(folder)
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
                          .replace('AppId="chrono_overlay"', 'AppId="selection_fixture"'), encoding="utf-8")
    public_command = "labkit_CIC_app"
    first = root / "first"
    build("--app", public_command, "--app", command, "--private-root", str(independent), output=first)
    first_zip, = first.glob("*.zip")
    with ZipFile(first_zip) as bundle:
        manifest_name, = (name for name in bundle.namelist() if name.endswith("/manifest.json"))
        manifest = bundle.read(manifest_name)
        assert set(json.loads(manifest)["apps"]) == {"cic", "selection_fixture"}
        assert str(independent).encode() not in manifest
    second = root / "second"
    env = {**environment, "LABKIT_PRIVATE_APP_ROOTS": str(independent / "apps")}
    build("--app", public_command, "--app", command, output=second, env=env)
    second_zip, = second.glob("*.zip")
    assert first_zip.read_bytes() == second_zip.read_bytes()
    hidden = app / "private"
    hidden.mkdir()
    (hidden / "labkit_HiddenFixture_app.m").touch()
    error = build("--app", "labkit_HiddenFixture_app", output=first, env=env, valid=False)
    assert "No App entry point" in error.stderr
    shutil.copytree(public, independent / "apps" / "duplicate")
    error = build("--app", "labkit_ChronoOverlay_app", output=first, env=env, valid=False)
    assert "Multiple App entry points" in error.stderr
print("PASS App command selection, independent roots, hidden entries and ambiguous commands")
