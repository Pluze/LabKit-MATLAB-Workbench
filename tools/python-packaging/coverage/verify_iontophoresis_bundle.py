"""Compare the extracted workbench against native synthetic solves and geometry oracles."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtTest, QtWidgets as W

from apps.iontophoresis_design.compiled import ENTRIES
from callback_runtime import Choice
from declared_runtime import declared_window
from matlab_values import Text


def edit(key, value=None):
    widget = window.findChild(W.QWidget, key)
    if value is None:
        assert widget.isEnabled(), key
        widget.click()
    else:
        control = window.controls[key]
        if isinstance(control, W.QComboBox):
            assert control.findText(value) >= 0, (key, value)
            control.setCurrentText(value)
            control.textActivated.emit(value)
        else:
            if isinstance(control, W.QLineEdit):
                control.setText(value)
            else:
                control.setValue(value)
            control.editingFinished.emit()
    assert not notices and not window.status.text(), (key, notices, window.status.text())
    return window.state["session"]


def page(index, width=1440):
    window.pages.setCurrentIndex(index)
    window.resize(width, 960)
    window.layout().setGeometry(window.rect())
    image = G.QPixmap(window.size())
    window.render(image)
    assert not window.isVisible() and not image.isNull()
    workspace = next(node for node in document["nodes"] if node["Kind"] == "workspace")
    assert window.findChild(W.QTabWidget, workspace["Id"]).currentIndex() == index


def drag(target, start, finish):
    editor = window.interactions[target]
    def pixel(point):
        return editor.map_point(editor.area(), point, to_screen=True).toPoint()
    button = C.Qt.MouseButton.LeftButton
    QtTest.QTest.mousePress(editor.axis, button, pos=pixel(start))
    QtTest.QTest.mouseMove(editor.axis, pixel(finish))
    QtTest.QTest.mouseRelease(editor.axis, button, pos=pixel(finish))
    assert not window.status.text(), window.status.text()
    return window.state["session"]


def compare(result, expected):
    # Native R2026a solve of two 4 mm squares centered at (+/-6,0), 2 mm grid.
    # Krylov stopping residuals are 1e-10 (field) and 1e-9 (transport).
    # Allow amplification in field gradients and rounding of stored single frames.
    current, voltage, field, dose, peak = expected
    np.testing.assert_allclose(result["resistanceOhm"], 7773.512086810169, rtol=1e-8)
    np.testing.assert_allclose(result["padMA"].ravel(), [current, -current], atol=1e-8)
    np.testing.assert_allclose(result["voltage"], voltage, rtol=1e-8)
    np.testing.assert_allclose(result["field"].max(), field, rtol=1e-7)
    sweat = result["sweat"]
    np.testing.assert_allclose(sweat["deliveredMG"].ravel(), dose, rtol=1e-7)
    np.testing.assert_allclose(sweat["rateDensity"].max(), peak, rtol=1e-6)
    np.testing.assert_allclose((sweat["retainedMG"] + sweat["clearedMG"]).ravel(), sweat["deliveredMG"].ravel(), rtol=1e-5)


app = W.QApplication([])
document = json.loads(Path("apps/iontophoresis_design/declaration.json").read_text(encoding="utf-8"))
notices = []
with TemporaryDirectory() as folder:
    path = Path(folder) / "board.dxf"
    window = declared_window(document, ENTRIES, dialog=lambda *_: Choice(Text(str(path))),
                             notice=lambda *args: notices.append(args))
    try:
        page(1)
        edit("boardTool", "Draw")
        state = drag("boardMarkers", (310, 310), (510, 510))
        assert len(state["boardFrame"]["points"]) == 1
        edit("boardTool", "Move")
        state = drag("boardMarkers", (430, 430), (480, 460))
        np.testing.assert_allclose(state["boardFrame"]["points"][0], [460, 440], atol=5)
        edit("undoBoard")
        edit("redoBoard")
        edit("clearBoard")
        edit("width", 4.)
        edit("height", 4.)
        edit("boardTool", "Measure")
        state = drag("boardMarkers", (310, 310), (510, 310))
        np.testing.assert_allclose(np.linalg.norm(np.diff(state["rulerMM"], axis=0)), 6, atol=.15)
        edit("boardTool", "Move")
        edit("createPad")
        edit("primitive", "Circle")
        edit("radius", 1.)
        edit("createPad")
        state = drag("boardMarkers", (250, 250), (750, 750))
        assert np.size(state["selectedPads"]) == 2
        edit("rotation", 30.)
        edit("rotateSelected")
        state = edit("subtractPads")
        assert len(state["pads"]) == 1
        ring = state["pads"][0]["shape"]
        assert ring["NumHoles"] == 1
        np.testing.assert_allclose(ring.geometry.area, 16 - np.pi, atol=.0004)
        edit("undoBoard")
        edit("clearBoard")
        edit("primitive", "Rectangle")
        for role, x in (("ANODE", -6.), ("CATHODE", 6.)):
            edit("createPad")
            edit("role", role)
            edit("centreX", x)
        edit("exportDxf")
        assert path.is_file() and b"\r\n" in path.read_bytes()
        edit("clearBoard")
        page(0)
        state = edit("openDxf")
        assert len(state["library"]) == 2 and len(state["catalog"]) == 2
        edit("placeOne")
        edit("sourceIndex", "2")
        edit("placeCathode")
        page(2)
        edit("stepMM", 2.)
        edit("collectionMin", 2.)
        state = edit("solve")
        assert not state["solveError"], state["solveError"]
        compare(state["result"], (.13, 1.0105565712853222, 108.67487101747606,
                                  [.021625100879052415, .03298561702887718], 1.9444506))
        page(3)
        points = window.interactions["anchors"].endpoints().copy()
        state = drag("anchors", points[2], points[2]+[1, 1])
        np.testing.assert_allclose(state["probe"], [2, 2], atol=.2)
        for mapping in ("Gamma", "Linear", "Log"):
            edit("colorMapping", mapping)
        for option in window.nodes["map"]["Configuration"]["Choices"]:
            state = edit("map", option)
            assert state["map"] == option
            page(3, 1100)
        page(2)
        edit("maxVoltage", "0.4")
        edit("collectionStartMin", 5.)
        edit("collectionMin", 12.)
        edit("gelAfterPulse", "Remove")
        state = edit("solve")
        assert not state["solveError"] and state["result"]["limited"]
        compare(state["result"], (.05145679269975104, .4, 43.01584853552651,
                                  [.008696111334516764, .01330213698183256], 1.9406339))
        page(4)
        page(0)
        examples = (Path(__file__).resolve().parents[3] / "apps/wearable/iontophoresis_design"
                    / "+iontophoresis_design/+sourceFiles/examples")
        # Same inscribed curves and area bounds as native PadGeometrySpec.
        for name, areas in [
            ("parallel-pads", [9*np.pi, 9*np.pi, 24]),
            ("asymmetric-pads", [9*np.pi, 4*np.pi, 24]),
            ("patterned-array", [38, 40, 38, 40]),
            ("mixed-contours", [7.2, 4, 4+np.pi/2, np.pi, 4, np.pi/2, 1.125*np.pi]),
        ]:
            path = examples / (name + ".dxf")
            state = edit("openDxf")
            assert "Skipped" not in state["importSummary"]
            measured = [pad["shape"].geometry.area for pad in state["library"]]
            np.testing.assert_allclose(measured, areas, rtol=5e-4 if name == "mixed-contours" else 2e-4)
        print("PASS packaged geometry, DXF round trip, native field and transport comparisons, maps and inlet")
    finally:
        window.close()
