"""Exercise translated MATLAB page, subscript and alpha-channel semantics."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from scipy import sparse
from PySide6.QtGui import QImage

from link_matlab import link
from graph_runtime import graph, connected_components
from matlab_numeric import binary_contours, eigenpairs, linear_subscripts, page_inverse, page_product, quarter_turns
from sparse_runtime import dmperm
from matlab_values import Cell, NumericalError, Unsupported
from matlab_subset import (assign_index, assign_index2, assign_tensor, find, index, index2, index_tensor,
                           right_divide, row, times)

# Page-shaped numeric selectors preserve every index dimension, even
# for a column source. Logical selection always gathers a column.
query = np.array([[[6, 2], [1, 5]]])
for source in (np.arange(1, 7).reshape(2, 3, order="F"), np.arange(1, 7)[:, None]):
    np.testing.assert_equal(index(source, query), query)
    np.testing.assert_equal(index(source, query > 3), [[1], [4]])

for stored in (np.array([["x"]]), np.array([[5.]])):
    assert index(stored, np.ones(1)).shape == (1, 1)
    assert index(stored, np.ones(3)).shape == (1, 3)
    assert index(stored, np.ones((3, 1))).shape == (3, 1)

# Two subscripts select Cartesian axes, even when one selector is a
# single stored array, an empty matrix or a matrix of repeated indices.
# A scalar occupies exactly one row and column. Repeated selectors
# can expand either dimension, but cannot read a second source element.
for item in (2.5, np.float32(2), np.uint16(3), np.complex64(1 + 2j), np.bool_(True), np.array(4.)):
    twice = np.array([1, 1])
    plane = index_tensor(item, slice(None), slice(None), 1)
    np.testing.assert_equal(plane, np.asarray(item).reshape(1, 1))
    repeated = index_tensor(item, 1, 1, twice)
    np.testing.assert_equal(repeated, np.full((1, 1, 2), item))
    pages = assign_tensor(item, plane, slice(None), slice(None), 2)
    np.testing.assert_equal(pages, repeated)
    result = index2(item, slice(None), twice)
    assert result.dtype == np.asarray(item).dtype
    np.testing.assert_equal(result, np.full((1, 2), item))
    np.testing.assert_equal(index2(item, twice, twice), np.full((2, 2), item))
    assert index2(item, False, twice).shape == (0, 2)
    try:
        index2(item, 1, 2)
    except NumericalError as exc:
        assert exc.identifier == "MATLAB:badsubscript"
    else:
        raise AssertionError("a scalar has no second column")

fixture = np.arange(1., 7.).reshape(3, 2)
np.testing.assert_array_equal(index2(fixture, np.array(2.), np.arange(1, 3)), [[3, 4]])
assert index2(fixture, np.empty((0, 0)), np.arange(1, 3)).shape == (0, 2)
np.testing.assert_array_equal(index2(fixture, np.array([[3, 2], [1, 1]]), np.array([2, 1])),
                              [[6, 5], [2, 1], [4, 3], [2, 1]])

# An explicit second subscript keeps the growing axis even at 1-by-1.
for dtype in (np.float64, np.float32, np.uint8, np.bool_, np.complex64):
    column = np.empty((0, 1), dtype=dtype)
    for i in range(1, 5):
        column = assign_index2(column, i, 1, i % 2)
        assert column.shape == (i, 1) and column.dtype == dtype
    np.testing.assert_array_equal(column, [[1], [0], [1], [0]])
    for initial in (dtype(1), np.array(1, dtype=dtype), column[:1]):
        np.testing.assert_array_equal(assign_index2(initial, 2, 1, 0), [[1], [0]])
        np.testing.assert_array_equal(assign_index2(initial, 1, 2, 0), [[1, 0]])

# Noncontiguous two-subscript growth preserves the old upper left block.
for a, r, c, value in ((np.eye(2), 4, 4, 0), (np.ones((2, 1), dtype=np.float32), 5, 1, 3j),
                       (np.ones((1, 3), dtype=np.uint8), 1, 5, 262)):
    grown = assign_index2(a, r, c, value)
    expected = np.zeros((r, c), dtype=np.result_type(a.dtype, np.complex64) if np.iscomplexobj(value) else a.dtype)
    expected[:a.shape[0], :a.shape[1]] = a
    expected[-1, -1] = 255 if value == 262 else value
    assert grown.dtype == expected.dtype
    np.testing.assert_equal(grown, expected)

# Entire rows and columns use scalar expansion even with skipped indices.
all_entries = slice(None)
for dtype in (np.float64, np.float32, np.uint8, bool):
    start = np.ones((2, 3), dtype=dtype)
    for transpose in (False, True):
        grown = (assign_index2(start.T, all_entries, 4, 2).T if transpose
                 else assign_index2(start, 4, all_entries, 2))
        assert grown.dtype == dtype
        np.testing.assert_equal(grown, np.array([[1]*3, [1]*3, [0]*3, [2]*3], dtype=dtype))
np.testing.assert_equal(assign_index2(np.empty((0, 0)), 3, all_entries, [[1], [2]]),
                        [[0, 0], [0, 0], [1, 2]])
assert assign_index2(np.empty((2, 0)), 4, all_entries, 2).shape == (4, 0)
assert assign_index2(np.empty((0, 4)), all_entries, 5, 2).shape == (0, 5)
assert assign_index2(np.empty((0, 0)), all_entries, 5, 2).shape == (1, 5)
for invalid in (np.arange(3), np.ones((2, 2)), np.empty((0, 0))):
    with np.testing.assert_raises(NumericalError):
        assign_index2(np.eye(4), 6, all_entries, invalid)

# MATLAB scalar linear growth, including a one-element array from indexing.
for initial, key, value, expected, dtype in (
    (3, 2, 4, [[3, 4]], np.float64),
    (np.array([[3.]]), np.array([[3], [4]]), [1, 2], [[3, 0, 1, 2]], np.float64),
    (np.float32(4), 4, 1.3, [[4, 0, 0, 1.3]], np.float32),
    (np.uint8(197), 2, 334, [[197, 255]], np.uint8),
    (False, 2, 4, [[False, True]], np.bool_),
    (np.complex64(1 + 2j), 2, 7, [[1 + 2j, 7]], np.complex64),
    (3., 1, np.array([]), [[]], np.float64),
):
    grown = assign_index(initial, key, value)
    assert grown.dtype == dtype
    np.testing.assert_array_equal(grown, np.asarray(expected, dtype=dtype))
print("PASS scalar linear assignment grows rows and retains the destination class")

# MATLAB [z ones(2,1)] retains both imaginary components.
z = np.array([[1 + 2j], [3 - 4j]])
joined = row([z, np.ones((2, 1))])
assert joined.dtype == np.complex128
np.testing.assert_array_equal(joined, [[1 + 2j, 1], [3 - 4j, 1]])
try:
    row([z, np.ones((2, 1), dtype=np.float32)])
except Unsupported:
    pass
else:
    raise AssertionError("mixed-precision complex columns must stay unsupported")


# MATLAB single([5 6; 7 8; -1 2]) / single([2 1; 0 4])
pixels = np.array([[5, 6], [7, 8], [-1, 2]], dtype=np.float32)
factor = np.array([[2, 1], [0, 4]], dtype=np.float32)
product = times(pixels, factor)
assert product.dtype == np.float32
np.testing.assert_array_equal(product, [[10, 29], [14, 39], [-2, 7]])
try:
    times(pixels, pixels)
except NumericalError:
    pass
else:
    raise AssertionError("incompatible inner dimensions accepted")
scaled = right_divide(pixels, factor)
assert scaled.dtype == np.float32
np.testing.assert_array_equal(scaled, [[2.5, .875], [3.5, 1.125], [-.5, .625]])

# Cover more than one iterator block and retain the indices' shape.
for shape in [(135, 122), (15, 9, 122)]:
    indices = np.arange(1, np.prod(shape) + 1).reshape(-1, 1)
    actual = linear_subscripts(shape, indices, outputs=len(shape))
    for coordinate, expected in zip(actual, np.indices(shape)):
        assert coordinate.dtype == np.float64
        np.testing.assert_array_equal(coordinate, expected.reshape(-1, 1, order="F") + 1)

# Index outputs are double even when the matching values are not.
for data in (np.array([0, 2], dtype=np.uint8), np.array([3, 2], dtype=np.float32)):
    rows, columns, hits = find(data, outputs=3)
    assert find(data).dtype == rows.dtype == columns.dtype == np.float64
    assert hits.dtype == data.dtype
    np.testing.assert_equal(np.atleast_1d(hits), data[data != 0])

compact = np.array([5., 7., 9.])
np.testing.assert_array_equal(index(compact, np.array([[3.], [1.]])), [9., 5.])
np.testing.assert_array_equal(index(compact[:, None], np.array([[3., 1.]])), [[9.], [5.]])

matrices = np.stack((np.diag([2., 3.]), np.array([[4., 2.], [2., 4.]])), axis=2)
identity = np.repeat(np.eye(2)[:, :, None], 2, axis=2)
np.testing.assert_allclose(page_product(matrices, page_inverse(matrices)), identity, atol=1e-14)
vectors, diagonal = eigenpairs(matrices[:, :, 1], outputs=2)
np.testing.assert_allclose(matrices[:, :, 1] @ vectors, vectors @ diagonal, atol=1e-14)
np.testing.assert_array_equal(connected_components(graph([1], [3], [], 4)), [[1, 2, 1, 3]])
pattern = np.eye(4)
pattern[0, 2] = pattern[2, 0] = 1
p, q, r, c = dmperm(pattern, outputs=4)
np.testing.assert_array_equal(p, q)
np.testing.assert_array_equal(r, c)
np.testing.assert_array_equal(r, [[1, 3, 4, 5]])
np.testing.assert_array_equal(p, [[1, 3, 2, 4]])
pattern[0, 2] = 0
for invalid in (lambda: right_divide(pixels[:, :, None], factor),
                lambda: right_divide(pixels, np.zeros_like(factor)),
                lambda: dmperm(pattern, outputs=4), lambda: eigenpairs(pattern, outputs=1),
                lambda: binary_contours(pattern, [.2, .2])):
    try:
        invalid()
    except Unsupported:
        continue
    raise AssertionError("input outside the linked domain was accepted")
try:
    quarter_turns(matrices, .5)
except NumericalError:
    pass
else:
    raise AssertionError("fractional turn accepted")

with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "Plane.m").write_text(
        """classdef Plane
