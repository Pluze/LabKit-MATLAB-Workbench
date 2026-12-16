"""Exercise DIC registration, crop and mask exports from the extracted bundle."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from apps.dic_preprocess.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice

application = W.QApplication([])
plan = json.loads(Path("apps/dic_preprocess/declaration.json").read_text())


def write_image(path, x, y):
    image = G.QImage(48, 40, G.QImage.Format.Format_Grayscale8)
    image.fill(G.QColor("black"))
    with G.QPainter(image) as painter:
        painter.fillRect(x, y, 14, 14, G.QColor("white"))
    assert image.save(str(path))


with TemporaryDirectory(prefix="LabKit DIC Preprocess ") as directory:
    folder = Path(directory)
    sources = {"referenceFile": folder / "reference.png", "movingFile": folder / "moving.png"}
    write_image(sources["referenceFile"], 19, 11)
    write_image(sources["movingFile"], 16, 13)
    notices = []

    def dialog(operation, *args):
        return Choice(str(folder if operation == "chooseOutputFolder" else folder / "roi-mask.png"))

    window = declared_window(plan, ENTRIES, picker=lambda target: [str(sources[target])],
                             dialog=dialog, notice=lambda *message: notices.append(message))

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), name
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    def point(editor, xy):
        axis = editor.axis
        axis.resize(640, 420)
        screen = editor.map_point(editor.area(), xy, to_screen=True)
        left = C.Qt.MouseButton.LeftButton
        mouse = G.QMouseEvent(C.QEvent.Type.MouseButtonPress, screen, screen,
                              left, left, C.Qt.KeyboardModifier.NoModifier)
        application.sendEvent(axis, mouse)
        assert not window.status.text(), window.status.text()

    try:
        click("referenceFile_ChooseLabel")
        click("movingFile_ChooseLabel")
        click("registration.navigate")
        click("startPointMatching")
        reference, moving = window.interactions["matchPoints"].editors
        for fixed, shifted in (((20, 15), (17, 17)), ((30, 24), (27, 26))):
            point(reference, fixed)
            point(moving, shifted)
        click("applyPointAlignment")
        click("autoAlign")
        click("startCropRoi")
        crop = window.interactions["cropRectangle"]
        crop.commit("interactionChanged", np.array([5., 5., 30., 25.]))
        click("applyCropRoi")
        cache = window.state["session"]["cache"]
        cropped = cache["currentReferenceImage"]
        np.testing.assert_array_equal(cropped, cache["currentMovingImage"])
        assert cropped.shape == (31, 31)

        click("mask.navigate")
        click("startMaskEdit")
        window.controls["boundaryStyle"].textActivated.emit("Straight lines")
        editor = window.interactions["maskPoints"]
        editor.commit("interactionChanged", np.array([[4., 4.], [22., 4.], [22., 18.], [4., 18.]]))
        click("addBoundaryToMask")
        click("saveMask")
        mask = G.QImage(str(folder / "roi-mask.png"))
        assert (mask.height(), mask.width()) == cropped.shape
        observed = np.array([[mask.pixelColor(x, y).red() for x in range(mask.width())]
                             for y in range(mask.height())])
        expected = np.zeros(cropped.shape, dtype=np.uint8)
        expected[3:18, 3:22] = 255
        np.testing.assert_array_equal(observed, expected)

        click("registration.navigate")
        click("saveCurrentImages")
        for name in ("reference", "moving"):
            image = G.QImage(str(folder / f"current_{name}.png"))
            assert (image.height(), image.width()) == cropped.shape
        click("resetToOriginals")
        assert not window.state["project"]["annotations"]["editSteps"]
        assert not window.isVisible()
    finally:
        window.close()
print("PASS packaged DIC matching, registration, crop, mask, image export and reset")
