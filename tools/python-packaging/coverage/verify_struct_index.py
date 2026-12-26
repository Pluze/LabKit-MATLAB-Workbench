"""Check linear indexing of a scalar MATLAB struct."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from link_matlab import link

from matlab_subset import NumericalError, StructVector, assign_scalar_field, index, struct

for shape in ((0, 0), (0, 2), (1, 0)):
    for dtype in (float, np.float32, np.uint8, bool):
        assert assign_scalar_field(np.empty(shape, dtype=dtype), "value", 7) == {"value": 7}
for invalid in (np.array([1.]), np.empty((0, 0), dtype=str)):
    with np.testing.assert_raises(NumericalError):
        assign_scalar_field(invalid, "value", 7)

record = struct("value", 7)
assert index(record, 1) == record
assert index(record, np.array([True])) == [record]
empty = index(record, np.array([False]))
assert isinstance(empty, StructVector) and not empty and empty.fields == ("value",)
try:
    index(record, 2)
except NumericalError:
    pass
else:
    raise AssertionError("Scalar struct accepted an out-of-bounds index")
print("PASS scalar struct linear indexing and empty field preservation")

with TemporaryDirectory(prefix="LabKit struct append ") as directory:
    root = Path(directory)
    (root / "structAppendProbe.m").write_text("""function out = structAppendProbe()
s = struct('value', 7);
s(:) = [];
fromEmpty = [];
fromEmpty.value = 7;
emptyCell = {};
emptyCell.value = 7;
wasEmpty = fromEmpty.value==7 && emptyCell.value==7 && isequal(size(s), [0 0]);
s(end+1, 1) = struct('value', 11);
s(end+1, 1) = struct('value', 22);
c = repmat(struct('value', 0), 0, 1);
c(end+1, 1) = struct('value', 33);
r = repmat(struct('value', 0), 1, 0);
r(end+1, 1) = struct('value', 44);
h = struct('value', 10);
h(1, end+1) = struct('value', 20);
replica = repmat(struct('value', 7), [2 1]);
replica(1).value = 8;
out = [wasEmpty, isequal(size(s), [2 1]), s(1).value == 11, s(2).value == 22, ...
       isscalar(c), c.value == 33, isequal(size(r), [2 1]), isempty(r(1).value), r(2).value == 44, ...
       isequal(size(h), [1 2]), h(2).value == 20, ...
       isequal(size(replica), [2 1]), replica(1).value == 8, replica(2).value == 7, ...
       isequal(repmat(3,2), [3 3;3 3]), isequal(repmat("a",[2 1]), ["a";"a"]), ...
       isequal(size(repmat(7,[-1 2])), [0 2]), ...
       isequal(repmat({1;2},[2 2]), {1,1;2,2;1,1;2,2})];
end
""", encoding="utf-8")
    code, _ = link(["structAppendProbe"], [root])
scope = {}
exec(code, scope)
assert scope["ENTRIES"]["structAppendProbe"]().ravel().tolist() == [True] * 18
print("PASS compiled empty structure shape, column and row growth, and field-preserving gap fill")
