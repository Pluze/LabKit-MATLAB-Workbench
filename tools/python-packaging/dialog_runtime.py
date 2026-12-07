"""Qt implementations of the compiled CallbackContext dialogs."""
import numpy as np
from PySide6 import QtCore as C, QtWidgets as W

from callback_runtime import Choice
from matlab_values import NumericalError


def filters_for_qt(filters):
    values = ([filters] if isinstance(filters, str)
              else np.asarray(filters, dtype=object).ravel(order="C").tolist())
    if not all(isinstance(item, str) for item in values):
        raise NumericalError("labkit:app:contract:InvalidValue: Expected text filters.")
    if not values:
        return "All files (*)"
    pairs = (zip(values[::2], values[1::2], strict=True) if len(values) % 2 == 0
             else ((pattern, pattern) for pattern in values))
    return ";;".join(f"{description} ({pattern.replace(';', ' ')})" for pattern, description in pairs)


def choose(parent, operation, *args):
    if operation == "chooseOption":
        prompt, choices, title, default, cancel = args
        dialog = W.QMessageBox(parent)
        dialog.setWindowTitle(title)
        dialog.setTextFormat(C.Qt.TextFormat.PlainText)
        dialog.setText(prompt)
        buttons = {choice: dialog.addButton(choice, W.QMessageBox.ButtonRole.ActionRole) for choice in choices}
        dialog.setDefaultButton(buttons[default])
        dialog.setEscapeButton(buttons[cancel])
        dialog.exec()
        clicked = dialog.clickedButton()
        return Choice(next((value for value, button in buttons.items() if button is clicked), cancel))
    if operation in ("chooseInputFolder", "chooseOutputFolder"):
        title = "Choose input folder" if operation == "chooseInputFolder" else "Choose output folder"
        path = W.QFileDialog.getExistingDirectory(parent, title, args[0])
    elif operation in ("chooseInputFile", "chooseOutputFile"):
        filters, start = args
        if operation == "chooseInputFile":
            path, _ = W.QFileDialog.getOpenFileName(parent, "Choose input file", start, filters_for_qt(filters))
        else:
            path, _ = W.QFileDialog.getSaveFileName(parent, "Choose output file", start, filters_for_qt(filters))
    else:
        raise NumericalError(f"labkit:app:runtime:InvariantFailure: Unknown dialog {operation}.")
    return Choice(path, not bool(path))
