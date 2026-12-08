"""Check packaged radiometric values, palette selection, and file exports."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QPushButton

from callback_runtime import Choice
from apps.flir_thermal.compiled import ENTRIES
from declared_runtime import declared_window

source = Path(__file__).resolve().parent / "references/color/synthetic_flir.jpg"
native_celsius = [[29.712664193657986, 30.208549999393767, 30.702212066925483],
                  [31.193679418046372, 31.682980476996534, 32.170143087191775]]
app = QApplication([])
document = json.loads(Path("apps/flir_thermal/declaration.json").read_text(encoding="utf-8"))
with TemporaryDirectory(prefix="LabKit FLIR export ") as directory:
    output = Path(directory)
    notices = []
    initial = declared_window(document, ENTRIES, notice=lambda *args: notices.append(args))
    legacy_project = deepcopy(initial.state["project"])
    initial.close()
    legacy_project["parameters"]["palette"] = "parula"
    window = declared_window(document, ENTRIES, initial_input=legacy_project, picker=lambda *_: [str(source)],
                             dialog=lambda *_: Choice(str(output)), notice=lambda *args: notices.append(args))
    try:
        assert window.state["project"]["parameters"]["palette"] == "viridis"
        choose = window.findChild(QPushButton, "thermalFiles_ChooseLabel")
        choose.click()
        assert not window.status.text() and not notices, (window.status.text(), notices)
        item = window.state["session"]["cache"]["currentItem"]
        np.testing.assert_array_equal(item["raw"], np.arange(18000, 18600, 100).reshape(2, 3))
        np.testing.assert_allclose(item["temperatureC"], native_celsius, rtol=0, atol=1e-10)
        control = window.controls["palette"]
        assert [control.itemText(index) for index in range(control.count())] == ["turbo", "iron", "hot", "viridis", "gray"]
        assert control.currentText() == "viridis"
        control.setCurrentText("iron")
        control.textActivated.emit("iron")
        assert window.state["project"]["parameters"]["palette"] == "iron"
        for action in ("chooseOutputFolder", "exportCurrent"):
            window.findChild(QPushButton, action).click()
        assert not window.status.text() and not notices
        assert (output / "flir_thermal_manifest.csv").is_file()
        for name in ("synthetic_flir_thermal.png", "synthetic_flir_colorbar.png"):
            assert not QImage(str(output / name)).isNull()
        exported = np.loadtxt(output / "synthetic_flir_temperature_c.csv", delimiter=",")
        np.testing.assert_allclose(exported, native_celsius, rtol=0, atol=1e-10)
    finally:
        window.close()
print("PASS packaged FLIR import, temperature parity, palette change and four exports")