methods (Static)
function moved = slide(a)
moved = circshift(a, [1 -1 0]);
end
end
end
""", encoding="utf-8")
    (root / "pageProbe.m").write_text(
        """function [left, right, swapped, moved, indices, part, cells] = pageProbe(a, rows, cols)
left = rot90(a);
right = rot90(a, -1);
swapped = permute(flip(flip(a, 2), 2), [2 1 3]);
moved = Plane.slide(a);
indices = sub2ind([2 3], rows, cols);
part = imag(complex(rows, cols));
cells = mat2cell(a, [1 1], [2 1], 3);
end
""", encoding="utf-8")
    (root / "readProbe.m").write_text(
        """function [pixels, palette, alpha, single] = readProbe(path)
[pixels, palette, alpha] = imread(path);
single = imread(path);
end
""", encoding="utf-8")
    (root / "shuffleProbe.m").write_text(
        """function [order, draws] = shuffleProbe(seed)
s = RandStream('mt19937ar','Seed',seed);
order = randperm(s,6);
draws = randi(s,4,1,5);
end
""", encoding="utf-8")
    (root / "assignProbe.m").write_text(
        """function labels = assignProbe(labels, x)
labels(:,2) = x;
labels(end+1,:) = [1.5 4];
labels(1) = 6;
end
""", encoding="utf-8")
    (root / "diagProbe.m").write_text(
        """function [band, lower] = diagProbe(x, k)
