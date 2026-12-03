"""Check linear indexing of a scalar MATLAB struct."""
import numpy as np

from matlab_subset import NumericalError, StructVector, index, struct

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
