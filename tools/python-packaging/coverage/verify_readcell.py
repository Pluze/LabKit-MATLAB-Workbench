"""Verify compiled CSV and TSV cell-grid ingestion without header inference."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link
from matlab_subset import CellRows, Unsupported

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
    code, _ = link(["readProbe", "sortProbe", selection_entry], [root, app])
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
        read(str(root / "table.xlsx"), ",")
    except Unsupported as error:
        assert "CSV and TSV" in str(error)
    else:
        raise AssertionError("Accepted an unsupported workbook as delimited text")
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
