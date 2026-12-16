"""Exercise import, plots, grouping and CSV export in an extracted EIS package."""
import csv
import json
from math import atan2, degrees, hypot, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtGui as G, QtWidgets as W

from apps.eis.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice
from workbench import Axis, PlotOptions


def write_scan(path, frequencies, points=None):
    rows = ["EXPLAIN", "TAG\tTEXT\tEISPOT", "TITLE\tTEXT\tSynthetic EIS", "AREA\tQUANT\t2",
            "ZCURVE\tTABLE", "Pt\tTime\tFreq\tZreal\tZimag\tZmod\tZphz\tIdc\tVdc",
            "#\ts\tHz\tohm\tohm\tohm\tdeg\tA\tV"]
    if points is None:
        points = [(100 + index, -4 - index) for index in range(len(frequencies))]
    for index, (frequency, (real, imaginary)) in enumerate(zip(frequencies, points, strict=True)):
        values = (index, index, frequency, real, imaginary, hypot(real, imaginary),
                  degrees(atan2(imaginary, real)), 0, .5)
        rows.append("\t".join(map(str, values)))
    path.write_text("\n".join(rows) + "\n")


application = W.QApplication([])
application.setStyle("Fusion")
plan = json.loads(Path("apps/eis/declaration.json").read_text())
with TemporaryDirectory(prefix="LabKit EIS ") as directory:
    root = Path(directory)
    scans = {"match-1": (1, 10, 100), "match-2": (100, 10, 1), "bad-1": (1, 10, 100), "bad-2": (1, 10, 99)}
    paths = [root / (name + ".DTA") for name in scans]
    for path, frequencies in zip(paths, scans.values(), strict=True):
        write_scan(path, frequencies)
    output = root / "overlay.csv"
    notices = []
    window = declared_window(
        plan, ENTRIES,
        picker=lambda *_: [str(path) for path in paths], notice=lambda *args: notices.append(args),
        dialog=lambda operation, *_: Choice("Auto-group files" if operation == "chooseOption" else str(output)),
    )
    try:
        window.findChild(W.QPushButton, "files_ChooseLabel").click()
        assert not window.status.text() and not notices
        window.layout().setGeometry(window.rect())
        application.processEvents()
        listing = window.findChild(W.QListWidget, "files_list")
        assert listing.height() >= 54, listing.height()
        items = window.state["session"]["cache"]["items"]
        assert len(items) == 4 and [bool(item["freqDesc"]) for item in items] == [False, True, False, False]
        for item, frequencies in zip(items, scans.values(), strict=True):
            np.testing.assert_array_equal(item["freq_Hz"], np.array(frequencies)[:, None])
            np.testing.assert_array_equal(item["negZimag_ohm"], [[4], [5], [6]])
            assert item["meta"]["area_cm2"] == 2 and item["meta"]["tag"] == "EISPOT"
        axes = {axis.objectName(): axis for axis in window.findChildren(Axis)}
        assert set(axes) == {"main", "nyquist", "magnitude", "phase"}
        assert all(len(axis.plot_view.spec.lines) == 4 for axis in axes.values())
        assert axes["magnitude"].plot_view.spec.log_x and axes["phase"].plot_view.spec.log_x

        window.findChild(W.QPushButton, "exportPlot").click()
        assert not window.status.text() and not notices
        with output.open(newline="", encoding="utf-8") as stream:
            records = list(csv.DictReader(stream))
        assert len(records) == 3 and len(records[0]) == 9
        np.testing.assert_allclose(
            [float(row["X_zreal_kohm_match_1_DTA"]) for row in records], [.1, .101, .102], atol=1e-15, rtol=0,
        )

        window.controls["groupingEnabled"].click()
        assert not window.status.text()
        groups = window.state["project"]["groups"]
        assert len(groups) == 1 and groups[0]["name"] == "match"
        assert len(notices) == 1 and notices[0][0] == "inform" and "1 filename group(s)" in notices[0][1]
        assert all(any(line.bars for line in axis.plot_view.spec.lines) for axis in axes.values())
        window.findChild(W.QPushButton, "exportPlot").click()
        assert not window.status.text()
        with output.open(newline="", encoding="utf-8") as stream:
            records = list(csv.DictReader(stream))
        assert [row["Group"] for row in records] == ["match"] * 3
        assert [float(row["Frequency_Hz"]) for row in records] == [1, 10, 100]
        assert [int(row["N"]) for row in records] == [2] * 3
        pairs = [[float(row[field]) for field in ("XMean", "XSD", "YMean", "YSD")] for row in records]
        spread = sqrt(2) / 1000
        np.testing.assert_allclose(pairs, [[.101, spread, .005, spread], [.101, 0, .005, 0],
                                           [.101, spread, .005, spread]], atol=1e-15, rtol=0)
        window.findChild(W.QPushButton, "customPage.navigate").click()
        options = window.findChild(W.QWidget, "plotOptions")
        plot_options = window.findChild(PlotOptions, "customView")
        equal_axes = window.findChild(W.QPushButton, "equalAxes")
        bottoms = []
        for height in (720, 900):
            window.resize(1440, height)
            window.layout().setGeometry(window.rect())
            application.processEvents()
            assert not window.grab().isNull() and not window.isVisible()
            assert not plot_options.stacked
            bottoms.append(equal_axes.mapTo(options, equal_axes.rect().bottomLeft()).y())
            viewport = plot_options.viewport()
            assert viewport.rect().contains(equal_axes.mapTo(viewport, equal_axes.rect().bottomRight()))
        assert bottoms[0] == bottoms[1] > 0, bottoms
        window.resize(1100, 720)
        window.layout().setGeometry(window.rect())
        application.processEvents()
        assert not window.grab().isNull() and plot_options.stacked
        scrollbar = plot_options.verticalScrollBar()
        viewport = plot_options.viewport()
        assert scrollbar.maximum() > 0 and scrollbar.width() == 16
        assert not viewport.rect().contains(equal_axes.mapTo(viewport, equal_axes.rect().center()))
        scrollbar.triggerAction(W.QAbstractSlider.SliderAction.SliderToMaximum)
        application.processEvents()
        assert viewport.rect().contains(equal_axes.mapTo(viewport, equal_axes.rect().center()))
        revision = window.state["session"]["cache"]["plotViewRevision"]
        equal_axes.click()
        assert not window.status.text()
        assert window.state["session"]["cache"]["plotViewRevision"] == revision + 1
        pivot = plot_options.layout_policy["PlotOptionsStackBreakpoint"]
        overhead = window.width() - plot_options.width()
        for panel_width in (pivot - 1, pivot, pivot - 1):
            window.resize(overhead + panel_width, 720)
            window.layout().setGeometry(window.rect())
            application.processEvents()
            assert not window.grab().isNull() and plot_options.width() == panel_width
            assert plot_options.stacked == (panel_width < pivot)
    finally:
        window.close()
    # Range and size oracles from the same synthetic scan in native UIAxes.
    path = root / "scan.DTA"
    write_scan(path, (1, 3, 10, 30, 100, 300, 1000),
               [(40 + 2 * index, -4 - index**2) for index in range(7)])
    window = declared_window(plan, ENTRIES, picker=lambda *_: [str(path)])
    try:
        window.resize(1100, 720)
        window.layout().setGeometry(window.rect())
        # A user imports after the workbench has laid out its axes. The first
        # hidden paint commits that geometry before the fit uses its bounds.
        application.processEvents()
        assert not window.grab().isNull() and not window.isVisible()
        window.findChild(W.QPushButton, "files_ChooseLabel").click()
        assert not window.status.text()
        nyquist = window.findChild(Axis, "nyquist")
        for width, height, native_height in (
            (1100, 720, 114.67),
            (1440, 900, 214.67),
        ):
            window.resize(width, height)
            window.layout().setGeometry(window.rect())
            application.processEvents()
            assert not window.grab().isNull() and not window.isVisible()
            # Resizing must retain the entire scan and equal physical scales.
            view = nyquist.plot_view
            left, right, bottom, top = view.viewport
            area = view.plot_area(nyquist.rect(), nyquist.fontMetrics())
            assert left <= .040 and right >= .052 and bottom <= .004 and top >= .040
            np.testing.assert_allclose((right - left) / (top - bottom), area.width() / area.height(),
                                       rtol=.002, atol=0)
            # Compare fresh fits at each size, independent of the previous viewport.
            window.findChild(W.QPushButton, "fitOverviewAxes").click()
            application.processEvents()
            assert not window.grab().isNull()
            view = nyquist.plot_view
            left, right, bottom, top = view.viewport
            area = view.plot_area(nyquist.rect(), nyquist.fontMetrics())
            legend_metrics = G.QFontMetricsF(view.legend_font(G.QFont(application.font())))
            diagnosis = (f"window {window.size().toTuple()}, axes {nyquist.size().toTuple()}, "
                         f"plot box {area}, viewport {view.viewport}, "
                         f"font {G.QFontInfo(nyquist.font()).family()}, "
                         f"legend text {legend_metrics.horizontalAdvance('scan.DTA'):.2f} px")
            np.testing.assert_allclose((bottom, top), (.00328, .04072), rtol=0, atol=.0002,
                                       err_msg=diagnosis)
            # The outside legend consumes different widths across font engines.
            # Project the native y span onto the available equal-unit plot box.
            half_range = (.04072 - .00328) * area.width() / area.height() / 2
            np.testing.assert_allclose((left, right), (.046 - half_range, .046 + half_range),
                                       rtol=0, atol=.0015, err_msg=diagnosis)
            assert abs(area.height() - native_height) < 5, diagnosis
            np.testing.assert_allclose((right - left) / (top - bottom), area.width() / area.height(),
                                       rtol=.002, atol=0)
        grid = window.controls["showGrid"]
        bode = tuple(window.findChild(Axis, name) for name in ("magnitude", "phase"))
        assert all(axis.plot_view.spec.x_minor_grid for axis in bode)
        grid.click()
        assert all(not axis.plot_view.spec.x_grid and not axis.plot_view.spec.x_minor_grid for axis in bode)
        grid.click()
        assert all(axis.plot_view.spec.x_grid and not axis.plot_view.spec.x_minor_grid for axis in bode)
    finally:
        window.close()
print("PASS packaged EIS import, grouping, CSV, responsive plots, equal-scale resize, and native grid toggling")
