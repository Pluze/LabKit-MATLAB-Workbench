"""Exercise scaled raster rendering and colorbar updates through generated code."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from plot_runtime import PlotView, renderer_for_callback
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
    if model.customScale
        scale.Location = "northoutside";
        scale.Limits = [.30 .45];
        scale.Ticks = [.30 .45];
        scale.TickLabels = {'Low','High'};
    end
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
model = {"values": np.array([[-1., .25, .5], [.75, 1., 2.]]), "showScale": True, "customScale": False}
commit = prepare(wrapper, model, 1)
assert axis.plot_view is None
commit()
view = axis.plot_view
assert view.viewport == (0.5, 3.5, 0.5, 2.5)
assert not view.spec.axes_visible and view.spec.reverse_y and view.spec.equal_data_units
bar = view.spec.colorbar
assert bar.limits == (0., 1.) and bar.label == "Relative score"
labels = bar.labels_for_extent(112, G.QFontMetrics(bar.font()))
assert [label for _, label in labels] == ["0", "0.2", "0.4", "0.6", "0.8", "1"]
assert bar.ramp.pixelColor(0, 0) == G.QColor("red") and bar.ramp.pixelColor(0, 3) == G.QColor("blue")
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
prepare(wrapper, {**model, "customScale": True}, 2)()
custom = axis.plot_view.spec.colorbar
assert custom.horizontal and custom.limits == (.30, .45)
assert custom.ticks == (.30, .45) and custom.labels == ("Low", "High")
assert custom.ramp.pixelColor(0, 0) == custom.ramp.pixelColor(custom.ramp.width() - 1, 0) == G.QColor("cyan")
assert axis.plot_view.spec.raster == image
prepare(wrapper, {**model, "showScale": False}, 3)()
assert axis.plot_view.spec.colorbar is None
# A titled 3:2 raster in native UIAxes keeps its vertical margins as it grows.
titled = PlotView.prepare(None, replace(axis.plot_view.spec, title="Synthetic image"), 4)
frame = G.QImage(372, 250, G.QImage.Format.Format_RGB32)
box = titled.plot_area(frame.rect())
np.testing.assert_allclose([box.x(), box.y(), box.width(), box.height()], [31, 20, 320, 214], atol=2)
surface = G.QImage(640, 240, G.QImage.Format.Format_RGB32)
surface.fill(G.QColor("white"))
spec = replace(axis.plot_view.spec, title="Synthetic narrow image", x_domain=(.5, 2.5),
               y_domain=(.5, 20.5), raster_domain=(.5, 2.5, .5, 20.5))
narrow = PlotView.prepare(None, spec, 4)
narrow.instruction = "Select a marker in the preview and drag it to refine the sample position."
before_instruction = round(narrow.plot_area(surface.rect()).top() - narrow.instruction_height(surface.width()) - 2)
with G.QPainter(surface) as painter:
    narrow.paint(painter, surface.rect())
assert any(surface.pixelColor(x, y).red() < 120
           for x in range(240, 400) for y in range(before_instruction))
print("PASS scaled raster bins, native bounds, colorbar paint and unclipped editing instructions")
