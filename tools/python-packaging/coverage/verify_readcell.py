"""Verify compiled CSV and TSV cell-grid ingestion without header inference."""
from datetime import date, datetime
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link, runtime_requirements
from matlab_subset import Cell, CellRows, Unsupported, string_array

with TemporaryDirectory(prefix="LabKit cell import ") as folder:
    root = Path(folder)
    (root / "readProbe.m").write_text("""function [cells, blank, number] = readProbe(path, delimiter)
cells = readcell(path,'FileType','text','Delimiter',delimiter);
[blank, number] = inspectCell(cells);
end

function [blank, number] = inspectCell(cells)
blank = ismissing(cells{3,2});
number = cells{2,3};
end
""", encoding="utf-8")
    (root / "sortProbe.m").write_text("""function [rows, order] = sortProbe()
[rows, order] = sortrows([2 1 8;1 2 9;2 1 4;1 3 6],[1 -2]);
end
""", encoding="utf-8")
    app = Path(__file__).resolve().parents[3] / "apps" / "statistics" / "ttest_wizard"
    selection_entry = "ttest_wizard.sourceTable.extractNumericSelection"
    suggestion_entry = "ttest_wizard.sourceTable.suggestGroupLabel"
    code, _ = link(["readProbe", "sortProbe", selection_entry, suggestion_entry], [root, app])
    scope = {}
    exec(code, scope)
    read = scope["ENTRIES"]["readProbe"]
    for ext, separator in ((".csv", ","), (".tsv", "\t")):
        path = root / f"table{ext}"
        content = [
            ["Name", "Value", "Code"],
            ['"Alpha, one"', "1.25", "001"],
            ["Beta", "", "NaN"],
            ["Gamma", " -2 ", "text"],
        ]
        path.write_text("\n".join(separator.join(row) for row in content), encoding="utf-8")
        cells, blank, number = read(str(path), separator)
        assert cells.shape == (4, 3) and blank and number == 1
        assert cells[0] == ["Name", "Value", "Code"]
        assert cells[1] == ["Alpha, one", 1.25, 1]
        assert cells[2][:2] == ["Beta", None] and cells[2][2] != cells[2][2]
        assert cells[3] == ["Gamma", -2, "text"]
    try:
        read(str(root / "unsupported.ods"), ",")
    except Unsupported as error:
        assert "CSV and TSV" in str(error)
    else:
        raise AssertionError("Accepted an unsupported input as delimited text")
print("PASS compiled CSV/TSV cell grids, distinct missing values, and workbook diagnostics")

rows, order = scope["ENTRIES"]["sortProbe"]()
np.testing.assert_array_equal(order, [[4], [2], [1], [3]])
np.testing.assert_array_equal(rows, [[1, 3, 6], [1, 2, 9], [2, 1, 8], [2, 1, 4]])
cells = CellRows([["Header", "X"], [None, "3.25"], [8, "skip"]])
coordinates = np.array([[3, 1], [2, 2], [1, 1], [2, 1], [3, 1], [8, 8], [3, 2]])
selection = scope["ENTRIES"][selection_entry](cells, coordinates)
assert selection["ok"] and selection["selectedCount"] == 5
np.testing.assert_array_equal(selection["values"], [[3.25], [8]])
np.testing.assert_array_equal(selection["addresses"], [["B2"], ["A3"]])
assert selection["blankCount"] == 1 and selection["textCount"] == 2
print("PASS stable signed row sort and compiled selection order, addresses and cell classification")

suggest = scope["ENTRIES"][suggestion_entry]
dated = Cell(["Batch", date(2025, 2, 3), 7, 9], shape=(4, 1))
coordinates = np.array([[3, 1], [4, 1]])
assert suggest(dated, coordinates, np.empty((0, 1), dtype=str)) == "Batch"
assert string_array(dated[1]) == "03-Feb-2025"
assert string_array(datetime(2025, 2, 3, 12, 34, 56)) == "03-Feb-2025 12:34:56"
print("PASS date-valued headers are formatted and excluded from inferred group names")

# Optional fixtures are the synthetic XLS and XLSX used for the native comparison.
if len(sys.argv) >= 3:
    entry = "ttest_wizard.sourceTable.readSourceTable"
    targets = set()
    code, _ = link([entry], [app], target_references=targets)
    assert runtime_requirements(targets) == ({"workbook_runtime.py"}, ["workbooks"])
    scope = {}
    exec(code, scope)
    for path, header, number, checked in (
        (sys.argv[1], "Header", 3.25, True),
        (sys.argv[2], "Second", 9.5, False),
    ):
        record = scope["ENTRIES"][entry](path, "Second")
        assert record["sheetNames"].tolist() == [["First"], ["Second"]]
        assert record["sheet"] == "Second"
        assert record["cells"] == [[header, None, None], [number, None, checked]]
        assert record["cells"][1][2] is checked
        assert (record["rowCount"], record["columnCount"]) == (2, 3)
    print("PASS compiled XLS and XLSX import, sheet selection and worksheet grid")
    if len(sys.argv) == 4:
        record = scope["ENTRIES"][entry](sys.argv[3])
        assert record["cells"][1] == date(2025, 2, 3)
        assert suggest(record["cells"], coordinates, np.empty((0, 1), dtype=str)) == "Batch"
        print("PASS compiled date-bearing XLSX import and group name")
