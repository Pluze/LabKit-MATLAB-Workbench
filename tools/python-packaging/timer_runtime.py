"""Run the linked fixed-spacing MATLAB timer contract on the Qt event loop."""
import logging
from math import ceil, isfinite
from numbers import Real

from PySide6 import QtCore as C

from matlab_subset import AnonymousFunction, invoke_anonymous
from matlab_values import NumericalError, TimerHandle, Unsupported


class FixedSpacingTimer(TimerHandle):
    def __init__(self, callback, period, delay):
        app = C.QCoreApplication.instance()
        if app is None or C.QThread.currentThread() != app.thread():
            raise NumericalError("Timers require the Qt application thread.")
        self.callback = callback
        self.period_ms = period
        self.delay_ms = delay
        self.running = False
        self.deleted = False
        self.timer = C.QTimer()
        self.timer.setSingleShot(True)
        self.timer.setTimerType(C.Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.fire)

    def start(self):
        if self.deleted or self.running:
            raise NumericalError("Cannot start a deleted or running timer.")
        self.running = True
        self.timer.start(self.delay_ms)

    def stop(self):
        if not self.deleted:
            self.running = False
            self.timer.stop()

    def delete(self):
        if not self.deleted:
            self.stop()
            self.deleted = True
            self.callback = None
            self.timer.deleteLater()

    def fire(self):
        if not self.running:
            return
        try:
            invoke_anonymous(self.callback, self, None)
        except Exception:
            self.stop()
            logging.getLogger("labkit.app").exception("App timer callback failed")
        finally:
            if self.running and not self.timer.isActive():
                self.timer.start(self.period_ms)


def milliseconds(seconds, minimum):
    if not isinstance(seconds, Real) or not isfinite(seconds) or not minimum <= seconds <= 2147483.647:
        raise Unsupported("Timer duration is outside the linked Qt interval")
    return ceil(1000 * seconds)


def fixed_spacing_timer(*, ExecutionMode=None, BusyMode="drop", Period=1, StartDelay=0, TimerFcn=None):
    if ExecutionMode != "fixedSpacing" or BusyMode != "drop":
        raise Unsupported("timer links fixedSpacing execution with BusyMode=drop")
    if not isinstance(TimerFcn, AnonymousFunction) or TimerFcn.arity != 2:
        raise Unsupported("TimerFcn requires a two-argument anonymous callback")
    return FixedSpacingTimer(TimerFcn, milliseconds(Period, .001), milliseconds(StartDelay, 0))


def start_timer(handle):
    if not isinstance(handle, TimerHandle):
        raise Unsupported("start currently requires a timer")
    handle.start()


def stop_timer(handle):
    if not isinstance(handle, TimerHandle):
        raise Unsupported("stop currently requires a timer")
    handle.stop()
