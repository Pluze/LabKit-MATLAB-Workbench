"""Verify the shared reader and generated Image Match source records."""
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from link_matlab import link
from image_files import read_image
from matlab_subset import GraphicsAxis, NumericalError, StructVector, Text, matlab_shape

root = Path(__file__).resolve().parents[3]
entry = "image_match.sourceFiles.readImages"
app = QApplication([])
with TemporaryDirectory(prefix="LabKit image records ") as directory:
    folder = Path(directory)
    rgba = np.array([[[20, 100, 230, 0], [40, 60, 0, 128]], [[9, 15, 25, 255], [99, 20, 2, 64]]], dtype=np.uint8)
    gray = np.array([[0, 1234], [40000, 65535]], dtype=np.uint16)
    for name, data, mode in (("alpha.png", rgba, QImage.Format.Format_RGBA8888),
                             ("gray.png", gray, QImage.Format.Format_Grayscale16)):
        image = QImage(data.data, data.shape[1], data.shape[0], data.strides[0], mode)
        assert image.save(str(folder / name))

    (folder / "readProbe.m").write_text(
        """function [records, stages] = readProbe(paths,normalize,allowEmpty)
stages = strings(0,1);
records = labkit.image.readFiles(paths,struct("Normalize",normalize,"AllowEmpty",allowEmpty,"progressFcn",@report));
    function report(event)
        stages(end+1,1) = event.stage;
    end
end
""", encoding="utf-8")
    (folder / "writeProbe.m").write_text(
        """function writeProbe(image,path)
buffer = zeros(size(image), class(image));
assert(isequal(buffer, zeros([size(image,1),size(image,2),size(image,3)], 'like', image)));
for channel = 1:size(image,3)
    buffer(:,:,channel) = image(:,:,channel);
end
labkit.image.writeFile(buffer,path);
end
""", encoding="utf-8"
    )
    preview = "image_match.imagePreview.presentationData.beforeAfterImage"
    manifest = "image_match.resultFiles.buildManifest"
    (folder / "resizeProbe.m").write_text(
        """function [fit,scale,smoothed,channels,locations] = resizeProbe(image, limit, useNearest)
method = "bilinear";
if useNearest, method = "nearest"; end
[fit,scale] = labkit.image.resizeToFit(image,MaxHeight=limit,MaxWidth=limit,AllowUpscale=true,Method=method);
smoothed = labkit.image.meanFilter2(image,2);
channels = squeeze(reshape([4 3 4],1,1,3));
[~,locations] = unique(channels,"stable");
end
""", encoding="utf-8")
    (folder / "imagePathProbe.m").write_text(
        """function [accepted, rejected, palette, turboColors] = imagePathProbe()
accepted = labkit.image.isSupportedPath("missing.TIFF");
rejected = labkit.image.isSupportedPath("image.PNG.txt");
palette = hot(4);
turboColors = turbo(2);
end
""", encoding="utf-8")
    (folder / "validateImageOption.m").write_text(
        """function validateImageOption(value, window)
validateattributes(value, {'numeric'}, {'scalar', 'finite', 'nonnegative', '<=', 1});
validateattributes(window, {'numeric'}, {'scalar', 'finite', 'positive'});
end
""", encoding="utf-8")
    (folder / "tensorProbe.m").write_text(
        """function [plane, folded, linear, changed] = tensorProbe()
stack = zeros(2, 3, 1, 2);
stack(:, :, :, 1) = [1 3 5; 2 4 6];
stack(:, :, :, 2) = [7 9 11; 8 10 12];
plane = stack(:, :, :, end);
folded = stack(:, :, end);
linear = stack([2 9 12]);
stack(1, 2, 1, 2) = -9;
changed = stack(1, 2, 1, 2);
end
""", encoding="utf-8")
    (folder / "normalizeProbe.m").write_text(
        """function [normalized, rgb, smoothed] = normalizeProbe(image, type, width)
if isempty(type)
    normalized = labkit.image.im2double(image);
else
    normalized = labkit.image.im2double(image, type);
end
rgb = labkit.image.ensureRgb(normalized);
smoothed = labkit.image.meanFilter2(rgb, width);
end
""", encoding="utf-8")
    (folder / "parserProbe.m").write_text(
        """function result = parserProbe(varargin)
parser = inputParser;
parser.FunctionName = 'parserProbe';
parser.addParameter('Alpha', 1, @(value) isnumeric(value));
parser.addParameter('Allow', 2);
parser.parse(varargin{:});
result = parser.Results;
end
""", encoding="utf-8")
    sources = set()
    code, _ = link(["parserProbe", "normalizeProbe", "tensorProbe", "imagePathProbe", "validateImageOption", "readProbe", "writeProbe", "resizeProbe", entry, preview, manifest],
                   [folder, root / "apps/image_measurement/image_match"], source_files=sources)
    assert {"im2double.m", "ensureRgb.m", "meanFilter2.m", "resizeToFit.m", "readFiles.m", "writeFile.m", "normalizePaths.m", "displayName.m"} <= {
        path.name for path in sources}
    scope = {}
    exec(code, scope)
    parse = scope["ENTRIES"]["parserProbe"]
    assert parse() == {"Allow": 2, "Alpha": 1}
    assert tuple(parse()) == ("Allow", "Alpha")
    assert parse("Alph", 3, "ALPHA", 4) == {"Allow": 2, "Alpha": 4}
    assert parse({"Alpha": 6}) == {"Allow": 2, "Alpha": 6}
    for inputs, error_id in (
        (("Other", 1), "UnmatchedParameter"), (("Al", 1), "AmbiguousParameter"),
        (("Alpha", "bad"), "ArgumentFailedValidation"), (("Alpha",), "ParamMissingValue"),
        (({"Alph": 6},), "UnmatchedParameter"),
    ):
        try:
            parse(*inputs)
        except NumericalError as error:
            assert error.identifier == f"MATLAB:InputParser:{error_id}"
        else:
            raise AssertionError(f"Expected inputParser to report {error_id}")
    normalize = scope["ENTRIES"]["normalizeProbe"]
    signed = np.array([[-32768, 0, 32767]], dtype=np.int16)
    values, color, filtered = normalize(signed, "", 1)
    np.testing.assert_array_equal(values, [[0., 32768 / 65535, 1.]])
    np.testing.assert_array_equal(color, np.repeat(values[:, :, None], 3, axis=2))
    np.testing.assert_array_equal(filtered, color)
    indexed, rgb, filtered = normalize(np.array([[0, 65535]], dtype=np.uint16), "indexed", 2)
    np.testing.assert_array_equal(indexed, [[1, 65536]])
    np.testing.assert_array_equal(filtered, np.repeat([[[32768.5], [65536.]]], 3, axis=2))
    _, _, masked = normalize(np.array([[1., 2.], [3., np.nan]]), "", 2)
    assert np.isnan(masked).all()
    for supplied, kind, identifier in (
        (signed, "bad", "labkit:image:im2double:InvalidImageType"),
        (signed.astype(np.int32), "", "labkit:image:im2double:UnsupportedClass"),
        (np.ones((2, 2, 2)), "", "labkit:image:ensureRgb:InvalidChannelCount"),
    ):
        try:
            normalize(supplied, kind, 1)
        except NumericalError as error:
            assert error.identifier == identifier
        else:
            raise AssertionError(f"Expected {identifier}")
    accepted, rejected, palette, turbo_colors = scope["ENTRIES"]["imagePathProbe"]()
    assert accepted and not rejected
    np.testing.assert_array_equal(palette, [[1, 0, 0], [1, 1, 0], [1, 1, .5], [1, 1, 1]])
    np.testing.assert_array_equal(turbo_colors, [[.18995, .07176, .23217], [.47960, .01583, .01055]])
    validate = scope["ENTRIES"]["validateImageOption"]
    validate(0, 1)
    validate(1, 1)
    for value, window, identifier in (
        (True, 1, "invalidType"), (np.array([1, 2]), 1, "expectedScalar"),
        (np.nan, 1, "expectedFinite"), (-1, 1, "expectedNonnegative"),
        (2, 1, "notLessEqual"), (0, 0, "expectedPositive"),
    ):
        try:
            validate(value, window)
        except NumericalError as error:
            assert error.identifier == f"MATLAB:{identifier}"
        else:
            raise AssertionError(f"Expected validation failure {identifier}")
    plane, folded, linear, changed = scope["ENTRIES"]["tensorProbe"]()
    np.testing.assert_array_equal(plane, [[7, 9, 11], [8, 10, 12]])
    np.testing.assert_array_equal(folded, plane)
    np.testing.assert_array_equal(linear, [2, 9, 12])
    assert changed.item() == -9
    probe = scope["ENTRIES"]["readProbe"]
    paths = np.array([[str(folder / "alpha.png")], [str(folder / "gray.png")]])
    records, stages = probe(paths, False, True)
    assert matlab_shape(records) == (2, 1)
    assert stages.ravel().tolist() == ["beforeRead", "afterRead"] * 2
    assert records[0]["image"].dtype == np.uint8 and records[1]["image"].dtype == np.uint16
    rgb = np.array([[[0, 0, 0], [20, 30, 0]], [[9, 15, 25], [25, 5, 1]]], dtype=np.uint8)
    np.testing.assert_array_equal(records[0]["image"], rgb)
    np.testing.assert_array_equal(records[1]["image"], gray)
    actual = scope["ENTRIES"][entry](paths)
    assert matlab_shape(actual) == (2, 1)
    assert [record["name"] for record in actual] == ["alpha.png", "gray.png"]
    np.testing.assert_allclose(actual[0]["image"], rgb / 255, rtol=0, atol=0)
    np.testing.assert_allclose(actual[1]["image"], np.repeat(gray[:, :, None], 3, axis=2) / 65535, rtol=0, atol=0)
    for path, error in (("", "NoPaths"), (str(folder / "invalid.csv"), "UnsupportedImageFile"),
                        (str(folder / "missing.png"), "ImageFileNotFound")):
        try:
            probe(path, True, False)
        except NumericalError as failure:
            assert failure.identifier == "labkit:image:" + error
        else:
            raise AssertionError(f"Missing expected image read error {error}")
    write = scope["ENTRIES"]["writeProbe"]
    output = folder / "nested" / "output"
    for extension in ("png", "tif"):
        path = output.with_suffix("." + extension)
        write(gray, str(path))
        np.testing.assert_array_equal(read_image(str(path)), gray)
        write(rgb, str(path))
        np.testing.assert_array_equal(read_image(str(path)), rgb)
    jpeg = output.with_suffix(".jpg")
    ramps = np.arange(16, dtype=np.uint8).reshape(4, 4) * 10
    write(ramps, str(jpeg))
    assert read_image(str(jpeg)).shape == ramps.shape
    blocked = folder / "not-a-folder"
    blocked.write_text("original")
    try:
        write(gray, str(blocked / "failed.png"))
    except NumericalError as error:
        assert error.identifier == "MATLAB:MKDIR:ExistsAsFile"
        assert blocked.read_text() == "original"
    else:
        raise AssertionError("Image writing through a file path was accepted")

    before_after = scope["ENTRIES"][preview](rgb, gray)
    assert before_after.shape == (2, 10, 3)
    np.testing.assert_array_equal(before_after[:, :2, :], rgb / 255)
    np.testing.assert_array_equal(before_after[:, 2:8, :], np.ones((2, 6, 3)))
    np.testing.assert_array_equal(before_after[:, 8:, :], np.repeat(gray[:, :, None], 3, axis=2) / 65535)
    result = dict(sourcePath=Text("input.png"), outputPath=Text("output.png"), status=Text("saved"),
                  widthPx=2, heightPx=2, stepCount=0, message=Text("Saved"))
    rows = scope["ENTRIES"][manifest](StructVector([result]))
    assert tuple(rows) == ("SourceImage", "OutputImage", "Status", "Width_px", "Height_px", "StepCount", "Message")
    assert rows["Status"].tolist() == ["saved"]
    resize = scope["ENTRIES"]["resizeProbe"]
    source = np.array([[0, 2], [4, 6]], dtype=np.uint16)
    fit, scale, smoothed, channels, locations = resize(source, 3, False)
    assert scale == 1.5 and fit.dtype == source.dtype
    np.testing.assert_array_equal(fit, [[0, 1, 2], [2, 3, 4], [4, 5, 6]])
    np.testing.assert_array_equal(smoothed, [[3, 4], [5, 6]])
    np.testing.assert_array_equal(channels, [[4], [3], [4]])
    np.testing.assert_array_equal(locations, [[1], [2]])
    fit, scale, *_ = resize(source[:1, :], 5, True)
    assert scale == 2.5
    np.testing.assert_array_equal(fit, [[0, 0, 2, 2, 2]] * 3)
    fit, scale, *_ = resize(source[:1, :], 5, False)
    assert scale == 2.5 and fit.dtype == np.uint16
    np.testing.assert_array_equal(fit, [[0, 1, 1, 2, 2]] * 3)
    signed = np.array([[-3, 1], [1, 5]], dtype=np.int16)
    planes = np.stack([signed, -signed], axis=2)
    fit, scale, *_ = resize(planes, 3, False)
    assert scale == 1.5 and fit.dtype == np.int16
    expected = np.array([[-3, -1, 1], [-1, 1, 3], [1, 3, 5]], dtype=np.int16)
    np.testing.assert_array_equal(fit, np.stack([expected, -expected], axis=2))
    mask = np.array([[True, False], [False, False]])
    fit, scale, *_ = resize(mask, 3, False)
    assert scale == 1.5 and fit.dtype == bool
    np.testing.assert_array_equal(fit, [[True, True, False], [True, False, False], [False, False, False]])
print("PASS compiled Image Match image I/O, resize, filtering, previews and CSV manifest schema")


with TemporaryDirectory(prefix="LabKit colormap ") as directory:
    folder = Path(directory)
    (folder / "paletteProbe.m").write_text(
        """function [selected, original, copied] = paletteProbe(source, target)
selected = colormap(source, [0 0 0; 0.25 0.5 0.75; 1 1 1]);
original = colormap(source);
colormap(target, colormap(source));
selected(2,1) = 1;
copied = colormap(target);
end
""", encoding="utf-8")
    code, _ = link(["paletteProbe"], [folder])
    scope = {}
    exec(code, scope)
    source, target = GraphicsAxis(), GraphicsAxis()
    selected, original, copied = scope["ENTRIES"]["paletteProbe"](source, target, _m_nargout=3)
    expected = [[0, 0, 0], [0.25, 0.5, 0.75], [1, 1, 1]]
    assert selected[1, 0] == 1
    np.testing.assert_array_equal(original, expected)
    np.testing.assert_array_equal(copied, expected)
    original[1, 0] = 0
    np.testing.assert_array_equal(source.colormap, expected)
    np.testing.assert_array_equal(target.colormap, expected)
print("PASS compiled explicit colormap setting, retrieval and value isolation")
