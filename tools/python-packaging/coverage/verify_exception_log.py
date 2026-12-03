"""Exercise exception logging through a compiled MATLAB callback."""
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link
from matlab_subset import CallbackContext

with TemporaryDirectory() as folder:
    root = Path(folder)
    (root / "exceptionProbe.m").write_text(
        """function exceptionProbe(context, detail)
try
    error("probe:ExpectedFailure", detail);
catch exception
    context.log("warning", "probe.output_failed", "Synthetic output failed.", ...
        Category="failure", Audience="user", Exception=exception);
end
context.log("info", "probe.done", "Synthetic operation ended.");
end
"""
    )
    code, _ = link(
        ["exceptionProbe"], [root],
        declared_sources={"exceptionProbe": (root / "exceptionProbe.m", "exceptionProbe")},
        context_roles={"exceptionProbe": 0},
    )
    scope = {}
    exec(code, scope)
    callback = scope["ENTRIES"]["exceptionProbe"]

events = []
context = CallbackContext(alert=lambda *_: None, inform=lambda *_: None,
                          log=lambda *args: events.append(args))
for detail, expected in (
    ("Expected diagnostic.", "Expected diagnostic."),
    ("Cannot open /synthetic/private/input.dta", "Exception details omitted by diagnostic policy."),
    ("a" * 513, "Exception details omitted by diagnostic policy."),
):
    callback(context, detail)
    assert events == [
        ("warning", "probe.output_failed", "Synthetic output failed.", "failure", "user",
         {"identifier": "probe:ExpectedFailure", "message": expected}, {}),
        ("info", "probe.done", "Synthetic operation ended.", "workflow", "user", None, {}),
    ], events
    events.clear()
print("PASS compiled exception logging, redaction, and ordinary logging")
