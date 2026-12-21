"""Exercise translated MATLAB page, subscript and alpha-channel semantics."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtGui import QImage

from link_matlab import link
from graph_runtime import graph, connected_components
from matlab_numeric import binary_contours, eigenpairs, linear_subscripts, page_inverse, page_product, quarter_turns
from sparse_runtime import dmperm
from matlab_values import NumericalError, Unsupported
from matlab_subset import index, right_divide, row, times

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
        np.testing.assert_array_equal(coordinate, expected.reshape(-1, 1, order="F") + 1)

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
    (root / "angleProbe.m").write_text("function y=angleProbe(x)\ny=tan(x);\nend\n", encoding="utf-8")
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
    code, _ = link(["scatterProbe", "cellPage", "clipProbe", "powerProbe", "angleProbe", "forwardProbe", "sampleProbe", "pageProbe", "readProbe", "shuffleProbe", "rankProbe"], [root])
    scope = {}
    exec(code, scope)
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
    power = scope["ENTRIES"]["powerProbe"]
    for dtype in (np.complex64, np.complex128):
        assert [power(dtype(1j), k) for k in range(5)] == [1, 1j, -1, -1j, 1]
        assert isinstance(power(dtype(2+3j), 2), dtype)
        assert power(dtype(2+3j), 2) == -5+12j
    for z, n in ((1j, .5), (1j, -1), (1j, 1j), (np.eye(2), 2)):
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
