"""Exercise linked MATLAB worker lifetimes and queue semantics."""
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link, runtime_requirements
from matlab_values import NumericalError

SOURCE = """function [future, events] = backgroundProbe(mode)
events = parallel.pool.PollableDataQueue;
future = parfeval(backgroundPool, @worker, 0, events, mode);
end

function [a,b,c] = collect(x)
future = parfeval(backgroundPool, @triple, 3, x);
[a,b,c] = fetchOutputs(future);
end

function [a,b,c] = triple(x)
a = x;
b = x+1;
c = x+2;
end

function worker(events, mode)
cleanup = onCleanup(@() send(events, struct("value", -1)));
item = struct("value", 7);
send(events, item);
item.value = 8;
if mode == "cancel"
    pause(3);
elseif mode == "poll"
    other = parallel.pool.PollableDataQueue;
    poll(other, 3);
elseif mode == "failure"
    error("fixture:Failure", "synthetic worker error");
end
send(events, item);
end

function stop(future)
cancel(future);
end

function value = getEvent(events)
value = poll(events, 0.2);
end

function finish(future)
fetchOutputs(future);
end
"""

with TemporaryDirectory(prefix="LabKit background ") as folder:
    root = Path(folder)
    path = root / "backgroundProbe.m"
    path.write_text(SOURCE, encoding="utf-8")
    roles = {name: (path, name) for name in ("backgroundProbe", "getEvent", "stop", "finish", "collect")}
    targets = set()
    code, _ = link(roles, [root], declared_sources=roles, target_references=targets)
    assert runtime_requirements(targets) == ({"background_runtime.py"}, [])
    scope = {}
    exec(code, scope)
    start, receive, stop, finish, collect = (scope["ENTRIES"][name] for name in roles)

    assert collect(4) == (4, 5, 6)
    future, events = start("normal")
    finish(future)
    assert future["State"] == "finished"
    assert [receive(events)["value"] for _ in range(3)] == [7, 8, -1]
    assert receive(events).size == 0

    for mode in ("cancel", "poll"):
        future, events = start(mode)
        assert receive(events)["value"] == 7
        queued, later = start("normal")
        assert queued["State"] == "queued"
        stop(future)
        assert receive(events)["value"] == -1
        try:
            finish(future)
        except NumericalError as error:
            assert "cancelled" in str(error)
        else:
            raise AssertionError("Cancelled future reported success")
        finish(queued)
        assert [receive(later)["value"] for _ in range(3)] == [7, 8, -1]

    future, events = start("failure")
    try:
        finish(future)
    except NumericalError as error:
        assert error.identifier == "fixture:Failure"
    else:
        raise AssertionError("Lost worker error")
    assert [receive(events)["value"] for _ in range(2)] == [7, -1]

print("PASS linked background queue, serialization, cancellation, cleanup and failure")
