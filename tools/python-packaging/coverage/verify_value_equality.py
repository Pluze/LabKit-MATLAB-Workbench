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
for k = 1:4
    if k == 3, break; end
end
out = [out, k == 3, isequal(strip([" A ";" B "]),["A";"B"]), ...
    isequal(strtrim({ ' A ', ' B ' }),{'A','B'}), ...
    isequal(strip([char(160) 'X ']),[char(160) 'X']), ...
    isequal(strip("000x00","left","0"),"x00"), ...
    isequal(extractAfter("a:b:c",":"),"b:c"), isequal(extractAfter('abc','z'),''), ...
    isequal(extractAfter("abc",2),"c"), ...
    isequal(extractBetween('abcd',2,3),{'bc'}), ...
    isequal(extractBetween(["abcd";"wxyz"],2,3),["bc";"xy"]), ...
    isequal(extractBetween({'abcd','wxyz'},2,3),{'bc','xy'}), ...
    isequal(extractBetween("abcd",5,4),""), ...
    isequal(extractBetween("",1,0),"")];
try
    extractBetween("abcd",2,5);
    out(end+1) = false;
catch err
    out(end+1) = strcmp(err.identifier,'MATLAB:string:PositionOutOfRange');
end
try
    extractBetween("abcd",0,2);
    out(end+1) = false;
catch err
    out(end+1) = strcmp(err.identifier,'MATLAB:string:PositionMustBePositiveInteger');
end
fields = struct('z',1,'a',2,'B',3);
out = [out, isequal(sort(string(fieldnames(fields))), ["B";"a";"z"]), ...
    isequal(isfield(fields, {'B','missing';'z','a'}), [true,false;true,true]), ...
    isequal(isfield(fields, ["z";"missing"]), [true;false]), ...
    isequal(size([ones(3,1),NaN(3,1)]), [3 2])];
end
""")
    code, _ = link(["equalProbe"], [root])
    scope = {}
    exec(code, scope)
    expected = [False, True, False, True, False, False, True, False, True, False, True] + [True] * 19
    assert scope["ENTRIES"]["equalProbe"]().tolist() == expected

print("PASS compiled equality, text trimming, extraction and loop exit against MATLAB R2025a")
