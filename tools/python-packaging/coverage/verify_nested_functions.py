"""Exercise native lexical captures and engine dispatch through generated code."""
from pathlib import Path
import sys

from link_matlab import link
from matlab_subset import CallbackContext

directory = Path(sys.argv[1])
directory.mkdir(parents=True, exist_ok=True)
(directory / "closureFactory.m").write_text(
    """function handle = closureFactory(seed)
total = seed;
handle = @step;
    function [result, previous] = step(delta)
        previous = total;
        total = total + delta;
        result = total;
    end
end
"""
)
(directory / "invokeProbe.m").write_text(
    """function [result, previous] = invokeProbe(handle, delta)
[result, previous] = handle(delta);
end
"""
)
(directory / "nestedContext.m").write_text(
    """function result = nestedContext(context)
count = 0;
visit();
callback = @visit;
callback();
result = count;
    function visit()
        context.inform("Synthetic progress", "Fixture");
        count = count + 1;
    end
end
"""
)
code, _ = link(
    ["closureFactory", "invokeProbe", "nestedContext"], [directory],
    declared_sources={"nestedContext": (directory / "nestedContext.m", "nestedContext")},
    context_roles={"nestedContext": 0},
)
scope = {}
exec(code, scope)
entries = scope["ENTRIES"]
first = entries["closureFactory"](10)
alias = first
second = entries["closureFactory"](100)
invoke = entries["invokeProbe"]
assert invoke(first, 2) == (12, 10)
assert invoke(alias, -1) == (11, 12)
assert invoke(second, 3) == (103, 100)
assert invoke(first, 0) == (11, 11)
notices = []
context = CallbackContext(alert=lambda *_: None, inform=lambda *args: notices.append(args))
assert entries["nestedContext"](context) == 2
assert notices == [("Synthetic progress", "Fixture")] * 2
print("PASS generated nested capture, independent closures, aliased calls and captured context")
