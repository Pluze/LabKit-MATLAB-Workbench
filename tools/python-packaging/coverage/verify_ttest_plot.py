"""Exercise the original T-Test result renderer through the shared Qt viewport."""
from pathlib import Path

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from link_matlab import link
from matlab_subset import GraphicsBar, GraphicsPatch, StructVector, Text
from plot_runtime import renderer_for_callback
from workbench import Axis

root = Path(__file__).resolve().parents[3] / "apps" / "statistics" / "ttest_wizard"
entry = "ttest_wizard.resultPlot.drawComparison"
choices = "ttest_wizard.resultPlot.choices"
code, _ = link([entry, choices], [root])
scope = {}
exec(code, scope)
types = scope["ENTRIES"][choices]()["types"]
prepare = renderer_for_callback(scope["ENTRIES"][entry], {"AxisIds": ["main"], "Configuration": {}})

app = W.QApplication([])
wrapper = W.QWidget()
axis = Axis("")
axis.setObjectName("main")
axis.setParent(wrapper)
groups = StructVector([dict(label=Text(label), values=np.array(values)[:, None])
                       for label, values in (("A", [1., 2., 3.]), ("B", [3., 4., 5.]))])
model = dict(ready=True, groups=groups, means=np.array([2., 4.]), standardDeviations=np.ones(2),
             results=StructVector([dict(ok=True, labelA=Text("A"), labelB=Text("B"), pValue=.03, alpha=.05)]),
             parameters=dict(showSummary=True, showPoints=True, showPValue=True,
                             yLabel=Text("Value"), title=Text("Result")))
try:
    for index, limits in enumerate(((0, 5.975), (.68, 5.78))):
        model["parameters"]["type"] = Text(types[index])
        prepare(wrapper, model, index)()
        view = axis.plot_view
        np.testing.assert_allclose(view.viewport, (.4, 2.6, *limits), rtol=0, atol=1e-12)
        spec = view.spec
        assert spec.x_tick_labels == ("A", "B") and len(spec.y_tick_labels) == len(spec.y_ticks)
        note, = spec.annotations
        assert note.message == "*" and note.bold and note.font_size == 16
        assert spec.axes_layer == "top" and spec.axis_stroke_width == 1.2
        if index == 0:
            bars, = (item for item in spec.paint_order if isinstance(item, GraphicsBar))
            assert bars.y == (2, 4) and bars.edge_width == 1.15
        else:
            assert sum(isinstance(item, GraphicsPatch) for item in spec.paint_order) == 2
        image = G.QImage(500, 400, G.QImage.Format.Format_RGB32)
        image.fill(G.QColor("white"))
        with G.QPainter(image) as painter:
            area = view.plot_area(image.rect(), painter.fontMetrics())
            view.paint(painter, image.rect())
        pixel = image.pixelColor(round(area.left() + (.7 / 2.2) * area.width()),
                                 round(area.bottom() - (1.75 - limits[0]) / (limits[1] - limits[0]) * area.height()))
        assert pixel.green() > pixel.red() and pixel.green() > pixel.blue()
finally:
    wrapper.close()
print("PASS original T-Test bar, boxchart, scatter and significance rendering")
