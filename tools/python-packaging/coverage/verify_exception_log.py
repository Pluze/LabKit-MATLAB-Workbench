"""Exercise exception logging through a compiled MATLAB callback."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link
from matlab_subset import CallbackContext, json_encode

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

with TemporaryDirectory(prefix="LabKit exception chain ") as folder:
    root = Path(folder)
    (root / "exceptionChainProbe.m").write_text("""function report = exceptionChainProbe()
try
    error("Fixture:Details","could not read %s","sample");
catch original
    unused = MException("Fixture:Wrap","Connection %s at %d%%","mock",50);
    changed = addCause(unused, original);
    changed = addCause(changed, MException("Fixture:Cleanup", "literal 40%%"));
    try
        throwAsCaller(changed);
    catch caught
        report = struct("identifier",caught.identifier,"message",caught.message, ...
            "originalCount",numel(unused.cause),"originalShape",size(unused.cause), ...
            "shape",size(caught.cause),"count",numel(caught.cause), ...
            "first",caught.cause{1}.identifier,"last",caught.cause{2}.message);
    end
end
end
""", encoding="utf-8")
    code, _ = link(["exceptionChainProbe"], [root])
    scope = {}
    exec(code, scope)
    result = json.loads(json_encode(scope["ENTRIES"]["exceptionChainProbe"]()))
    assert result == {
        "identifier": "Fixture:Wrap", "message": "Connection mock at 50%",
        "originalCount": 0, "originalShape": [0, 0], "shape": [2, 1],
        "count": 2, "first": "Fixture:Details",
        "last": "literal 40%",
    }, result
print("PASS generated exception construction, ordered value-semantic causes and throwing")
