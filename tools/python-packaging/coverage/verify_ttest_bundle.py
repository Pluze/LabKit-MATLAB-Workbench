"""Drive the extracted T-Test app through import, grouping, rendering and CSV export."""
import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from apps.ttest_wizard.compiled import ENTRIES
from declared_runtime import declared_window
from matlab_subset import Choice, GraphicsBar, GraphicsPatch
from workbench import Axis, TableValueDelegate

app = W.QApplication([])
with TemporaryDirectory(prefix="LabKit T-Test workflow ") as directory:
    root = Path(directory)
    if len(sys.argv) == 2:
        fixture = Path(sys.argv[1]).resolve()
        sheet = "Alternate"
    else:
        fixture = root / "synthetic observations.csv"
        fixture.write_text("Reference,Treatment\n1.2,1.8\n1.4,1.7\n1.3,2\n1.5,1.9\n,1.6\n", encoding="utf-8")
        sheet = "Table"
    notices = []

    def output(operation, filters, default):
        assert operation == "chooseOutputFile" and np.size(filters)
        destination = root / ("groups.csv" if "group_data" in default else "comparisons.csv")
        return Choice(str(destination), False)

    window = declared_window(json.loads(Path("apps/ttest_wizard/declaration.json").read_text(encoding="utf-8")), ENTRIES,
                             notice=lambda *message: notices.append(message),
                             picker=lambda _: [str(fixture)], dialog=output)

    def click(name):
        button = window.findChild(W.QPushButton, name)
        assert button is not None and button.isEnabled(), (name, window.status.text(), notices)
        button.click()
        assert not window.status.text() and not notices, (name, window.status.text(), notices)

    def choose(name, value):
        combo = window.findChild(W.QWidget, name).findChild(W.QComboBox)
        assert combo.findText(value) >= 0
        combo.setCurrentText(value)
        combo.textActivated.emit(value)

    def select(column, last_row):
        table = window.findChild(W.QTableWidget, "sourceGrid")
        selection = C.QItemSelection(table.model().index(1, column), table.model().index(last_row, column))
        table.selectionModel().select(selection, C.QItemSelectionModel.SelectionFlag.ClearAndSelect)

    try:
        source_table = window.findChild(W.QTableWidget, "sourceGrid")
        analysis_table = window.findChild(W.QTableWidget, "dataTable")
        assert not source_table.verticalHeader().isHidden()
        assert analysis_table.verticalHeader().isHidden()
        assert analysis_table.alternatingRowColors()
        assert analysis_table.rowViewportPosition(3) - analysis_table.rowViewportPosition(0) == 70
        source_panel, analysis_panel = source_table.parentWidget(), analysis_table.parentWidget()
        for height in (720, 721):
            window.resize(1100, height)
            window.layout().setGeometry(window.rect())
            app.processEvents()
            assert not window.grab().isNull() and not window.isVisible()
            upper, lower = source_panel.height(), analysis_panel.height()
            assert source_panel.y() < analysis_panel.y() and lower - upper in (0, 1), (upper, lower)
        click("sourceFile_ChooseLabel")
        worksheet = window.controls["sourceSheet"]
        caption = window.findChild(W.QLabel, "sourceSheet_label")
        assert worksheet.isEnabled() == caption.isEnabled() == (worksheet.count() > 1)
        if worksheet.isEnabled():
            choose("sourceSheet", sheet)
        else:
            assert worksheet.currentText() == sheet
            assert caption.palette().color(G.QPalette.ColorGroup.Disabled, caption.foregroundRole()).name() == "#a7b0b9"
        item = source_table.item(1, 0)
        assert float(item.text()) == 1.2
        assert item.textAlignment() & C.Qt.AlignmentFlag.AlignRight
        assert item.data(TableValueDelegate.NUMBER_DISPLAY) == "1.2000"
        select(0, 4)
        click("captureGroup")
        select(1, 5)
        click("captureGroup")
        groups = window.project["inputs"]["groups"]
        assert [(group["label"], group["sheet"]) for group in groups] == [
            ("Reference", sheet), ("Treatment", sheet),
        ]
        window.findChild(W.QTableWidget, "dataTable").item(0, 1).setText("1.25")
        assert window.project["inputs"]["groups"][0]["values"][0].item() == 1.25, (window.status.text(), notices)
        click("runComparisons")
        result, = window.project["results"]["current"]
        assert result["ok"] and result["nA"] == 4 and result["nB"] == 5
        np.testing.assert_allclose(result["meanDifference"], -.4375, rtol=0, atol=1e-14)
        axis = window.findChild(W.QWidget, "resultPlot").findChild(Axis, "main")
        assert any(isinstance(item, GraphicsBar) for item in axis.plot_view.spec.paint_order)
        choose("plotType", "Box plot")
        assert sum(isinstance(item, GraphicsPatch) for item in axis.plot_view.spec.paint_order) == 2
        click("exportData")
        click("exportResult")
        with (root / "groups.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.reader(stream))
        assert rows[0] == ["Row", "Reference", "Treatment"] and rows[1] == ["1", "1.25", "1.8"]
        assert rows[-1] == ["5", "", "1.6"]
        with (root / "comparisons.csv").open(newline="", encoding="utf-8") as stream:
            exported, = csv.DictReader(stream)
        assert exported["Reference Group"] == "Reference" and exported["Comparison Group"] == "Treatment"
        assert exported["Status"] == "ok"
        np.testing.assert_allclose(float(exported["P"]), result["pValue"], rtol=1e-13)
        np.testing.assert_allclose(result["pValue"], .0018643803233814613, rtol=1e-11)
    finally:
        window.close()
print("PASS packaged T-Test import, group capture, edit, comparison, plot switch and both CSV exports")
