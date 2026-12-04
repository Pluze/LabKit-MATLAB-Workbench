"""Optional XLS and XLSX adapter for the linked MATLAB workbook operations."""
from datetime import date
from pathlib import Path

import numpy as np
from python_calamine import CalamineError, CalamineWorkbook

from matlab_subset import WORKBOOK_EXTENSIONS
from matlab_values import Cell, MISSING, NumericalError, Unsupported, cell_literal_rows


def workbook_sheet_names(path):
    if not isinstance(path, str) or Path(path).suffix.lower() not in WORKBOOK_EXTENSIONS:
        raise Unsupported("sheetnames links XLS and XLSX workbooks")
    try:
        with CalamineWorkbook.from_path(path) as workbook:
            return np.asarray(workbook.sheet_names, dtype=str).reshape(-1, 1)
    except (OSError, CalamineError) as error:
        raise NumericalError("Unable to read workbook sheet names.") from error


def read_workbook_cells(path, sheet):
    if sheet is not MISSING and not isinstance(sheet, str):
        raise Unsupported("Workbook Sheet must be a scalar worksheet name")
    try:
        with CalamineWorkbook.from_path(path) as workbook:
            worksheet = (workbook.get_sheet_by_index(0) if sheet is MISSING
                         else workbook.get_sheet_by_name(sheet))
            rows = worksheet.to_python()
    except (OSError, CalamineError) as error:
        raise NumericalError("Unable to read the requested workbook worksheet.") from error
    if not rows:
        return Cell()
    if any(not isinstance(value, (str, bool, int, float, date)) for row in rows for value in row):
        raise Unsupported("Workbook cells currently link text, logical, numeric and calendar dates")
    return cell_literal_rows([[None if value == "" else value for value in row] for row in rows])
