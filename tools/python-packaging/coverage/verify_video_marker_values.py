"""Check source-compiled Video Marker declarations, CSV and frame-cache behavior."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from declaration_plan import source_plan
from link_matlab import link, runtime_requirements
from matlab_subset import (AnonymousFunction, NumericalError, StructVector, Text, cast_numeric, index_tensor,
                           invoke_handle, scalar, sort_vector_with_indices, struct)

root = Path(__file__).resolve().parents[3] / "apps" / "image_measurement" / "video_marker"
nodes = source_plan(root, "fixture")["nodes"]
preset_choice = next(node for node in nodes if node["Id"] == "skeletonPreset")
assert preset_choice["Configuration"]["Choices"] == [
    "Hindlimb (5 points)", "Three-point chain", "Five-point chain",
]

# A standalone callback can receive a reader created outside its own closure.
targets = set()
link(["video_marker.videoSource.readFrame"], [root], target_references=targets)
assert runtime_requirements(targets) == ({"video_runtime.py"}, ["video"])

symbols = ["markerCsv.readFile", "markerCsv.writeFile",
           "frameAnnotations.emptyAnnotations", "frameAnnotations.setFramePoints",
           "videoSource.createDecodedFrameCache"]
entries = ["video_marker." + name for name in symbols]
code, _ = link(entries, [root])
scope = {}
exec(code, scope)
read, write, empty, set_points, create_cache = (
    scope["ENTRIES"][entry] for entry in entries)

with TemporaryDirectory(prefix="LabKit Video Marker CSV ") as folder:
    target = Path(folder) / "markers.csv"
    names = np.array([["hip"], ["knee"]])
    skeleton = struct(schemaVersion=1, pointIds=names, pointNames=names, edges=np.array([[1, 2]]))
    annotations = set_points(empty(2, 2), 1, np.array([[10., 20.], [30., 40.]]), Text("confirmed"))
    video = struct(path=Text("synthetic.avi"), frameCount=2, frameRate=10, duration=.2, height=72, width=96)
    calibration = struct(referencePixels=40, referenceLength=2, unit=Text("mm"), pixelsPerUnit=20,
                         isCalibrated=True, referenceLine=np.empty((0, 0)))
    write(str(target), annotations, skeleton, video, calibration)
    assert target.read_text().splitlines()[2:] == [
        "frame_index,time_s,frame_status,hip__x_px,hip__y_px,knee__x_px,knee__y_px",
        "1,0,confirmed,10,20,30,40",
        "2,0.1,empty,,,,",
    ]
    restored = read(str(target))
    np.testing.assert_array_equal(restored["skeleton"]["pointNames"], [["hip"], ["knee"]])
    for key in ("coords", "frameStatus", "frameSource", "anchorRevision", "trackingConfidence"):
        np.testing.assert_array_equal(restored["annotations"][key], annotations[key])
    assert restored["annotations"]["anchorRevision"].dtype == np.uint64

decoded = []


def decode(index):
    decoded.append(index)
    return np.full((2, 3), index)


decoder = AnonymousFunction(decode, 1)
assert scalar(decoder)
cache = create_cache(decoder, 2)
assert scalar(cache["readFrame"])
for index in (1, 2, 1, 3, 2):
    np.testing.assert_array_equal(invoke_handle(cache["readFrame"], 1, index), np.full((2, 3), index))
assert decoded == [1, 2, 3, 2]
invoke_handle(cache["reset"], 0, 1, np.full((2, 3), 11))
np.testing.assert_array_equal(invoke_handle(cache["readFrame"], 1, 1), np.full((2, 3), 11))
assert decoded == [1, 2, 3, 2]
np.testing.assert_array_equal(cast_numeric([-1., .5, np.inf, np.nan], "uint64"),
                               np.array([0, 1, 2**64 - 1, 0], dtype=np.uint64))
print("PASS Video Marker preset choices, marker CSV round trip and decoded-frame cache")


with TemporaryDirectory(prefix="LabKit dimension sort ") as folder:
    source = Path(folder)
    (source / "sortDimensionProbe.m").write_text("""function [rows, columns, indices, singleton] = sortDimensionProbe()
