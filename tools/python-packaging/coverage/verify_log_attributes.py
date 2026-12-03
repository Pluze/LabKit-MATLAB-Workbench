"""Exercise retained attributes through a generated nested logging callback."""
import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6 import QtWidgets as W

from declared_runtime import declared_window
from link_matlab import link
from matlab_subset import CallbackContext, NumericalError

with TemporaryDirectory() as directory:
    root = Path(directory)
    source = root / "logProbe.m"
    source.write_text(
        """function logProbe(context, attributes)
write();
    function write()
        context.log("info","probe.progress","Synthetic progress.",Attributes=attributes);
    end
end
"""
    )
    code, _ = link(["logProbe"], [root], declared_sources={"logProbe": (source, "logProbe")},
                   context_roles={"logProbe": 0})
scope = {}
exec(code, scope)
probe = scope["ENTRIES"]["logProbe"]
events = []
context = CallbackContext(alert=lambda *_: None, inform=lambda *_: None,
                          log=lambda *args: events.append(args))
facts = {"sampleCount": 3, "reason": "low-confidence", "sourceAlias": "source-2",
         "unit": "mV/s", "dimensions": {"rows": 2, "columns": 3}, "completed": True}
probe(context, facts)
assert events == [("info", "probe.progress", "Synthetic progress.", "workflow", "user", None, facts)]
assert list(events[0][-1]) == sorted(facts)
assert list(events[0][-1]["dimensions"]) == ["columns", "rows"]
large = {"field" + chr(98 + i) * 56 + str(i + 1): 12345 for i in range(16)}
invalid = ({"filePath": "/synthetic/input.csv"}, {"signal": [1, 2]}, {"reason": "free text"},
           {"sourceAlias": "arbitrary"}, {"dimensions": {"rows": 0}}, {"count": float("inf")}, large)
for attributes in invalid:
    try:
        probe(context, attributes)
    except NumericalError as error:
        assert error.identifier == "labkit:app:contract:UnsafeLogData"
    else:
        raise AssertionError("Invalid attributes were accepted")
assert len(events) == 1
records = []


class Capture(logging.Handler):
    def emit(self, record):
        records.append(record)


def create(context, _):
    probe(context, facts)
    return {"project": {}, "session": {}}


app = W.QApplication([])
logger = logging.getLogger("labkit.app")
handler = Capture()
previous = logger.level
logger.setLevel(logging.INFO)
logger.addHandler(handler)
try:
    document = {"schema": 1, "definition": {"Title": "Fixture"}, "nodes": [
        {"Id": "application", "Kind": "workbench", "ChildIds": [], "Signals": [],
         "Configuration": {"HeaderAction": ""}},
    ]}
    window = declared_window(document, {"lifecycle.CreateState": create})
    window.close()
finally:
    logger.removeHandler(handler)
    logger.setLevel(previous)
record, = records
assert record.labkit_attributes == facts and '"sampleCount":3' in record.getMessage()
print("PASS generated structured attributes, ordering, privacy, size limits and Qt log output")
