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
import json
import sys
sys.path.insert(0, "..")
from PySide6 import QtGui, QtWidgets as W
from launcher import ROOT, decode_manifest, open_app

qt = W.QApplication([])
qt.setStyle("Fusion")
dark = qt.palette()
for role in (QtGui.QPalette.ColorRole.Window, QtGui.QPalette.ColorRole.Base,
             QtGui.QPalette.ColorRole.Button):
    dark.setColor(role, QtGui.QColor("#202020"))
manifest = decode_manifest((ROOT / "manifest.json").read_bytes())
for app, entry in manifest["apps"].items():
    qt.setPalette(dark)
    document = json.loads((ROOT / entry["declaration"]).read_text(encoding="utf-8"))
    window = open_app(entry)
    assert window.palette().color(QtGui.QPalette.ColorRole.Window).lightness() > 230, app
    assert window.findChild(W.QPushButton, "labkitToolsButton").menu().actions(), app
    for width, height in [(1440, 900), (1100, 720)]:
        window.resize(width, height)
        window.layout().setGeometry(window.rect())
        image = QtGui.QPixmap(window.size())
        window.render(image)
        assert not image.isNull() and not window.isVisible(), (app, width, height)
        root = next(node for node in document["nodes"] if node["Kind"] == "workbench")
        nodes = {node["Id"]: node for node in document["nodes"]}
        control_nodes = [nodes[item] for item in root["ChildIds"]
                         if nodes[item]["Kind"] != "workspace" and item != root["Configuration"]["HeaderAction"]]
        sidebar = window.findChild(W.QWidget, "workbenchSidebar")
        workspace = window.findChild(W.QWidget, "workbenchWorkspace")
        if workspace is not None:
            policy = document["layoutPolicy"]
            assert sidebar.width() >= policy["MinimumControlPaneWidth"], (app, width, sidebar.width())
            assert workspace.width() >= policy["MinimumWorkspaceWidth"], (app, width, workspace.width())
            splitter = sidebar.parentWidget()
            widths = splitter.sizes()
            splitter.moveSplitter(0, 1)
            assert sidebar.width() >= policy["MinimumControlPaneWidth"], (app, width, sidebar.width())
            splitter.moveSplitter(width, 1)
            assert workspace.width() >= policy["MinimumWorkspaceWidth"], (app, width, workspace.width())
            splitter.setSizes(widths)
        for scroll in sidebar.findChildren(W.QScrollArea):
            base = scroll.viewport().palette().color(QtGui.QPalette.ColorRole.Base)
            assert base.lightness() > 230, (app, width, scroll.objectName(), base.name())
        tabs = [node for node in control_nodes if node["Kind"] == "tab"]
        task_pages = len(tabs) > 1 and tabs == control_nodes
        assert window.pages.count() == (len(tabs) if task_pages else 0), app
        for i, tab in enumerate(tabs if task_pages else []):
            button = window.findChild(W.QPushButton, tab["Id"] + ".navigate")
            assert button is not None, (app, tab["Id"])
            button.click()
            assert button.isChecked(), (app, tab["Id"])
            window.render(image)
            current = window.pages.currentWidget()
            assert current.viewport().palette().color(QtGui.QPalette.ColorRole.Base).lightness() > 230, (app, tab["Id"])
            assert window.pages.currentIndex() == i, (app, tab["Id"])
            if len(tab["ChildIds"]) > 1:
                divider = current.findChild(W.QSplitter, tab["Id"] + ".sectionSplitter")
                assert divider is not None and divider.count() == len(tab["ChildIds"]), (app, tab["Id"])
                assert not divider.childrenCollapsible(), (app, tab["Id"])
        for node in document["nodes"]:
            if node["Kind"] != "workspace" or not node["PageIds"]:
                continue
            views = window.findChild(W.QTabWidget, node["Id"])
            assert views.count() == len(node["PageIds"]), app
            for i, page in enumerate(node["PageIds"]):
                view = window.findChild(W.QPushButton, page + ".navigate")
                assert view is not None, (app, page)
                view.click()
                assert views.currentWidget().objectName() == page, (app, page)
            selector = window.findChild(W.QComboBox, node["Id"] + ".choosePage")
            assert selector is not None and selector.count() == views.count(), app
            selector.activated.emit(0)
            assert views.currentWidget().objectName() == node["PageIds"][0], app
    assert window.close(), app
    qt.processEvents()
    print(f"PASS hidden public App light appearance and declared navigation: {app}", flush=True)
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

        if os.name == "nt":
            launcher = [os.environ["COMSPEC"], "/d", "/c", "launch.cmd"]
            launch_cwd = bundle
        else:
            name = "launch.command" if sys.platform == "darwin" else "launch.sh"
            launcher = ["sh", str(bundle / name)]
            launch_cwd = stage
        subprocess.run([*launcher, "--check"], cwd=launch_cwd, env=env, check=True)
        listed = subprocess.check_output([*launcher, "--list"], cwd=launch_cwd, env=env, text=True)
        assert [line.split()[0] for line in listed.splitlines()] == sorted(manifest["apps"])
        subprocess.run([*launcher, "--prepare"], cwd=launch_cwd, env=env, check=True)
        subprocess.run([str(executable), "-E", "-s", "-B", "-c", PROBE], cwd=bundle / "app", env=env, check=True)
        print(f"PASS {expected_count} Apps in one isolated uv-managed source archive")


if __name__ == "__main__":
    verify()