values = [3 1 3; 2 4 2];
rows = sort(values, 2);
[columns, indices] = sort(values, 1, "descend");
singleton = sort(values, 3);
end
""", encoding="utf-8")
    (source / "nameProbe.m").write_text("""function [valid, unique] = nameProbe()
valid = matlab.lang.makeValidName({'Left hip';'4-toe';'a#b';'#';'a _b'}, ...
    ReplacementStyle="delete");
unique = matlab.lang.makeUniqueStrings({'hip';'hip';'hip_1';'kip';'hip'});
end
""", encoding="utf-8")
    (source / "languageProbe.m").write_text("""function [valid,values,ia,ib] = languageProbe(name,left,right,order)
valid = isvarname(name);
[values,ia,ib] = intersect(left,right,order);
end
""", encoding="utf-8")
    code, _ = link(["sortDimensionProbe", "nameProbe", "languageProbe"], [source])
    scope = {}
    exec(code, scope)
    rows, columns, indices, singleton = scope["ENTRIES"]["sortDimensionProbe"]()
    np.testing.assert_array_equal(rows, [[1, 3, 3], [2, 2, 4]])
    np.testing.assert_array_equal(columns, [[3, 4, 3], [2, 1, 2]])
    np.testing.assert_array_equal(indices, [[1, 2, 1], [2, 1, 2]])
    np.testing.assert_array_equal(singleton, [[3, 1, 3], [2, 4, 2]])
    _, row_order = sort_vector_with_indices(rows, 2, "descend")
    np.testing.assert_array_equal(row_order, [[2, 3, 1], [3, 1, 2]])
    valid, unique = scope["ENTRIES"]["nameProbe"]()
    assert valid == ["LeftHip", "x4toe", "ab", "x", "a_b"]
    assert unique == ["hip", "hip_2", "hip_1", "kip", "hip_3"]
    assert valid.shape == unique.shape == (5, 1)
    language = scope["ENTRIES"]["languageProbe"]
    for name, expected in (("alpha", True), ("a_9", True), ("arguments", True), ("End", True),
                           ("end", False), ("\u00e9", False), ("x\u0301", False), ("9name", False),
                           ("a" * 63, True), ("a" * 64, False), ("", False), (1, False)):
        valid, values, left, right = language(name, [[3, 2, 3, 1]], [[1, 3, 3]], "stable")
        assert valid == expected
        np.testing.assert_array_equal(values, [[3, 1]])
        np.testing.assert_array_equal(left, [[1], [4]])
        np.testing.assert_array_equal(right, [[2], [1]])
    _, values, left, right = language("name", [["z"], ["a"], ["z"], ["x"]], [["z", "a"]], "sorted")
    np.testing.assert_array_equal(values, [["a"], ["z"]])
    np.testing.assert_array_equal(left, [[2], [1]])
    np.testing.assert_array_equal(right, [[2], [1]])
    _, values, left, right = language("name", [[np.nan, 3, np.inf]], [[np.nan, np.inf]], "sorted")
    np.testing.assert_array_equal(values, [[np.inf]])
    np.testing.assert_array_equal(left, [[3]])
    np.testing.assert_array_equal(right, [[2]])
print("PASS compiled MATLAB identifier deletion, unique suffixes and column shape")
print("PASS compiled portable identifier validation and MATLAB vector intersection")
print("PASS compiled explicit dimension sort, stable ties and one-based indices")

tensor = np.arange(24).reshape(3, 4, 2, order="F")
np.testing.assert_array_equal(index_tensor(tensor, np.array([[2], [1]]), slice(None), 1),
                              tensor[[1, 0], :, 0])
print("PASS column-shaped tensor indices preserve MATLAB ordering")

with TemporaryDirectory(prefix="LabKit folded subscripts ") as folder:
    source = Path(folder)
    (source / "foldedSubscripts.m").write_text("""function [row, column, corner, updated] = foldedSubscripts(data)