band = diag(x, k);
lower = diag(band, -k);
end
""", encoding="utf-8")
    (root / "medianProbe.m").write_text(
        """function [rows, cols, next] = medianProbe(values)
rows = movmedian(values, 2, 2);
cols = movmedian(values, 3);
next = movmedian(values, [0 1], 1);
end
""", encoding="utf-8")
    (root / "rankProbe.m").write_text(
        """function [small, big, order, groups, upper, d, contour, means, totals] = rankProbe(values, mat)
small = mink(values, 2, 2);
[big, order] = maxk(values, 2, 2);
[~, ~, groups] = unique(values, 'rows', 'stable');
upper = chol(mat);
d = eig(mat);
means = movmean(values, 2, 2);
totals = movsum(values, [0 1], 1);
contour = contourc([0 0 0 0;0 1 1 0;0 1 1 0;0 0 0 0], [.5 .5]);
end
""", encoding="utf-8")
    (root / "sampleProbe.m").write_text(
        """function order = sampleProbe(n, k)
s = RandStream('mt19937ar','Seed',0);
order = randperm(s,n,k);
end
""", encoding="utf-8")
    (root / "forwardProbe.m").write_text(
        """function total = forwardProbe()
total = 0;
relay(@record);
    function record(value)
        total = value;
    end
end
function relay(target)
forward = @(x) target(x+1);
forward(6);
end
""", encoding="utf-8")
    (root / "solveProbe.m").write_text("function x=solveProbe(a,b)\nx=a\\b;\nend\n", encoding="utf-8")
    (root / "angleProbe.m").write_text("function y=angleProbe(x)\ny=tan(x);\nend\n", encoding="utf-8")
    (root / "elementProbe.m").write_text("function y=elementProbe(z,n)\ny=repelem(z,n);\nend\n", encoding="utf-8")
    (root / "repeatProbe.m").write_text("function y=repeatProbe(z,n)\ny=repmat(z,n,2);\nend\n", encoding="utf-8")
    (root / "momentProbe.m").write_text("function y=momentProbe(x,w)\ny=mean(x,3)*w;\nend\n", encoding="utf-8")
    (root / "powerProbe.m").write_text("function y=powerProbe(z,n)\ny=z^n;\nend\n", encoding="utf-8")
    (root / "clipProbe.m").write_text("function y=clipProbe(x)\ny=min(max(1,mean(x,2)),4);\nend\n", encoding="utf-8")
    (root / "cellPage.m").write_text("""function [old,new]=cellPage(x)
pages={x,x};
pages{2}(:,2,:)=pages{2}(:,1,:);
old=pages{1};
new=pages{2};
end
""", encoding="utf-8")
    (root / "scatterProbe.m").write_text("""function y=scatterProbe(x,ids,b)
y=x;
y(ids)=b;
end
""", encoding="utf-8")
    (root / "joinProbe.m").write_text("function y=joinProbe(a,b)\ny=[a b];\nend\n", encoding="utf-8")
    (root / "sizeProbe.m").write_text("""function [x,y,h,w,p,q] = sizeProbe(a,d)
[x,y] = size(a,d);
[h,w] = size(a);
[p,q] = size(a,3,1);
end
""", encoding="utf-8")
    (root / "tensorProbe.m").write_text("""function [slice, updated] = tensorProbe(original, updated)
slice = original(2,:,:);
updated(1,:,:) = slice;
end
""", encoding="utf-8")
    (root / "logicalProbe.m").write_text("""function [count, difference, overlap, paths, both] = logicalProbe(x)
count = x + x;
difference = x - x.';
overlap = x .* x.';
paths = x * x;
both = x & x.';
end
""", encoding="utf-8")
    (root / "repeatScalar.m").write_text("""function [across,down,block] = repeatScalar(a)
