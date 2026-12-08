"""Synchronous raw-byte serial transport for linked MATLAB code."""
import os
import sys
from math import isfinite
from numbers import Real
from pathlib import Path

import numpy as np

from matlab_numeric_values import cast_numeric
from matlab_values import NumericalError, RuntimeHandle, Unsupported


class SerialPort(RuntimeHandle):
    def __init__(self, transport):
        self.transport = transport

    def is_valid(self):
        return self.transport.is_open

    def delete(self):
        self.transport.close()

    def __getitem__(self, name):
        if name == "NumBytesAvailable":
            return self.transport.in_waiting
        raise Unsupported(f"Unlinked serial port property {name}")

    def __setitem__(self, name, value):
        if name == "DataBits":
            self.transport.bytesize = int(value)
        elif name == "StopBits":
            self.transport.stopbits = float(value)
        elif name == "Parity" and value in ("none", "odd", "even", "mark", "space"):
            self.transport.parity = value[0].upper()
        elif name == "FlowControl" and value in ("none", "hardware", "software"):
            self.transport.xonxoff = value == "software"
            self.transport.rtscts = value == "hardware"
        else:
            raise Unsupported(f"Unlinked serial port setting {name}={value!r}")


def open_port(device, baudrate, *, Timeout=10):
    from serial import Serial

    if not isinstance(device, str) or not device or "://" in device:
        raise NumericalError("Expected a local serial port name")
    if not isinstance(baudrate, Real) or not isfinite(baudrate) or baudrate <= 0 or int(baudrate) != baudrate:
        raise NumericalError("Serial baud rate must be a positive integer")
    if not isinstance(Timeout, Real) or not isfinite(Timeout) or Timeout <= 0:
        raise NumericalError("Serial timeout must be positive and finite")
    return SerialPort(Serial(device, baudrate=int(baudrate), timeout=Timeout,
                             write_timeout=Timeout, exclusive=True if os.name == "posix" else None))


def list_ports(mode):
    from serial.tools.list_ports import comports

    if mode not in ("all", "available"):
        raise Unsupported("serialportlist requires all or available")
    # Enumeration never opens hardware. Open-time checks own busy and inaccessible devices.
    devices = {port.device for port in comports()}
    if sys.platform == "darwin":
        # PySerial reports the callout node. MATLAB also exposes its dial-in alias.
        for device in tuple(devices):
            if device.startswith("/dev/cu."):
                dial_in = "/dev/tty." + device.removeprefix("/dev/cu.")
                if Path(dial_in).is_char_device():
                    devices.add(dial_in)
    return np.asarray(sorted(devices), dtype=str)[None, :]


def read_bytes(port, count, precision):
    if precision != "uint8" or not isinstance(count, Real) or not isfinite(count) or count <= 0 or int(count) != count:
        raise Unsupported("Serial read requires a byte count and uint8 precision")
    return np.frombuffer(port.transport.read(int(count)), dtype=np.uint8).astype(float)[None, :]


def write_bytes(port, values, precision):
    if precision != "uint8":
        raise Unsupported("Serial write requires uint8 precision")
    data = np.asarray(cast_numeric(values, "uint8"))
    if data.ndim > 2 or (data.ndim == 2 and data.size and min(data.shape) != 1):
        raise Unsupported("Serial write requires a vector")
    if port.transport.write(data.tobytes(order="F")) != data.size:
        raise NumericalError("Unable to write the complete serial byte array")


def flush(port, mode="both"):
    if mode not in ("input", "output", "both"):
        raise Unsupported("Serial flush requires input or output, or no mode")
    if mode != "output":
        port.transport.reset_input_buffer()
    if mode != "input":
        port.transport.reset_output_buffer()
