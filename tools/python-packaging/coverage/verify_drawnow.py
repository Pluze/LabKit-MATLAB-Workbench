"""Verify compiled graphics updates leave ordinary Qt callbacks queued."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication

from link_matlab import link


class UpdateReceiver(QObject):
    updates = 0

    def event(self, event):
        if event.type() == QEvent.Type.UpdateRequest:
            self.updates += 1
            return True
        return super().event(event)


with TemporaryDirectory() as folder:
    root = Path(folder)
    source = root / "refreshPlot.m"
    source.write_text("""function refreshPlot(limited)
if limited
    drawnow limitrate nocallbacks
else
    drawnow('nocallbacks');
end
end
""")
    code, _ = link(["refreshPlot"], [root],
                   declared_sources={"refreshPlot": (source, "refreshPlot")})
    scope = {}
    exec(code, scope)
    refresh = scope["ENTRIES"]["refreshPlot"]

app = QApplication([])
receiver = UpdateReceiver()
callbacks = []
QTimer.singleShot(0, lambda: callbacks.append("timer"))

with patch("matlab_subset.perf_counter", side_effect=[10, 10.025, 10.075, 10.080]):
    QCoreApplication.postEvent(receiver, QEvent(QEvent.Type.UpdateRequest))
    refresh(True)
    assert receiver.updates == 1
    QCoreApplication.postEvent(receiver, QEvent(QEvent.Type.UpdateRequest))
    refresh(True)
    assert receiver.updates == 1
    refresh(True)
    assert receiver.updates == 2
    QCoreApplication.postEvent(receiver, QEvent(QEvent.Type.UpdateRequest))
    refresh(False)
    assert receiver.updates == 3

assert callbacks == []
app.processEvents()
assert callbacks == ["timer"]
print("PASS compiled drawnow command and call, rate limiting and callback deferral")