across = a([1 1]);
down = a([1;1]);
block = a([1 1;1 1]);
end
""", encoding="utf-8")
    (root / "reduceJoin.m").write_text("""function [up,across] = reduceJoin(pages)
plane = mean(pages,3);
up = [plane(1:2,:);plane];
across = [plane plane(:,1:2)];
end
""", encoding="utf-8")
    (root / "stackProbe.m").write_text("""function joined = stackProbe(dim, first, second)
joined = cat(dim, [], first, second);
end
""", encoding="utf-8")
    (root / "flagsProbe.m").write_text("""function [pages, copy, small, row] = flagsProbe(dims)
pages = false(2,3,4);
pages(:,2,3) = true(2,1);
copy = true(size(pages));
small = true(dims);
row = pages(:,2,3);
end
""", encoding="utf-8")
    (root / "cellRowProbe.m").write_text("""function a = cellRowProbe(empty)
batches = cell(1,4);
batches{2} = {7,8};
batches{4} = {9};
a = [empty batches{:}];
end
""", encoding="utf-8")
    (root / "rangeProbe.m").write_text("""function z = rangeProbe(a,d,b)
z = a:d:b;
end
""", encoding="utf-8")
    (root / "columnProbe.m").write_text("""function [value,n] = columnProbe(z)
value = cell(1,size(z,2));
n = 0;
for col = z
    n = n+1;
    value{n} = col;
