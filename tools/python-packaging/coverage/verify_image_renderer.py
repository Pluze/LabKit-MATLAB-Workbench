"""Check compiled DIC renderers and the shared Qt prepared-axes path."""
from pathlib import Path

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsAxis, graphics_find, valid_graphics_handle
from plot_runtime import renderer_for_callback
from workbench import Axis

root = Path(__file__).resolve().parents[3] / "apps" / "dic" / "dic_postprocess"
entry = "dic_postprocess.overlayPreview.draw"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
prepare = renderer_for_callback(scope["ENTRIES"][entry],
                                {"AxisIds": ["exx", "eyy"], "Configuration": {}})
application = W.QApplication([])
wrapper = W.QWidget()
exx, eyy = Axis(""), Axis("")
for key, axis in (("exx", exx), ("eyy", eyy)):
    axis.setParent(wrapper)
    axis.setObjectName(key)

rgb = np.zeros((2, 3, 3), dtype=np.uint8)
rgb[0, 0, 0] = rgb[1, 2, 2] = 255
empty = np.empty((0, 0))
model = {"exx": {"imageData": rgb, "title": "Synthetic EXX"},
         "eyy": {"imageData": empty, "title": "Synthetic EYY"}}
commit = prepare(wrapper, model, 1)
assert exx.plot_view is None and eyy.plot_view is None
commit()
view = exx.plot_view
assert view.viewport == (0.5, 3.5, 0.5, 2.5)
assert view.spec.reverse_y and view.spec.equal_data_units and view.spec.boxed
assert view.spec.title == "Synthetic EXX"
assert eyy.plot_view.spec.title == "Synthetic EYY" and eyy.plot_view.spec.raster is None
surface = G.QImage(400, 300, G.QImage.Format.Format_RGB32)
surface.fill(G.QColor("white"))
area = view.plot_area(surface.rect())
assert abs(area.width() / 3 - area.height() / 2) < 1e-9
with G.QPainter(surface) as painter:
    view.paint(painter, surface.rect())
for (column, row), color in (((0, 0), "red"), ((2, 1), "blue"), ((0, 1), "black")):
    x = round(area.left() + area.width() * (column + 0.5) / 3)
    y = round(area.top() + area.height() * (row + 0.5) / 2)
    assert surface.pixelColor(x, y) == G.QColor(color)
view.zoom(0.5, 1, 1)
assert view.viewport[2] == 0.5 and view.viewport[3] < 2.5
model["exx"]["imageData"] = empty
prepare(wrapper, model, 2)()
assert exx.plot_view.spec.raster is None
print("PASS compiled image renderer, staged axes, orientation, square pixels and clearing")

root = root.parent / "dic_preprocess"
entry = "dic_preprocess.analysisRun.drawPreview"
code, _ = link([entry], [root])
scope = {}
exec(code, scope)
draw = scope["ENTRIES"][entry]
axes = {name: GraphicsAxis() for name in ("reference", "moving")}
stage = axes["reference"]
data = np.arange(600, dtype=np.uint16).reshape(20, 30)
preview = {"title": "Reference", "imageData": data, "rectangle": [1, 2, 4, 5],
           "pointLabels": np.array([[2, 3], [4, 5]])}
model = {"reference": preview, "moving": {**preview, "imageData": rgb}}
draw(axes, model)
background, = graphics_find(stage, "Type", "image")
overlays = graphics_find(stage, "Tag", "labkitDicPreprocessPreviewOverlay")
assert len(overlays) == 3
assert stage.vectors[0].appearance.style == "--"
np.testing.assert_array_equal(background["CData"], data)
np.testing.assert_array_equal(axes["moving"].raster_handle["CData"], rgb)
stage["XLim"] = [3, 12]
preview["pointLabels"] = np.array([[7, 8]])
draw(axes, model)
assert stage.raster_handle is background
assert stage.x_bounds == (3, 12)
assert not valid_graphics_handle(overlays).any()
assert len(graphics_find(stage, "Type", "text")) == 1
preview["imageData"] = data + 1
draw(axes, model)
assert not valid_graphics_handle(background)
assert stage.x_bounds == (0.5, 30.5)
exx.setObjectName("reference")
eyy.setObjectName("moving")
prepare = renderer_for_callback(draw, {"AxisIds": ["reference", "moving"], "Configuration": {}})
prepare(wrapper, model, 1)()
exx.plot_view.zoom(.5, .5, 1)
viewport = exx.plot_view.viewport
preview["pointLabels"] = empty
prepare(wrapper, model, 1)()
assert exx.plot_view.viewport == viewport and not exx.plot_view.spec.annotations
prepare(wrapper, model, 2)()
assert exx.plot_view.viewport == (.5, 30.5, .5, 20.5)
assert not wrapper.isVisible()
print("PASS compiled DIC preview handle lifecycle, tagged overlays and Qt viewport revisions")
