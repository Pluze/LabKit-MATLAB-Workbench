"""Exercise scaled raster rendering and colorbar updates through generated code."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from plot_runtime import renderer_for_callback
from workbench import Axis

with TemporaryDirectory() as directory:
    source = Path(directory)
    (source / "scaledProbe.m").write_text(
        """function scaledProbe(axesById, model)
ax = axesById.confidence;
imagesc(ax, model.values, [0 1]);
axis(ax, "image");
axis(ax, "off");
colormap(ax, jet(4));
if model.showScale
    colorbar(ax);
    scale = ax.Colorbar;
    scale.Label.String = "Relative score";
else
    colorbar(ax, "off");
    assert(isempty(ax.Colorbar));
end
end
"""
    )
    code, _ = link(["scaledProbe"], [source])
scope = {}
exec(code, scope)
prepare = renderer_for_callback(scope["ENTRIES"]["scaledProbe"],
                                {"AxisIds": ["confidence"], "Configuration": {}})
application = W.QApplication([])
wrapper = W.QWidget()
axis = Axis("")
axis.setParent(wrapper)
axis.setObjectName("confidence")
model = {"values": np.array([[-1., .25, .5], [.75, 1., 2.]]), "showScale": True}
commit = prepare(wrapper, model, 1)
assert axis.plot_view is None
commit()
view = axis.plot_view
assert view.viewport == (0.5, 3.5, 0.5, 2.5)
assert not view.spec.axes_visible and view.spec.reverse_y and view.spec.equal_data_units
ramp, limits, label = view.spec.colorbar
assert limits == (0., 1.) and label == "Relative score"
assert ramp.pixelColor(0, 0) == G.QColor("red") and ramp.pixelColor(0, 3) == G.QColor("blue")
image = view.spec.raster
for row, expected in enumerate((("blue", "cyan", "yellow"), ("red", "red", "red"))):
    for col, color in enumerate(expected):
        assert image.pixelColor(col, row) == G.QColor(color)
surface = G.QImage(400, 280, G.QImage.Format.Format_RGB32)
surface.fill(G.QColor("white"))
area = view.plot_area(surface.rect())
with G.QPainter(surface) as painter:
    view.paint(painter, surface.rect())
assert surface.pixelColor(round(area.right()) + 15, round(area.top() + area.height() / 8)) == G.QColor("red")
prepare(wrapper, {**model, "showScale": False}, 2)()
assert axis.plot_view.spec.colorbar is None
print("PASS scaled raster bins, native bounds and colorbar paint/removal")
