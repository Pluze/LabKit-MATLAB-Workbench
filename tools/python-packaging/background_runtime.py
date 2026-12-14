"""Single-worker, cooperatively cancellable background calls for linked MATLAB code."""
from contextvars import ContextVar
from math import isfinite
from numbers import Real
from queue import Empty, Queue
from threading import Event, Lock, Thread
from time import monotonic, sleep

import numpy as np

from matlab_values import NumericalError, RuntimeHandle, Text, Unsupported, invoke_handle
from matlab_subset import clone


class Cancelled(BaseException):
    """Unwind MATLAB resource cleanup without entering its ordinary error handlers."""


_cancellation = ContextVar("background_cancellation", default=None)
_pool = Lock()


def checkpoint():
    cancellation = _cancellation.get()
    if cancellation is not None and cancellation.is_set():
        raise Cancelled()


def seconds(value):
    if not isinstance(value, Real) or not isfinite(value) or value < 0:
        raise Unsupported("Expected a finite nonnegative wait interval")
    return float(value)


def pause(interval):
    interval = seconds(interval)
    cancellation = _cancellation.get()
    if cancellation is None:
        sleep(interval)
    elif cancellation.wait(interval):
        raise Cancelled()


class PollableDataQueue(RuntimeHandle):
    def __init__(self):
        self.queue = Queue()

    def is_valid(self):
        return True


def send(channel, value):
    channel.queue.put(clone(value))


def poll(channel, interval=0):
    interval = seconds(interval)
    end = monotonic() + interval
    while True:
        checkpoint()
        remaining = max(0, end - monotonic())
        try:
            return channel.queue.get(timeout=min(.05, remaining))
        except Empty:
            if remaining <= .05:
                checkpoint()
                return np.empty((0, 0))


class BackgroundFuture(RuntimeHandle):
    def __init__(self, worker, inputs, outputs):
        self.outputs = outputs
        self.finished = Event()
        self.cancelled = Event()
        self.running = Event()
        self.error = None
        Thread(target=self.run, args=(worker, clone(inputs)), daemon=True).start()

    def run(self, worker, inputs):
        token = _cancellation.set(self.cancelled)
        try:
            with _pool:
                checkpoint()
                self.running.set()
                self.result = invoke_handle(worker, self.outputs, *inputs)
        except Cancelled:
            self.error = NumericalError("Background function execution was cancelled.")
        except Exception as error:
            self.error = error
        finally:
            _cancellation.reset(token)
            self.finished.set()

    def __getitem__(self, key):
        if key == "State":
            return Text("finished" if self.finished.is_set() else "running" if self.running.is_set() else "queued")
        raise KeyError(key)

    def is_valid(self):
        return True


def background_pool():
    return _pool


def parfeval(pool, worker, outputs, *inputs):
    if (pool is not _pool or not isinstance(outputs, Real) or not isfinite(outputs)
            or outputs < 0 or int(outputs) != outputs):
        raise Unsupported("parfeval links explicit backgroundPool and a nonnegative integer output count")
    return BackgroundFuture(worker, inputs, int(outputs))


def fetch_outputs(future, *, outputs=0):
    future.finished.wait()
    if future.error is not None:
        raise future.error
    if outputs > future.outputs:
        raise NumericalError("Too many output arguments.", identifier="MATLAB:maxlhs")
    if outputs:
        values = (future.result,) if future.outputs == 1 else future.result
        return clone(values[0] if outputs == 1 else values[:outputs])


def cancel(future):
    future.cancelled.set()
