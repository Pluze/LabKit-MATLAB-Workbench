"""Exercise a Video Marker source archive with generated AVI frames."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory

import av
import numpy as np
from PySide6 import QtCore as C, QtTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from apps.video_marker.compiled import ENTRIES
from declared_runtime import declared_window
import matlab_subset as runtime

manifest = json.loads(Path("../manifest.json").read_text(encoding="utf-8"))
assert {"mat-objects", "video"} <= set(manifest["apps"]["video_marker"]["dependencyGroups"])
assert "embeddedRuntime" not in manifest
assert not Path("runtime").exists()
declaration = json.loads(Path("apps/video_marker/declaration.json").read_text())
app = QApplication([])
with TemporaryDirectory(prefix="LabKit Video Marker ") as directory:
    folder = Path(directory)
    source = folder / "source.avi"
    with av.open(str(source), "w") as video:
        stream = video.add_stream("mjpeg", rate=10)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuvj420p"
        for rgb in ((255, 0, 0), (0, 128, 0), (0, 0, 255)):
            pixels = np.empty((48, 64, 3), dtype=np.uint8)
            pixels[:] = rgb
            for packet in stream.encode(av.VideoFrame.from_ndarray(pixels, format="rgb24")):
                video.mux(packet)
        for packet in stream.encode():
            video.mux(packet)

    notices = []

    def dialog(operation, _filters, suggested):
        if operation == "chooseInputFile" or suggested.endswith(".mat"):
            name = "gui.mat"
        elif suggested.endswith(".mp4"):
            name = "gui.mp4"
        elif suggested.endswith("_coordinates.csv"):
            name = "coordinates.csv"
        else:
            name = "gui.csv"
        return runtime.Choice(str(folder / name))


    def make_window():
        return declared_window(
            declaration, ENTRIES, picker=lambda _: [str(source)],
            dialog=dialog, notice=lambda *args: notices.append(args),
        )


    window = make_window()
    try:
        table = window.controls["keypointTable"]
        title = window.findChild(QLabel, "keypointTable_title")
        assert table.isEnabled() and title is not None and title.isEnabled()
        window.findChild(QPushButton, "useSkeletonPreset").click()
        assert not window.status.text(), window.status.text()
        action = window.findChild(QPushButton, "videoFile_ChooseLabel")
        assert action is not None
        action.click()
        assert not window.status.text(), window.status.text()
        assert len(window.state["project"]["inputs"]["sources"]) == 1
        assert not table.isEnabled() and title.isEnabled()
        assert window.state["session"]["cache"]["frameIndex"] == 1
        window.findChild(QPushButton, "nextFrame").click()
        assert not window.status.text(), window.status.text()
        assert window.state["session"]["cache"]["frameIndex"] == 2
        editor = window.interactions["framePoints"]
        axis = editor.axis
        axis.resize(640, 480)
        for i in range(5):
            pixel = editor.map_point(editor.area(), (12 + i * 7, 12 + i * 3), to_screen=True).toPoint()
            QtTest.QTest.mouseClick(axis, C.Qt.MouseButton.LeftButton, pos=pixel)
            assert not window.status.text(), window.status.text()
        coords = window.state["project"]["annotations"]["frames"]["coords"]
        assert np.isfinite(coords[1]).all(), (coords[1], notices, vars(editor))
        exports = [("exportMarkerCsv", "csv")]
        if runtime.ismac() or runtime.ispc():
            exports.append(("exportAnnotatedVideo", "mp4"))
        for action, suffix in exports:
            target = folder / f"gui.{suffix}"
            window.findChild(QPushButton, action).click()
            assert target.is_file() and target.stat().st_size, (action, window.status.text(), notices)
        window.findChild(QPushButton, "exportCoordinateCsv").click()
        assert not (folder / "coordinates.csv").exists()
        assert "continuous confirmed frame range" in notices.pop()[1]
        for field in ("coordinateStartFrame", "coordinateEndFrame"):
            window.controls[field].setValue(2)
            window.controls[field].editingFinished.emit()
            assert not window.status.text(), window.status.text()
        window.findChild(QPushButton, "exportCoordinateCsv").click()
        assert (folder / "coordinates.csv").is_file(), (window.status.text(), notices)
        window.findChild(QPushButton, "saveProject").click()
        assert (folder / "gui.mat").is_file(), (window.status.text(), notices)
        marker_rows = (folder / "gui.csv").read_text()
        assert "confirmed" in marker_rows, marker_rows
        if runtime.ismac() or runtime.ispc():
            with av.open(str(folder / "gui.mp4")) as video:
                stream, = video.streams.video
                assert stream.codec_context.name == "h264"
                frames = [frame.to_ndarray(format="rgb24") for frame in video.decode(stream)]
            assert len(frames) == 3
            assert frames[1][11, 11, 2] > 170
        else:
            assert not window.findChild(QPushButton, "exportAnnotatedVideo").isEnabled()
            assert not (folder / "gui.mp4").exists()
        assert not any(item[0] == "alert" for item in notices), notices
        print("PASS hidden Video Marker clicks, frame annotations, marker CSV and platform video policy")
    finally:
        window.close()
    restored = make_window()
    try:
        restored.findChild(QPushButton, "openProject").click()
        assert not restored.status.text() and not any(item[0] == "alert" for item in notices), notices
        np.testing.assert_array_equal(restored.state["project"]["annotations"]["frames"]["coords"], coords)
        assert restored.state["session"]["cache"]["frameIndex"] == 2
        print("PASS coordinate CSV and MAT project save, reopen, current frame and annotations")
    finally:
        restored.close()
