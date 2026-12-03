"""Compare compiled equality against a MATLAB R2025a reference."""
from pathlib import Path
from tempfile import TemporaryDirectory

from link_matlab import link


with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "equalProbe.m").write_text("""function out = equalProbe()
left = struct('x',[1 NaN],'y',true);
right = struct('y',1,'x',[1 NaN]);
out = [isequal(left,right), isequaln(left,right), ...
    isequal([1,2],[1;2]), isequal(1,1.0,true), ...
    isequal([],zeros(1,0)), isequal([],{}), ...
    isequal("A",'A'), isequal("A",65), isequal('A',65), ...
    isequal({[1,2]},{[1;2]}), isequaln({NaN},{NaN})];
end
""")
    code, _ = link(["equalProbe"], [root])
    scope = {}
    exec(code, scope)
    expected = [False, True, False, True, False, False, True, False, True, False, True]
    assert scope["ENTRIES"]["equalProbe"]().tolist() == expected

print("PASS 11 compiled equality comparisons against MATLAB R2025a")
