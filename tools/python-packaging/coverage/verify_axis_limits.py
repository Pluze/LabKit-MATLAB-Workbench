"""Check linked axis getters against native bounds and the Qt auto range."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import GraphicsAxis
from plot_runtime import Line, PlotSpec, fit

with TemporaryDirectory(prefix="LabKit axis limits ") as folder:
    Path(folder, "limitProbe.m").write_text(
        "function out = limitProbe(ax)\n"
        "out = struct();\n"
        "out.emptyX = xlim(ax);\n"
        "plot(ax,[2 4],[10 20]);\n"
        "out.autoX = xlim(ax);\n"
        "out.autoY = ylim(ax);\n"
        "axis(ax,'tight');\n"
        "out.tightX = xlim(ax);\n"
        "out.tightY = ylim(ax);\n"
        "ylim(ax,[-1 3]);\n"
        "out.manualY = ylim(ax);\n"
        "end\n",
        encoding="utf-8",
    )
    code, _ = link(["limitProbe"], [Path(folder)])
scope = {}
exec(code, scope)
result = scope["ENTRIES"]["limitProbe"](GraphicsAxis())
for key, expected in {"emptyX": [0, 1], "tightX": [2, 4], "tightY": [10, 20], "manualY": [-1, 3]}.items():
    np.testing.assert_array_equal(result[key], expected)
x0, x1, y0, y1 = fit(PlotSpec("", lines=(Line.from_vectors([2, 4], [10, 20]),)))
np.testing.assert_array_equal(result["autoX"], [x0, x1])
np.testing.assert_array_equal(result["autoY"], [y0, y1])
print("PASS linked axis bounds and Qt automatic-range consistency")