row = data(2, :);
column = data([2 1], end);
corner = data(end, end);
data(1, end-1:end) = [70 90];
updated = data;
end
""", encoding="utf-8")
    code, _ = link(["foldedSubscripts"], [source])
scope = {}
exec(code, scope)
data = np.arange(1, 13, dtype=float).reshape(2, 3, 2, order="F")
original = data.copy()
row, column, corner, updated = scope["ENTRIES"]["foldedSubscripts"](data)
np.testing.assert_array_equal(row, [[2, 4, 6, 8, 10, 12]])
np.testing.assert_array_equal(column, [[12], [11]])
assert np.isscalar(corner) and corner == 12
expected = original.copy(order="F")
expected.reshape(2, 6, order="F")[0, -2:] = [70, 90]
np.testing.assert_array_equal(updated, expected)
np.testing.assert_array_equal(data, original)
print("PASS compiled two-subscript tensor reads, folded end, and shape-preserving assignment")


with TemporaryDirectory(prefix="LabKit typed map ") as folder:
    source = Path(folder)
    (source / "mapProbe.m").write_text("""function [before,after,found,last,typed,missing] = mapProbe()
mapping = containers.Map(KeyType="char",ValueType="any");
mapping("entry") = [1 2];
alias = mapping;
before = alias("entry");
before(1) = 10;
alias("entry") = [3 4];
after = mapping("entry");
found = isKey(mapping,{'entry','missing'});
paired = containers.Map({'repeat','repeat'},{1,2});
last = paired('repeat');
numeric = containers.Map('KeyType','int32','ValueType','double');
numeric(int32(2)) = 3;
typed = isa(numeric,"containers.Map") && isKey(numeric,2.1);
missing = "";
try
    missing = mapping("missing");
catch err
    missing = string(err.identifier);
end
end
""", encoding="utf-8")
    code, _ = link(["mapProbe"], [source])
    scope = {}
    exec(code, scope)
    before, after, found, last, typed, missing = scope["ENTRIES"]["mapProbe"](_m_nargout=6)
    np.testing.assert_array_equal(np.atleast_2d(before), [[10, 2]])
    np.testing.assert_array_equal(np.atleast_2d(after), [[3, 4]])
    np.testing.assert_array_equal(found, [[True, False]])
    assert last == 2 and typed and missing == "MATLAB:Containers:Map:NoKey"

figure_root = root.parents[1] / "labkit_core" / "figure_studio"
entry = "figure_studio.figureDocument.duplicatePanels"
code, _ = link([entry], [figure_root])
scope = {}
exec(code, scope)
panel = {"id": Text("panel-1"), "name": Text("Source"), "geometry": np.array([[.05, .1, .4, .6]])}
node = {"id": Text("object-1"), "panelId": Text("panel-1"), "parentId": Text(""), "groupId": Text("")}
child = {**node, "id": Text("object-2"), "parentId": node["id"], "groupId": node["id"]}
document = {"panels": StructVector([panel], fields=tuple(panel)),
            "nodes": StructVector([node, child], fields=tuple(node))}
duplicate, ids = scope["ENTRIES"][entry](document, np.array([["panel-1"]]), _m_nargout=2)
assert len(document["panels"]) == 1 and len(document["nodes"]) == 2
assert ids.tolist() == [["panel-2"]]
assert duplicate["nodes"][-1]["parentId"] == duplicate["nodes"][-1]["groupId"] == duplicate["nodes"][-2]["id"]
print("PASS compiled Map handle semantics, typed keys, and Figure Studio panel duplication")
