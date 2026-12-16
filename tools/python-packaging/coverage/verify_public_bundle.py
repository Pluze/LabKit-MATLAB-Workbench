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
PROBE = r"""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import numpy as np

sys.path.insert(0, "..")
from PySide6 import QtCore, QtGui, QtWidgets as W
from launcher import ROOT, decode_manifest, open_app, studio_plot_opener
from workbench import Axis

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
    for node in document["nodes"]:
        config = node["Configuration"]
        if node["Kind"] == "group" and config["Title"]:
            heading = window.findChild(W.QLabel, node["Id"] + ".heading")
            assert heading is not None and heading.text() == config["Title"], (app, node["Id"])
        if node["Kind"] == "field" and config["Kind"] == "logical":
            checkbox = window.controls[node["Id"]]
            assert isinstance(checkbox, W.QCheckBox) and checkbox.toolTip() == config["Label"], (app, node["Id"])
        if node["Kind"] == "field" and config["Kind"] == "readonly":
            readout = window.controls[node["Id"]]
            assert isinstance(readout, W.QPlainTextEdit) and readout.isReadOnly(), (app, node["Id"])
            readout.selectAll()
            assert readout.textCursor().hasSelection() == bool(readout.toPlainText()), (app, node["Id"])
            cursor = readout.textCursor()
            cursor.clearSelection()
            readout.setTextCursor(cursor)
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
        brand = sidebar.findChild(W.QWidget, "workbenchBrand")
        pane = sidebar.findChild(W.QWidget, "workbenchControlPane")
        footer = sidebar.findChild(W.QLabel, "labkitAppFooter")
        policy = document["layoutPolicy"]
        origin = QtCore.QPoint()
        assert brand.height() == sum(policy[key] for key in ("HeaderTopInset", "HeaderContentHeight", "HeaderBottomGap"))
        assert pane.mapTo(window, origin).y() == brand.height(), app
        assert pane.layout().contentsMargins().top() == 0, app
        assert footer.mapTo(window, origin).y() == height - 22 and footer.height() == 22, app
        assert window.status.isHidden(), app
        if app == "image_enhance":
            files = window.findChild(W.QWidget, "sourceImages")
            assert files.height() == policy["EmptyFileListHeight"], (width, files.height())
        if workspace is not None:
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
        linked = root["Configuration"].get("LinkedPages")
        task_pages = (len(tabs) > 1 or linked) and tabs == control_nodes
        assert window.pages.count() == (len(tabs) if task_pages else 0), app
        navigation_width = None
        for i, tab in enumerate(tabs if task_pages else []):
            button = window.findChild(W.QPushButton, tab["Id"] + ".navigate")
            assert button is not None, (app, tab["Id"])
            assert button.height() == policy["ButtonHeight"] >= 48, (app, tab["Id"], button.height())
            if navigation_width is None:
                navigation_width = button.width()
            assert abs(button.width() - navigation_width) <= 1, (app, tab["Id"], button.width())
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
                target = tabs[i]["Id"] if linked else page
                view = window.findChild(W.QPushButton, target + ".navigate")
                assert view is not None, (app, page)
                view.click()
                rendered = views.currentWidget()
                assert rendered.objectName() == page, (app, page)
                config = nodes[page]["Configuration"]
                if app == "eis" and page == "overviewPage":
                    qt.processEvents()
                    window.render(image)
                    controls = rendered.findChild(W.QWidget, "frequencyActions")
                    recommend = controls.findChild(W.QPushButton, "recommendFrequency")
                    reset = controls.findChild(W.QPushButton, "resetFrequency")
                    assert recommend.y() == 4 and recommend.height() == policy["ButtonHeight"]
                    assert reset.x() - recommend.x() - recommend.width() == policy["ButtonGap"]
                if app == "mark10_monitor" and page == "recordingPage":
                    qt.processEvents()
                    window.render(image)
                    row = rendered.findChild(W.QWidget, "analysisTimeControls")
                    start = window.controls["analysisStart"]
                    end = window.controls["analysisEnd"]
                    reset = row.findChild(W.QPushButton, "resetTimeRange")
                    caption = row.findChild(W.QLabel, "analysisEnd_label")
                    inset = policy["WorkspaceGroupVerticalInset"]
                    assert row.height() == policy["ButtonHeight"] + 2 * inset
                    for control in (start, end, reset):
                        bounds = (width, control.objectName(), control.size().toTuple())
                        assert control.height() == row.height() - 2 * inset, bounds
                        assert control.mapTo(row, origin).y() == inset, bounds
                    expected_width = policy["InlineFormLabelCharacterWidth"] * len(caption.text())
                    assert caption.width() == expected_width < policy["StyledFormLabelWidth"]
                if app == "eis" and page == "customPage":
                    panel = rendered.findChild(W.QScrollArea, "customView")
                    qt.processEvents()
                    window.render(image)
                    plot, options = panel.panels
                    if width == 1100:
                        assert panel.stacked and options.y() > plot.y(), app
                        assert panel.verticalScrollBar().maximum() > 0, app
                    else:
                        assert not panel.stacked and options.x() > plot.x(), app
                if config["Heading"]:
                    heading = rendered.findChild(W.QLabel, page + ".heading")
                    assert heading.text() == config["Heading"] and heading.height() == 28, (app, page)
                    assert heading.font().bold() and heading.font().pixelSize() == 20, (app, page)
                    assert rendered.layout().contentsMargins().left() == document["layoutPolicy"]["OuterInset"]
                    children = [nodes[child] for child in nodes[page]["ChildIds"]]
                    if len(children) > 1:
                        grid = rendered.layout().itemAt(1).widget().layout()
                        for row, child in enumerate(children):
                            if child["Kind"] == "plotArea":
                                expected = 128 if child["Configuration"]["Layout"] == "single" else 100
                                assert grid.stretch(row) == expected, (app, page, child["Id"])
            if linked:
                assert len(tabs) == views.count(), app
                continue
            buttons = [window.findChild(W.QPushButton, page + ".navigate") for page in node["PageIds"]]
            assert all(button and button.isVisibleTo(window) and button.height() >= 48 for button in buttons), app
            buttons[0].click()
            assert buttons[0].isChecked(), app
            assert views.currentWidget().objectName() == node["PageIds"][0], app
    for node in document["nodes"]:
        config = node["Configuration"]
        if node["Kind"] == "field" and config["Kind"] in ("choice", "numeric", "text"):
            field = window.controls[node["Id"]]
            minimum_height = policy["FieldHeight"]
            assert field.minimumHeight() >= minimum_height, (app, node["Id"])
        if node["Kind"] != "slider":
            continue
        slider = window.controls[node["Id"]]
        field_height = document["layoutPolicy"]["FieldHeight"]
        assert slider.height() == document["layoutPolicy"]["SliderHeight"], (app, node["Id"])
        if config["ShowValue"]:
            entry = window.findChild(W.QDoubleSpinBox, node["Id"] + "_entry")
            assert (entry.width(), entry.height()) == (92, field_height), (app, node["Id"])
        elif config["LabelPosition"] == "top":
            caption = window.findChild(W.QLabel, node["Id"] + "_label")
            assert caption.height() == 22, (app, node["Id"])
    if app == "rhs_preview":
        workbench = next(node for node in document["nodes"] if node["Kind"] == "workbench")
        assert workbench["Configuration"]["HeaderAction"] == "refreshPreviewWindow"
        zoom = window.findChild(W.QPushButton, "zoomToRoiWindow")
        reset = window.findChild(W.QPushButton, "resetWorkflow")
        assert reset.y() == zoom.y() and reset.x() > zoom.x()
    if app == "batch_crop":
        final_action = "useImageYCenter"
        button = window.findChild(W.QPushButton, final_action)
        action_grid = button.parentWidget().layout()
        _, first_column, _, column_span = action_grid.getItemPosition(action_grid.indexOf(button))
        assert first_column == 0 and column_span == 2, (app, final_action)
    if app == "eis":
        window.findChild(W.QPushButton, "filesAnalysis.navigate").click()
        window.render(image)
        sections = window.findChild(W.QSplitter, "filesAnalysis.sectionSplitter")
        initial = sections.sizes()
        assert initial[1] == 40 and initial[3] == 40, initial
        handle = sections.handle(2)
        point = QtCore.QPointF(20, 12)
        button = QtCore.Qt.MouseButton.LeftButton
        none = QtCore.Qt.MouseButton.NoButton
        for phase, offset, pressed, held in (
            (QtCore.QEvent.Type.MouseButtonPress, 0, button, button),
            (QtCore.QEvent.Type.MouseMove, 60, none, button),
            (QtCore.QEvent.Type.MouseButtonRelease, 60, button, none),
        ):
            event = QtGui.QMouseEvent(phase, point, point + QtCore.QPointF(0, offset),
                                      pressed, held, QtCore.Qt.KeyboardModifier.NoModifier)
            qt.sendEvent(handle, event)
        resized = sections.sizes()
        assert resized == [initial[0], 100, initial[2], initial[3]], (initial, resized)
        window.findChild(W.QPushButton, "appearance.navigate").click()
        window.findChild(W.QPushButton, "filesAnalysis.navigate").click()
        assert sections.sizes() == resized
        print("PASS compact EIS note rows and independent section resizing", flush=True)
    slider_id = {"batch_crop": "cropWidth", "eis": "lineWidth"}.get(app)
    if slider_id:
        slider = window.controls[slider_id]
        changes = []
        window.committed.connect(lambda node_id, value: changes.append(value) if node_id == slider_id else None)
        start = slider.value()
        slider.setSliderDown(True)
        slider.setSliderPosition(start + 1)
        assert len(changes) == int(app == "eis"), (app, changes)
        slider.setSliderPosition(start + 2)
        if app == "batch_crop":
            assert not changes
            entry = window.findChild(W.QDoubleSpinBox, slider_id + "_entry")
            assert entry.value() == start + 3
        slider.setSliderDown(False)
        assert changes and slider.value() == start + 2, (app, changes, slider.value())
        count = len(changes)
        slider.triggerAction(W.QAbstractSlider.SliderAction.SliderSingleStepAdd)
        assert len(changes) == count + 1, (app, changes)
        if app == "batch_crop":
            from PySide6.QtTest import QSignalSpy

            entry = window.findChild(W.QDoubleSpinBox, slider_id + "_entry")
            count = len(changes)
            entry.stepBy(1)
            entry.stepBy(1)
            entry.stepBy(1)
            assert len(changes) == count + 1, changes
            latest = entry.value()
            committed = QSignalSpy(window.committed)
            assert committed.wait(2500), changes
            assert changes[count:] == [latest - entry.singleStep() * 2, latest], changes
    assert window.close(), app
    qt.processEvents()
    print(f"PASS hidden public App light appearance and declared navigation: {app}", flush=True)

if {"ttest_wizard", "figure_studio"} <= manifest["apps"].keys():
    # Exercise the real archive action and the MATLAB-authored Figure Studio
    # startup path. Substitute only selection of the synthetic input file.
    windows = []
    open_studio = studio_plot_opener(manifest["apps"])
    def transfer(snapshot):
        editor = open_studio(snapshot)
        windows.append(editor)
        return editor

    ttest = open_app(manifest["apps"]["ttest_wizard"], open_plot_in_studio=transfer)
    with TemporaryDirectory(prefix="LabKit cross-App plot ") as directory:
        observations = Path(directory) / "observations.csv"
        observations.write_text("Reference,Treatment\n1.2,1.8\n1.4,1.7\n1.3,2\n1.5,1.9\n,1.6\n", encoding="utf-8")
        ttest.file_panels.picker = lambda _: [str(observations)]
        diagnostics = ttest.tools_button.menu().actions()[-1].menu()
        log_action = diagnostics.actions()[0]
        log_action.trigger()
        viewer = ttest.log_viewer
        assert viewer and not viewer.isVisible()
        assert viewer.windowTitle() == "T-Test Wizard — Session Log"
        assert viewer.table.columnCount() == 4 and viewer.table.rowCount() >= 2
        log_action.trigger()
        assert viewer is ttest.log_viewer
        assert viewer.trace.text() == "Enable TRACE"
        viewer.trace.click()
        ttest.findChild(W.QPushButton, "sourceFile_ChooseLabel").click()
        viewer.findChild(W.QPushButton, "labkitSessionLogRefresh").click()
        selected = next(row for row, event in enumerate(viewer.events) if event.name == "callback.completed")
        viewer.table.selectRow(selected)
        assert "Event: callback.completed" in viewer.detail.toPlainText()
        viewer.copy.click()
        assert W.QApplication.clipboard().text() == viewer.detail.toPlainText()
        viewer.level.setCurrentText("INFO")
        assert viewer.events and all(event.severity not in ("debug", "trace") for event in viewer.events)
        viewer.trace.click()
        assert {"trace.enabled", "trace.disabled"} <= {event.name for event in viewer.events}
        viewer.reject()
        assert ttest.log_viewer is None and not ttest.session_log.trace_enabled
        print("PASS packaged Session Log filters events, copies structured details, and enables TRACE on request")
        table = ttest.findChild(W.QTableWidget, "sourceGrid")
        for column, last_row in ((0, 4), (1, 5)):
            chosen = QtCore.QItemSelection(table.model().index(1, column), table.model().index(last_row, column))
            table.selectionModel().select(chosen, QtCore.QItemSelectionModel.SelectionFlag.ClearAndSelect)
            ttest.findChild(W.QPushButton, "captureGroup").click()
        ttest.findChild(W.QPushButton, "runComparisons").click()
        assert ttest.project["results"]["current"][0]["ok"]
        axis = ttest.findChild(W.QWidget, "resultPlot").findChild(Axis, "main")
        axis.plot_view.zoom(.5, .5, 1)
        viewport = axis.plot_view.viewport
        menu = axis.plot_menu()
        next(action for action in menu.actions() if action.text() == "Send this plot to Studio").trigger()
        studio, = windows
        assert not studio.isVisible()
        imported = studio.state["session"]["cache"]
        assert imported["currentSource"] == "Imported plot"
        plot = imported["plotData"]
        np.testing.assert_allclose(plot["axes"]["xLim"], viewport[:2])
        np.testing.assert_allclose(plot["axes"]["yLim"], viewport[2:])
        assert {"bar", "errorbar", "line", "text"} <= {item["type"] for item in plot["objects"]}
        diagnostic_menu = next(action.menu() for action in menu.actions() if action.text() == "Plot diagnostics")
        diagnostic_menu.actions()[0].trigger()
        assert len(windows) == 2 and not windows[1].isVisible()
        assert any(event.name == "plots.studio_profile" for event in ttest.session_log.snapshot())
        assert any(event.name == "plots.studio_profile" for event in windows[1].session_log.snapshot())
        assert windows[1].close()
        next(action for action in menu.actions() if action.text() == "Open axes in new figure").trigger()
        detached, = (widget for widget in qt.topLevelWidgets() if widget.objectName() == "labkitAxesPopout")
        copied = detached.findChild(Axis)
        assert not detached.isVisible()
        np.testing.assert_allclose(copied.plot_view.viewport, viewport)
        base_font = copied.graphics_snapshot(copied)["FontSize"]
        original_font = axis.graphics_snapshot(axis)["FontSize"]
        tools = {button.text(): button for button in detached.findChildren(W.QPushButton)}
        tools["Font +"].click()
        assert copied.graphics_snapshot(copied)["FontSize"] == base_font + 1
        assert axis.graphics_snapshot(axis)["FontSize"] == original_font
        assert ttest.close()
        tools["Axes +"].click()
        assert copied.plot_view.spec.axis_stroke_width > axis.plot_view.spec.axis_stroke_width
        assert detached.close()
        # The Studio session remains usable after the source workbench closes.
        studio.resize(1100, 720)
        studio.layout().setGeometry(studio.rect())
        image = QtGui.QPixmap(studio.size())
        studio.render(image)
        assert not image.isNull() and studio.state["session"]["cache"]["currentSource"] == "Imported plot"
        numeric = studio.controls["xMin"]
        previous = numeric.value()
        assert numeric.text() == format(previous, ".4g")
        qt.sendEvent(numeric, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusIn))
        assert float(numeric.text()) == previous
        literal = "5.833333333334561e-1"
        numeric.lineEdit().setText(literal)
        qt.sendEvent(numeric, QtGui.QFocusEvent(QtCore.QEvent.Type.FocusOut))
        assert numeric.value() == float(literal)
        assert float(studio.project["annotations"]["limitOverrides"]["xLim"][0]) == float(literal)
        assert numeric.text() == format(float(literal), ".4g")
        assert studio.close()
    print("PASS extracted archive transfers the plotted data and viewport to an independent Figure Studio")
    print("PASS packaged numeric field presents native precision and submits the full scientific-notation value")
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

        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", LABKIT_GUI_TEST_MODE="hidden", PYTHONDONTWRITEBYTECODE="1")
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