end
end
""", encoding="utf-8")
    code, _ = link([
        "rangeProbe", "columnProbe", "repeatScalar", "reduceJoin", "cellRowProbe", "flagsProbe", "stackProbe", "logicalProbe", "tensorProbe",
        "sizeProbe", "joinProbe", "solveProbe", "elementProbe", "repeatProbe",
        "momentProbe", "scatterProbe", "cellPage", "clipProbe", "powerProbe",
        "angleProbe", "forwardProbe", "sampleProbe", "pageProbe", "readProbe",
        "shuffleProbe", "rankProbe", "medianProbe", "diagProbe", "assignProbe",
    ], [root])
    scope = {}
    exec(code, scope)
    intervals = scope["ENTRIES"]["rangeProbe"]
    # Storage is observable in class(), indexed writes and MAT exports.
    for start, step, stop, expected, dtype in (
        (1, 1, 3, [1, 2, 3], np.float64),
        (4, -2, 0, [4, 2, 0], np.float64),
        (3, 1, 0, [], np.float64),
        (0, 0, 1, [], np.float64),
        (np.uint16(1), 0, 5, [], np.uint16),
        (0, np.float32(.3), .9, np.array([0, .3, .59999996, .9], dtype=np.float32), np.float32),
        (np.float32(1), .1, 1.3, np.array([1, 1.1, 1.2, 1.3], dtype=np.float32), np.float32),
        (1, np.float32(.5), 2, [1, 1.5, 2], np.float32),
        (np.array([[1]], dtype=np.float32), 1, 3, [1, 2, 3], np.float32),
        (np.uint8(3), -1, 0, [3, 2, 1, 0], np.uint8),
        (np.uint8(3), 1, 0, [], np.uint8),
        (1, 1, np.uint16(2), [1, 2], np.uint16),
        (np.uint8(250), 1, 255, [250, 251, 252, 253, 254, 255], np.uint8),
    ):
        result = intervals(start, step, stop)
        assert result.dtype == dtype, (start, step, stop, result.dtype)
        np.testing.assert_equal(result, expected)
    for args, reason in (
        ((np.uint8(1), 1, np.int16(3)), "mixedNonDoubleOperands"),
        ((np.uint8(1), .5, 2), "scalarDoubleMustBeIntegerValued"),
        ((np.uint8(250), 1, 257), "OutOfRange"),
    ):
        try:
            intervals(*args)
        except NumericalError as error:
            assert error.identifier == "MATLAB:colon:" + reason
        else:
            raise AssertionError(args)
    print("PASS translated scalar ranges retain double, single and integer storage and diagnostics")

    columns = scope["ENTRIES"]["columnProbe"]
    for dtype in (np.complex64, np.complex128):
        matrix = np.array([[2j, 1-2j, -4], [-1, 4j, 8+3j]], dtype=dtype)
        for sample in (matrix, matrix[:1], matrix[:, :1], matrix[0, 0]):
            result, count = columns(sample, _m_nargout=2)
            assert count == np.atleast_2d(sample).shape[1]
            assert len(result) == count
            for i, column in enumerate(result):
                assert np.asarray(column).dtype == dtype
                np.testing.assert_array_equal(np.atleast_2d(column), np.atleast_2d(sample)[:, i:i+1])
    for blank in (np.empty((0, 0)), np.empty((2, 0), dtype=bool), Cell(shape=(1, 0))):
        joined = scope["ENTRIES"]["cellRowProbe"](blank)
        assert isinstance(joined, Cell) and joined.shape == (1, 3) and joined == [7, 8, 9]
    flags = scope["ENTRIES"]["flagsProbe"]
    pages, copy, small, row_flags = flags(np.array([2, 0, 3, 1]), _m_nargout=4)
    assert all(x.dtype == bool for x in (pages, copy, small, row_flags))
    assert copy.shape == pages.shape == (2, 3, 4) and copy.all()
    assert small.shape == (2, 0, 3) and row_flags.shape == (2, 1) and row_flags.all()
    np.testing.assert_equal(np.flatnonzero(pages.ravel(order="F"))+1, [15, 16])
    assert flags(np.array([[2, 3, 1]]), _m_nargout=4)[2].shape == (2, 3)
    assert flags(np.array([]), _m_nargout=4)[2].shape == (0, 0)
    assert flags(np.array([2, -1]), _m_nargout=4)[2].shape == (2, 0)
    assert flags(-1.2, _m_nargout=4)[2].shape == (0, 0)
    with np.testing.assert_raises(NumericalError) as caught:
        flags(np.inf, _m_nargout=4)
    assert caught.exception.identifier == "MATLAB:nonaninf"
    for invalid in (np.array([[3], [4]]), np.eye(2), 2.5):
        with np.testing.assert_raises(NumericalError):
            flags(invalid, _m_nargout=4)
    with np.testing.assert_raises(Unsupported):
        flags(np.ones(33), _m_nargout=4)
    counts = scope["ENTRIES"]["logicalProbe"](np.array([[True, True], [False, True]]), _m_nargout=5)
    for actual, expected in zip(counts, ([[2, 2], [0, 2]], [[0, 1], [-1, 0]], np.eye(2), [[1, 2], [0, 1]], np.eye(2)), strict=True):
        np.testing.assert_equal(actual, expected)
    assert all(q.dtype == np.float64 for q in counts[:4]) and counts[4].dtype == bool
    pages = np.arange(24).reshape((2, 3, 4), order="F") + 7j
    for precision in (np.float32, np.float64):
        result, updated = scope["ENTRIES"]["tensorProbe"](pages, np.zeros_like(pages.real, dtype=precision), _m_nargout=2)
        np.testing.assert_equal(result, pages[1:2])
        assert updated.dtype == np.result_type(precision, np.complex64)
        np.testing.assert_equal(updated[0], pages[1])
        np.testing.assert_equal(updated[1], np.zeros((3, 4)))
    shape = scope["ENTRIES"]["sizeProbe"]
    volume = np.empty((2, 3, 4))
    for query, result in (([2, 1], (3, 2)), ([[1], [4]], (2, 1)), ([2, 2], (3, 3))):
        assert shape(volume, np.array(query), _m_nargout=6) == (*result, 2, 12, 4, 2)
    for invalid in ([3], [], [2, 3, 4], [0, 2], [1.5, 1], [[1, 2], [1, 2]]):
        with np.testing.assert_raises(NumericalError):
            shape(volume, np.array(invalid), _m_nargout=6)
    print("PASS size queries distinguish requested dimensions from collapsed trailing pages")
    for dtype in (np.float32, np.float64):
        cube = np.arange(36, dtype=dtype).reshape(3, 4, 3)
        up, across = scope["ENTRIES"]["reduceJoin"](cube)
        face = cube[:, :, 1]
        np.testing.assert_array_equal(up, np.vstack([face[:2], face]), strict=True)
        np.testing.assert_array_equal(across, np.hstack([face, face[:, :2]]), strict=True)
    print("PASS row and column concatenation after a trailing page reduction")
    join = scope["ENTRIES"]["joinProbe"]
    for dtype in (np.float64, np.float32, np.uint8, np.bool_):
        a = np.arange(12).reshape((2, 3, 2), order="F").astype(dtype)
        b = a[:, :1, :]
        joined = join(a, b)
        assert joined.dtype == dtype
        np.testing.assert_array_equal(joined, np.concatenate([a, b], axis=1))
        np.testing.assert_array_equal(join(a, np.empty((0, 0))), a)
    try:
        join(a, np.ones((2, 1, 3), dtype=bool))
    except NumericalError as error:
        assert error.identifier == "MATLAB:catenate:dimensionMismatch"
    else:
        raise AssertionError("inconsistent page counts accepted")
    stack = scope["ENTRIES"]["stackProbe"]
    for dtype in (np.float64, np.float32, np.uint8, np.bool_):
        volume = (np.arange(120) % 3).reshape((2, 5, 3, 4), order="F").astype(dtype)
        for dim in range(1, 5):
            front, back = np.split(volume, [1], axis=dim - 1)
            actual = stack(np.array([[dim]]), front, back)
            assert actual.dtype == dtype
            np.testing.assert_array_equal(actual, volume)
        np.testing.assert_array_equal(join(volume[:, :1], volume[:, 1:]), volume)
        np.testing.assert_array_equal(stack(4, volume[..., 0], volume[..., 1:]), volume)
        np.testing.assert_array_equal(stack(5, volume, volume), np.stack([volume, volume], axis=4))
    for dtype in (np.float32, np.float64, np.int16, np.uint8, np.complex64, np.complex128):
        data = np.arange(6, dtype=dtype).reshape(2, 3, order="F")
        if np.iscomplexobj(data):
            data += 2j
        mask = np.eye(2, 3, dtype=bool)
        for front, back in ((mask, data), (data, mask)):
            joined = stack(3, front, back)
            assert joined.dtype == dtype
            np.testing.assert_equal(joined, np.stack((front, back), axis=2))
    for dtype in (np.float32, np.float64):
        real = np.arange(6, dtype=dtype).reshape(2, 3, order="F")
        z = real + 1j * (real + 2)
        for front, back in ((z, real), (real, z), (z, z.conj())):
            joined = stack(3, front, back)
            assert joined.dtype == z.dtype
            np.testing.assert_equal(joined, np.stack((front, back), axis=2))
    with np.testing.assert_raises(Unsupported):
        stack(3, z.astype(np.complex64), real)
    for dim in (0, -1, 1.5, np.nan, [1, 3], 2):
        expected = "dimensionMismatch" if dim == 2 else "invalidDimension"
        with np.testing.assert_raises(NumericalError) as caught:
            stack(dim, volume, volume[:, :, :1])
        assert caught.exception.identifier == f"MATLAB:catenate:{expected}"
    print("PASS dimensioned concatenation preserves page order, class and mismatch errors")
    solve = scope["ENTRIES"]["solveProbe"]
    # Dense square and full-column-rank rectangular systems, checked in MATLAB.
    a = np.array([[3, 1+2j], [1-2j, 5]])
    b = np.array([[1., 2.], [4., 5.]])
    expected = [[.1-.8j, .5-1j], [1.1+.2j, 1.3+.4j]]
    answer = solve(a, b)
    assert answer.dtype == np.complex128
    np.testing.assert_allclose(answer, expected, rtol=1e-13)
    x = solve(np.array([[2., -1.], [3., 4.]]), np.array([[1+2j], [5-3j]]))
    np.testing.assert_allclose(x, np.array([[9+5j], [7-12j]]) / 11, rtol=1e-13)
    x = solve(np.vstack((a, [1j, 1])), np.array([[1], [4], [2+3j]]))
    np.testing.assert_allclose(x, np.array([[141-167j], [175+117j]]) / 176, rtol=1e-13)
    for invalid in (a.astype(np.complex64), a[:, :, None], np.zeros_like(a)):
        try:
            solve(invalid, b)
        except Unsupported:
            continue
        raise AssertionError("Expected unsupported dense system")
    scatter = scope["ENTRIES"]["scatterProbe"]
    for shape in [(4, 1), (2, 2)]:
        ids = np.array([3., 2., 4., 1.]).reshape(shape, order="F")
        values = np.array([[10., 30.], [20., 40.]])
        np.testing.assert_array_equal(scatter(np.zeros(4), ids, values), [40., 20., 10., 30.])
    rgb = np.arange(18, dtype=np.float32).reshape(2, 3, 3)
    old, new = scope["ENTRIES"]["cellPage"](rgb.copy())
    np.testing.assert_array_equal(old, rgb)
    np.testing.assert_array_equal(new, rgb[:, [0, 0, 2], :])
    for dtype in (np.float32, np.float64):
        clipped = scope["ENTRIES"]["clipProbe"](np.array([[0, 0], [2, 3], [4, 6]], dtype=dtype))
        assert clipped.dtype == dtype
        np.testing.assert_array_equal(clipped, [[1], [2.5], [4]])
    elements = scope["ENTRIES"]["elementProbe"]
    for dtype in (np.complex64, np.complex128):
        z = np.array([[1+2j, 3-4j]], dtype=dtype)
        out = elements(z, 2)
        assert out.dtype == dtype
        np.testing.assert_array_equal(out, [[1+2j, 1+2j, 3-4j, 3-4j]])
        np.testing.assert_array_equal(elements(z.T, np.array([[2, 1]])), [[1+2j], [1+2j], [3-4j]])
        np.testing.assert_array_equal(elements(dtype(1j), 2), [[1j, 1j]])
        assert elements(z, 0).shape == (1, 0) and elements(z.T, 0).shape == (0, 1)
        assert elements(z, 0).dtype == z.real.dtype
        assert elements(np.array([[1j, 2]], dtype=dtype), np.array([[0, 1]])).dtype == z.real.dtype
    for values, counts, label in (
        (z, 1j, "complexReplications"), (z, -1, "invalidReplications"),
        (z, np.nan, "invalidReplications"), (z, 1.5, "invalidReplications"),
        (z, np.ones((3, 1)), "mismatchedReplicationsVector"), (np.eye(2), 2, "twoInputNonVector"),
    ):
        try:
            elements(values, counts)
        except NumericalError as exc:
            assert exc.identifier == "MATLAB:repelem:" + label
        else:
            raise AssertionError("repelem accepted an invalid repetition")
    repeat = scope["ENTRIES"]["repeatProbe"]
    for dtype in (np.complex64, np.complex128):
        z = np.array([[1+2j], [3-1j]], dtype=dtype)
        repeated = repeat(z, 2)
        assert repeated.dtype == dtype
        np.testing.assert_array_equal(repeated, [[1+2j, 1+2j], [3-1j, 3-1j]] * 2)
        np.testing.assert_array_equal(repeat(dtype(1j), 1), [[1j, 1j]])
        assert repeat(z, 0).shape == (0, 2)
    moment = scope["ENTRIES"]["momentProbe"]
    x = np.arange(12., dtype=float).reshape(2, 3, 2)
    w = np.array([[2.], [0.], [-1.]])
    np.testing.assert_array_equal(moment(x, w), [[-3.5], [2.5]])
    np.testing.assert_array_equal(times(w.T, x.mean(2).T[:, :, None]), [[-3.5, 2.5]])
    try:
        times(np.ones((2, 1, 3)), np.ones((3, 2)))
    except Unsupported:
        pass
    else:
        raise AssertionError("a nontrivial third dimension is not a matrix")
    for value in (3., np.array([3.]), np.array([[3.]]), 3j, np.array([[3j]])):
        across, down, block = scope["ENTRIES"]["repeatScalar"](value)
        for actual, shape in zip((across, down, block), ((1, 2), (2, 1), (2, 2)), strict=True):
            expected = np.full(shape, np.asarray(value).item())
            np.testing.assert_array_equal(np.atleast_2d(actual), expected, strict=True)
    power = scope["ENTRIES"]["powerProbe"]
    for dtype in (np.float32, np.float64, np.complex64, np.complex128):
        actual = power(np.array([[3]], dtype=dtype), np.array([[2.]]))
        assert actual == 9 and np.asarray(actual).dtype == dtype
    for dtype in (np.complex64, np.complex128):
        assert [power(dtype(1j), k) for k in range(5)] == [1, 1j, -1, -1j, 1]
        assert isinstance(power(dtype(2+3j), 2), dtype)
        assert power(dtype(2+3j), 2) == -5+12j
    for dtype, exponent, result_class in ((np.float64, .5, np.float64), (np.float32, .5, np.float32),
                                          (np.float64, np.float32(.5), np.float32)):
        base = np.array([[5, 4], [4, 5]], dtype=dtype)
        actual = power(base, exponent)
        assert actual.dtype == result_class
        np.testing.assert_allclose(actual, [[2, 1], [1, 2]], rtol=4*np.finfo(result_class).eps)
        # An oblique rank-one stretch has two repeated eigenvalues.
        base = np.eye(3, dtype=dtype) + np.outer([1, 2, 3], [1, 2, 3]).astype(dtype)
        actual = power(base, exponent)
        np.testing.assert_allclose(actual @ actual, base, rtol=8*np.finfo(result_class).eps)
    with np.testing.assert_raises(NumericalError):
        power(np.zeros((2, 3)), .5)
    for z, n in ((1j, .5), (1j, -1), (1j, 1j), (np.eye(2), 2), (np.eye(2), .3),
                 (np.array([[1., 2.], [2., 1.]]), .5), (np.triu(np.ones((2, 2))), .5),
                 (np.eye(2, dtype=np.complex128), .5), (np.full((2, 2), np.nan), .5)):
        try:
            power(z, n)
        except Unsupported:
            continue
        raise AssertionError("out-of-domain matrix power accepted")
    tangent = scope["ENTRIES"]["angleProbe"]
    for dtype in (np.float32, np.float64, np.complex64, np.complex128):
        angles = np.array([[-np.pi / 4, 0], [np.pi / 6, np.pi / 4]], dtype=dtype)
        actual = tangent(angles)
        assert actual.dtype == angles.dtype
        np.testing.assert_allclose(actual, [[-1, 0], [1 / np.sqrt(3), 1]], rtol=4 * np.finfo(dtype).eps)
        assert tangent(angles[:, :0]).shape == (2, 0)
    assert tangent(0) == 0.0
    np.testing.assert_allclose(tangent(1j), 0.7615941559557649j, rtol=1e-14)
    try:
        tangent(np.array([1], dtype=np.int32))
    except Unsupported:
        pass
    else:
        raise AssertionError("integer tangent input accepted")
    assert scope["ENTRIES"]["forwardProbe"]() == 7
    pages = scope["ENTRIES"]["pageProbe"]
    # Independent MATLAB outputs include the stream position after shuffling.
    shuffle = scope["ENTRIES"]["shuffleProbe"]
    for seed, order, draws in ((0, [6, 3, 5, 1, 2, 4], [2, 3, 4, 4, 1]),
                               (17, [4, 3, 1, 2, 6, 5], [3, 3, 1, 2, 4])):
        actual, following = shuffle(seed)
        np.testing.assert_array_equal(actual, [order])
        np.testing.assert_array_equal(following, [draws])
    sample = scope["ENTRIES"]["sampleProbe"]
    for n, k, expected in ((4, 4, [4, 2, 3, 1]), (6, 3, [6, 4, 3]), (48, 3, [40, 43, 6])):
        np.testing.assert_array_equal(sample(n, k), [expected])
    values = np.array([[3., 3., 2.], [0., 4., 1.], [3., 3., 2.]])
    for dtype, expected in (
        (np.uint8, [[6, 0], [0, 255], [2, 4]]),
        (np.uint32, [[6, 0], [0, 334], [2, 4]]),
        (np.float32, [[6, -1.5], [0, 334], [1.5, 4]]),
        (np.bool_, [[True, True], [False, True], [True, True]]),
    ):
        assigned = scope["ENTRIES"]["assignProbe"](np.zeros((2, 2), dtype=dtype), np.array([[-1.5], [334.]]))
        assert assigned.dtype == dtype
        np.testing.assert_array_equal(assigned, expected)
    diagonal = scope["ENTRIES"]["diagProbe"]
    matrix_input = np.arange(1., 13.).reshape(3, 4)
    for data in (matrix_input, sparse.csc_matrix(matrix_input)):
        for k, expected in ((-1, [5, 10]), (0, [1, 6, 11]), (2, [3, 8])):
            band, lower = diagonal(data, float(k))
            assert sparse.issparse(band) == sparse.issparse(lower) == sparse.issparse(data)
            np.testing.assert_array_equal(band.toarray() if sparse.issparse(band) else band,
                                          np.array(expected)[:, None])
            np.testing.assert_array_equal(lower.toarray() if sparse.issparse(lower) else lower, np.diag(expected, -k))
        assert diagonal(data, 4)[0].shape == (0, 1)
    for shape in ((1, 1, 3), (1, 2, 3), (2, 2, 2)):
        with np.testing.assert_raises(NumericalError) as caught:
            diagonal(np.ones(shape), 1)
        assert caught.exception.identifier == "MATLAB:diag:firstInputMustBe2D"
    np.testing.assert_array_equal(diagonal(matrix_input[:, :, None], 1)[0], [[2], [7], [12]])
    median = scope["ENTRIES"]["medianProbe"]
    rows, cols, following = median(np.array([[1, 4, 2, 5], [3, 7, 2, 6], [7, 0, 1, 1]], dtype=np.float32))
    assert rows.dtype == cols.dtype == following.dtype == np.float32
    np.testing.assert_array_equal(rows, [[1, 2.5, 3, 3.5], [3, 5, 4.5, 4], [7, 3.5, .5, 1]])
    np.testing.assert_array_equal(cols, [[2, 5.5, 2, 5.5], [3, 4, 2, 5], [5, 3.5, 1.5, 3.5]])
    np.testing.assert_array_equal(following, [[2, 5.5, 2, 5.5], [5, 3.5, 1.5, 3.5], [7, 0, 1, 1]])
    for data, expected, dtype in (
        (np.array([[True, False, False, True]]), [1, .5, 0, .5], np.float64),
        (np.array([[1., np.nan, 5., 2.]]), [1., np.nan, np.nan, 3.5], np.float64),
        (np.array([[1, 4, 2, 5]], dtype=np.uint8), [1, 3, 3, 4], np.uint8),
        (np.array([[-1, -4, -2, -5, -128, 127]], dtype=np.int8), [-1, -3, -3, -4, -67, -1], np.int8),
        (np.array([[2**63-1, 2**63-2]], dtype=np.int64), [2**63-1, 2**63-1], np.int64),
    ):
        actual = median(data)[0]
        assert actual.dtype == dtype
        np.testing.assert_array_equal(actual, [expected])
    np.testing.assert_array_equal(median(np.array([[1., 4., 2., 5.]]))[1], [[2.5, 2, 4, 3.5]])
    assert median(np.empty((0, 3)))[1].shape == (0, 3)
    result = scope["ENTRIES"]["rankProbe"](values, np.array([[4., 2.], [2., 4.]]))
    for got, expected in zip(result, ([[2, 3], [0, 1], [2, 3]], [[3, 3], [4, 1], [3, 3]],
                                      [[1, 2], [2, 3], [1, 2]], [[1], [2], [1]],
                                      [[2, 1], [0, np.sqrt(3)]], [[2], [6]],
                                      [[.5, 2, 3, 3.5, 3.5, 3, 2, 1.5, 1.5, 2],
                                       [9, 3.5, 3.5, 3, 2, 1.5, 1.5, 2, 3, 3.5]],
                                      [[3, 3, 2.5], [0, 2, 2.5], [3, 3, 2.5]],
                                      [[3, 7, 3], [3, 7, 3], [3, 3, 2]]), strict=True):
        np.testing.assert_allclose(got, expected)
    row = np.array([[2., 1.]])
    col = np.array([[1., 3.]])
    for dtype in (np.bool_, np.uint8, np.uint16, np.float32, np.float64):
        a = np.arange(1, 19).reshape(2, 3, 3).astype(dtype)
        left, right, swapped, moved, indices, part, cells = pages(a, row, col)
        for result in (left, right, swapped, moved):
            assert result.dtype == dtype and not np.shares_memory(result, a)
        np.testing.assert_array_equal(left, a[:, ::-1, :].transpose(1, 0, 2))
        np.testing.assert_array_equal(right, a[::-1, :, :].transpose(1, 0, 2))
        np.testing.assert_array_equal(swapped, a.transpose(1, 0, 2))
        np.testing.assert_array_equal(moved, a[::-1, [1, 2, 0], :])
        np.testing.assert_array_equal(indices, [[2., 5.]])
        np.testing.assert_array_equal(part, col)
        np.testing.assert_array_equal(cells[1][0], a[1:, :2])
    try:
        pages(a, row, col + 1)
    except NumericalError:
        pass
    else:
        raise AssertionError("out-of-bounds subscript accepted")
    rgba = np.array([[[255, 0, 0, 0], [0, 255, 0, 128], [0, 0, 255, 255]]], dtype=np.uint8)
    path = str(root / "alpha.png")
    assert QImage(rgba.data, 3, 1, 12, QImage.Format.Format_RGBA8888).save(path)
    pixels, palette, alpha, single = scope["ENTRIES"]["readProbe"](path)
    assert pixels.dtype == alpha.dtype == np.uint8 and palette.shape == (0, 0)
    np.testing.assert_array_equal(pixels, rgba[:, :, :3])
    np.testing.assert_array_equal(alpha, rgba[:, :, 3])
    np.testing.assert_array_equal(single, [[[0, 0, 0], [0, 128, 0], [0, 0, 255]]])
print("PASS linked matrix pages, column-major indices and PNG transparency")
