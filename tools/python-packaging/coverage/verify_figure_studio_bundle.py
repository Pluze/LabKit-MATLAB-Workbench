"""Round-trip a native raster FIG with an explicit synthetic palette."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtWidgets import QApplication, QPushButton

from callback_runtime import Choice
from apps.figure_studio.compiled import ENTRIES
from declared_runtime import declared_window
from fig_runtime import read_hidden_figure

source = Path(__file__).resolve().parent / "references/color/synthetic_rgb.fig"
palette = [[.125, .25, .5], [.375, .5, .625], [.75, .875, 1.]]
app = QApplication([])
document = json.loads(Path("apps/figure_studio/declaration.json").read_text(encoding="utf-8"))
with TemporaryDirectory(prefix="LabKit Figure Studio export ") as directory:
    output = Path(directory)
    notices = []
    window = declared_window(document, ENTRIES, picker=lambda *_: [str(source)],
                             dialog=lambda *_: Choice(str(output)), notice=lambda *args: notices.append(args))
    try:
        window.findChild(QPushButton, "figFiles_ChooseLabel").click()
        panel, = window.state["session"]["editor"]["document"]["panels"]
        np.testing.assert_array_equal(panel["color"]["colormap"], palette)
        control = window.controls["colormapName"]
        assert [control.itemText(index) for index in range(control.count())] == ["Source", "turbo", "gray", "hot", "cool"]
        for action in ("chooseOutputFolder", "exportCurrent"):
            window.findChild(QPushButton, action).click()
        assert not window.status.text() and not notices
        editable, = output.glob("*/editable_figure.fig")
        assert editable.with_name("figure_studio_project.mat").is_file()
        saved = json.loads(editable.with_name("figure_document.json").read_text(encoding="utf-8"))
        np.testing.assert_array_equal(saved["panels"]["color"]["colormap"], palette)
        axis, = read_hidden_figure(str(editable), "invisible").axes
        raster = axis.raster_handle
        np.testing.assert_array_equal(raster["CData"], [[0, .5], [.5, 1]])
        np.testing.assert_array_equal(raster["XData"].ravel(), [1, 2])
        np.testing.assert_array_equal(raster["YData"].ravel(), [1, 2])
        assert raster["CDataMapping"] == "scaled"
        np.testing.assert_array_equal(axis["CLim"], [0, 1])
        np.testing.assert_array_equal(axis.colormap, palette)
    finally:
        window.close()
print("PASS packaged Figure Studio native raster import and editable RGB FIG round trip")
