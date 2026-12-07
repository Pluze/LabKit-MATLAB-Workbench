"""Exercise the compiled Curvature workflow from an extracted package."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from apps.curvature.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis

application = W.QApplication([])
plan = json.loads(Path("apps/curvature/declaration.json").read_text())
with TemporaryDirectory(prefix="LabKit Curvature ") as directory:
    folder = Path(directory)
    source = folder / "source.png"
    image = G.QImage(100, 80, G.QImage.Format.Format_Grayscale8)
    image.fill(G.QColor(180, 180, 180))
    assert image.save(str(source))
    notices = []

    def dialog(operation, filters, default):
        assert operation == "chooseOutputFile"
        return Choice(str(folder / Path(default).name))

    window = declared_window(plan, ENTRIES, picker=lambda target: [str(source)],
                             dialog=dialog, notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), name
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    try:
        click("imageFile_ChooseLabel")
        click("startCurveEdit")
        axis = window.findChild(Axis, "image")
        axis.resize(800, 640)
        editor = axis.active_editor()
        assert editor is not None and editor.kind == "anchorPath"
        theta = np.linspace(.15 * np.pi, .85 * np.pi, 6)
        points = np.column_stack((50 + 24 * np.cos(theta), 48 + 24 * np.sin(theta)))
        for point in points:
            screen = editor.map_point(editor.area(), point, to_screen=True)
            left = C.Qt.MouseButton.LeftButton
            event = G.QMouseEvent(C.QEvent.Type.MouseButtonDblClick, screen, screen,
                                  left, left, C.Qt.KeyboardModifier.NoModifier)
            application.sendEvent(axis, event)
            assert not window.status.text(), window.status.text()
        project = window.state["project"]
        traced = project["annotations"]["curvePoints"]
        assert traced.shape == (6, 2)
        click("startCurveEdit")
        window.pages.setCurrentIndex(1)
        window.controls["densify"].click()
        click("fitCurvature")
        fit = window.state["project"]["results"]["fit"]
        assert fit["ok"]
        np.testing.assert_allclose([fit[key] for key in ("xc_px", "yc_px", "R_px")],
                                   [50., 48., 24.], rtol=0, atol=1e-6)
        click("exportCsv")
        click("exportOverlay")
        with (folder / "curvature_result.csv").open(newline="") as stream:
            row, = csv.DictReader(stream)
        assert row["RadiusUnit"] == "px" and row["CurvatureUnit"] == "1/px"
        np.testing.assert_allclose(float(row["Radius_px"]), fit["R_px"], rtol=1e-14)
        overlay = G.QImage(str(folder / "curvature_overlay.png"))
        assert overlay.dotsPerMeterX() == round(300 / .0254)
        click("fitCurvature")
        assert window.state["project"]["results"]["fit"]["R_px"] == fit["R_px"]
        assert not window.isVisible()
    finally:
        window.close()

print("PASS packaged Curvature trace, circle oracle, CSV and overlay PNG")
