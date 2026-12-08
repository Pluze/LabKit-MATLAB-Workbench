"""Round-trip a native raster FIG with an explicit synthetic palette."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtWidgets import QApplication, QPushButton

from callback_runtime import Choice
from apps.figure_studio.compiled import ENTRIES
from declared_runtime import declared_window
from fig_runtime import FIGURE_CHILDREN, mcos_line_properties, read_hidden_figure, read_mcos_legend, split_figure_children
from matio.utils.matclass import MatlabOpaque
from matlab_subset import GraphicsAxis, graphics_line, graphics_plot

source = Path(__file__).resolve().parent / "references/color/synthetic_rgb.fig"
palette = [[.125, .25, .5], [.375, .5, .625], [.75, .875, 1.]]
app = QApplication([])

# R2026a can resolve the serialized legend to a generic graphics Group.
source_axis = MatlabOpaque({}, "matlab.graphics.axis.Axes")
source_lines = [MatlabOpaque({}, "matlab.graphics.chart.primitive.Line") for _ in range(2)]
source_legend = MatlabOpaque(
    {"Axes_I": source_axis, "PlotChildren_I": np.array(source_lines[::-1], dtype=object),
     "SerializableString_I": np.array(["Second trace", "First trace"], dtype=object),
     "ItemTokenSize_I": np.array([[24., 18.]]), "FontName_I": "Helvetica"},
    "matlab.graphics.primitive.world.Group",
)
_, legend = split_figure_children({FIGURE_CHILDREN: np.array([source_legend, source_axis], dtype=object)})
staged = GraphicsAxis()
staged.held = True
first = graphics_line(staged, [0, 1], [1, 2])
second = graphics_line(staged, [0, 1], [2, 3])
read_mcos_legend(staged, legend, {id(source_lines[0]): first, id(source_lines[1]): second})
assert staged.legend == ("Second trace", "First trace")
assert staged.legend_handles == (second, first)
np.testing.assert_array_equal(staged.legend_handle["ItemTokenSize"], [[24., 18.]])
staged.legend_handle["ItemTokenSize"] = [32, 18]
assert staged.legend_handle.item_token_size == (32., 18.)
line_storage = {"MarkerIndices_I": [1, 2], "Color_I": [.3, .5, .7], "XData_I": [1, 2], "YData_I": [0, 1]}
assert mcos_line_properties(MatlabOpaque(line_storage, "matlab.graphics.primitive.Data")) is line_storage
automatic = graphics_plot(staged, [0, 1], [1, 2])
manual = graphics_plot(staged, [0, 1], [2, 3], "Color", (.2, .4, .6))
staged["ColorOrder"] = np.array([[1., 0., .5], [.5, 0., 1.]])
assert automatic.color == (1., 0., .5) and manual.color == (.2, .4, .6)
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
        assert [control.itemText(index) for index in range(control.count())] == [
            "Source", "viridis", "turbo", "gray", "hot", "cool",
        ]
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

        control.setCurrentText("viridis")
        control.textActivated.emit("viridis")
        changed, = window.state["session"]["editor"]["document"]["panels"]
        colors = np.asarray(changed["color"]["colormap"])
        assert colors.shape == (256, 3)
        np.testing.assert_array_equal(colors[[0, -1]], [[.267004, .004874, .329415], [.993248, .906157, .143936]])
    finally:
        window.close()
print("PASS packaged Figure Studio native raster import and editable RGB FIG round trip")
