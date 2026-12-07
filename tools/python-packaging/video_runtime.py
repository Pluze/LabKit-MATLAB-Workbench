"""Target-side indexed video I/O for the linked MATLAB video operations."""
from fractions import Fraction
from itertools import islice

import numpy as np

from matlab_values import NumericalError, VideoHandle


class VideoReader(VideoHandle):
    def __init__(self, path):
        import av

        self.path = str(path)
        self._closed = False
        self._container = None
        self._pending = None
        try:
            with av.open(self.path) as container:
                stream, = container.streams.video
                self._properties = {
                    "FrameRate": float(stream.average_rate), "Duration": float(stream.duration * stream.time_base),
                    "NumFrames": stream.frames, "Height": stream.height, "Width": stream.width,
                }
        except (av.FFmpegError, OSError, TypeError, ValueError) as error:
            raise NumericalError("Unable to read video metadata.") from error

    def __getitem__(self, key):
        value = self._properties[key]
        if key == "NumFrames" and not value:
            raise NumericalError("Video frame count is not recorded in the stream.")
        return value

    def has_frame(self):
        import av

        if self._closed:
            raise NumericalError("Video reader is closed.")
        try:
            if self._container is None:
                self._container = av.open(self.path)
                stream, = self._container.streams.video
                self._frames = iter(self._container.decode(stream))
                self._pending = next(self._frames, None)
            return self._pending is not None
        except (av.FFmpegError, OSError, ValueError) as error:
            self.close()
            raise NumericalError("Unable to decode the video.") from error

    def read(self, index=None):
        import av

        if self._closed:
            raise NumericalError("Video reader is closed.")
        try:
            if index is None:
                if not self.has_frame():
                    raise NumericalError("No video frame remains.")
                frame = self._pending
                self._pending = next(self._frames, None)
                return frame.to_ndarray(format="rgb24")
            if not np.isfinite(index) or index < 1 or int(index) != index:
                raise NumericalError("Expected a positive integer video frame index.")
            with av.open(self.path) as container:
                stream, = container.streams.video
                frame = next(islice(container.decode(stream), int(index)-1, int(index)), None)
                if frame is None:
                    raise NumericalError("Video frame index is out of range.")
                return frame.to_ndarray(format="rgb24")
        except (av.FFmpegError, OSError) as error:
            raise NumericalError("Unable to decode the selected video frame.") from error

    def close(self):
        self._closed = True
        self._pending = None
        if self._container is not None:
            self._container.close()
            self._container = None


class VideoWriter(VideoHandle):
    def __init__(self, path, profile):
        if profile != "MPEG-4":
            raise NumericalError("The video writer links the MPEG-4 profile only.")
        self.path = str(path)
        self.rate = 30
        self._container = None
        self._stream = None

    def __setitem__(self, key, value):
        if key != "FrameRate" or self._container is not None or not np.isfinite(value) or value <= 0:
            raise NumericalError("Expected a positive FrameRate before opening the video writer.")
        self.rate = float(value)

    def open(self):
        import av

        if self._container is not None:
            raise NumericalError("Video writer is already open.")
        try:
            self._container = av.open(self.path, mode="w", format="mp4")
        except (av.FFmpegError, OSError) as error:
            raise NumericalError("Unable to open the video destination.") from error

    def write(self, image):
        import av

        if self._container is None or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
            raise NumericalError("Writing video requires an open writer and an RGB uint8 frame.")
        height, width = image.shape[:2]
        # MPEG-4 VideoWriter pads odd dimensions along the bottom/right edge.
        if height % 2 or width % 2:
            image = np.pad(image, ((0, height % 2), (0, width % 2), (0, 0)))
        try:
            if self._stream is None:
                self._stream = self._container.add_stream("libx264", rate=Fraction(self.rate).limit_denominator())
                self._stream.height, self._stream.width = image.shape[:2]
                self._stream.pix_fmt = "yuv420p"
            for packet in self._stream.encode(av.VideoFrame.from_ndarray(image, format="rgb24")):
                self._container.mux(packet)
        except (av.FFmpegError, OSError, ValueError) as error:
            raise NumericalError("Unable to encode an H.264 video frame.") from error

    def close(self):
        import av

        if self._container is None:
            return
        container, stream = self._container, self._stream
        self._container = self._stream = None
        try:
            with container:
                if stream is not None:
                    for packet in stream.encode():
                        container.mux(packet)
        except (av.FFmpegError, OSError, ValueError) as error:
            raise NumericalError("Unable to finalize the annotated video.") from error


def read_video(reader, index=None):
    return reader.read(index)


def has_video_frame(reader):
    return reader.has_frame()


def open_video_writer(writer):
    writer.open()


def write_video_frame(writer, frame):
    writer.write(frame)
