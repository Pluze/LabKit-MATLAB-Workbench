"""Run the extracted workbench with synthetic puzzle artwork, without a desktop."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtWidgets as W

from apps.jigsaw_auto.compiled import ENTRIES
from declared_runtime import declared_window
from image_files import write_image

app = W.QApplication([])
with TemporaryDirectory() as folder:
    source = Path(folder) / "gradient.png"
    x, y = np.meshgrid(np.linspace(0, 1, 192), np.linspace(0, 1, 128))
    art = np.rint(255 * np.stack((x, y, x * y), axis=-1)).astype(np.uint8)
    write_image(art, str(source))
    plan = json.loads(Path("apps/jigsaw_auto/declaration.json").read_text(encoding="utf-8"))
    notices = []
    window = declared_window(plan, ENTRIES, picker=lambda _: [str(source)],
                             notice=lambda *message: notices.append(message))

    def click(action):
        button = window.findChild(W.QPushButton, action)
        assert button and button.isEnabled(), action
        button.click()
        assert not window.status.text() and not notices, (action, window.status.text(), notices)
        return window.state["session"]["result"]

    click("photos_ChooseLabel")
    original = click("generate")
    # MATLAB, seed 17. The two coordinate gradients uniquely orient the board.
    np.testing.assert_array_equal(original["board"], [[9, 7, 21], [16, 3, 18]])
    assert original["score"]["exact"]
    np.testing.assert_allclose(original["image"], art / 255, atol=1e-6)
    revised = click("require")
    np.testing.assert_array_equal(revised["required"], [[1, 2]])
    rotated = click("rotateBoard")
    np.testing.assert_array_equal(rotated["image"], np.rot90(revised["image"]))
    np.testing.assert_array_equal(rotated["labels"], np.rot90(revised["labels"]))
    np.testing.assert_array_equal(click("undo")["board"], revised["board"])
    style = window.findChild(W.QWidget, "style").findChild(W.QComboBox)
    style.setCurrentText("Torn")
    style.textActivated.emit(style.currentText())
    assert window.state["session"]["style"] == "Torn"
    torn = click("generate")
    assert torn["score"]["exact"]
    click("numbers")
    locked = click("require")
    np.testing.assert_array_equal(locked["required"], torn["pairs"][:1])
    np.testing.assert_array_equal(click("undo")["labels"], torn["labels"])
    assert window.close()
print("PASS square and torn puzzle generation, native board, required neighbors, rotation and undo")
