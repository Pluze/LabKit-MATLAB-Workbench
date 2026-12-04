"""Device boundary for the source-linked LabKit NI-DMM facade."""
from contextlib import contextmanager, suppress
from ctypes import POINTER, byref, c_double, c_int32, c_uint32
from datetime import UTC, datetime, timedelta
from math import isfinite
import platform
import sys

import numpy as np

from matlab_datetime import DateTimeValue
from matlab_values import AnonymousFunction, NumericalError, StructVector, Text


MODES = {"dc_voltage": "DC_VOLTS", "ac_voltage": "AC_VOLTS",
         "dc_current": "DC_CURRENT", "ac_current": "AC_CURRENT",
         "resistance_2wire": "TWO_WIRE_RES", "resistance_4wire": "FOUR_WIRE_RES", "diode": "DIODE"}
EXPERTS = ("nidmmscx", "nidmm408x")
DISPLAY = "dd-MMM-uuuu HH:mm:ss"


def windows_x64():
    return sys.platform == "win32" and sys.maxsize > 2**32 and platform.machine().lower() in ("amd64", "x86_64")


def load_dmm():
    import nidmm
    from nidmm import _library_singleton

    # The pinned wrapper omits GetMeasurementPeriod. Bind the documented C
    # call on the same loaded DLL and query the same locked session below.
    native = _library_singleton.get()._library
    period = native.niDMM_GetMeasurementPeriod
    period.argtypes = [c_uint32, POINTER(c_double)]
    period.restype = c_int32
    return nidmm, period


def inspect_dmm():
    from nidmm.errors import DriverNotInstalledError, UnsupportedConfigurationError

    try:
        return "available", "NI-DMM runtime is available.", load_dmm()
    except (DriverNotInstalledError, OSError):
        return "driver_missing", "Install the 64-bit NI-DMM driver.", None
    except (AttributeError, UnsupportedConfigurationError):
        return "driver_incompatible", "The installed NI-DMM runtime lacks the required API.", None


def availability():
    status, message = "unsupported_platform", "NI-DMM USB devices require 64-bit Windows."
    if windows_x64():
        status, message, _ = inspect_dmm()
    return {"Available": status == "available", "Status": Text(status), "Message": Text(message),
            "DriverVersion": Text(""), "RequiredComponent": Text("NI-DMM")}


def discover():
    import nisyscfg
    from nisyscfg.errors import LibraryNotInstalledError

    fields = ("Resource", "Model", "Bus")
    found = {}
    try:
        with nisyscfg.Session("localhost", timeout=2) as session:
            for resource in session.find_hardware(expert_names=list(EXPERTS)):
                for index in range(resource.number_of_experts):
                    if resource.expert_name[index].casefold() not in EXPERTS:
                        continue
                    alias = resource.expert_user_alias[index].strip()
                    if not alias or alias.casefold() in found:
                        continue
                    found[alias.casefold()] = dict(zip(fields, map(Text, (
                        alias, resource.product_name.strip(), resource.connects_to_bus_type.name)), strict=True))
    except LibraryNotInstalledError as cause:
        raise NumericalError("Install NI System Configuration support to discover NI-DMM devices.",
                             identifier="labkit:nidmm:DiscoveryUnavailable") from cause
    except (nisyscfg.errors.LibraryError, AttributeError, ValueError, OSError) as cause:
        raise NumericalError("NI System Configuration could not enumerate local NI-DMM devices.",
                             identifier="labkit:nidmm:DiscoveryFailed") from cause
    return StructVector(found.values(), fields=fields, column=True)


def timed(operation):
    before = datetime.now(UTC)
    result = operation()
    after = datetime.now(UTC)
    half = (after - before) / 2
    return result, DateTimeValue(before + half, DISPLAY), DateTimeValue(after, DISPLAY), half.total_seconds()


def open_backend(resource):
    if not windows_x64():
        raise NumericalError("NI-DMM USB devices require 64-bit Windows.",
                             identifier="labkit:nidmm:UnsupportedPlatform")
    status, message, loaded = inspect_dmm()
    if loaded is None:
        identifier = "DriverMissing" if status == "driver_missing" else "DriverIncompatible"
        raise NumericalError(message, identifier=f"labkit:nidmm:{identifier}")
    api, get_period = loaded
    vendor_errors = (api.errors.Error, OSError, AttributeError, ValueError)

    @contextmanager
    def vendor(identifier, message):
        try:
            yield
        except vendor_errors as cause:
            code = getattr(cause, "code", None)
            if isinstance(code, int):
                message = f"{message} NI error {code}."
            raise NumericalError(message, identifier=f"labkit:nidmm:{identifier}") from cause

    with vendor("ConnectionFailed", "Could not open the NI-DMM resource. Confirm its NI MAX name and availability."):
        session = api.Session(str(resource), id_query=True, reset_device=False)
        try:
            model, version = Text(session.instrument_model), Text(session.specific_driver_revision)
        except vendor_errors:
            with suppress(*vendor_errors):
                session.close()
            raise

    period = float("nan")
    sequence = 0
    closed = False

    def require_open():
        if closed:
            raise NumericalError("The NI-DMM connection is closed.", identifier="labkit:nidmm:Disconnected")

    def restore_triggers():
        session.trigger_source = api.TriggerSource.IMMEDIATE
        session.sample_trigger = api.SampleTrigger.IMMEDIATE

    def configure(mode, requested_range, digits):
        nonlocal period
        require_open()
        period = float("nan")
        with vendor("ConfigurationFailed", "NI-DMM rejected the requested measurement configuration."):
            function = api.Function[MODES[mode]]
            if requested_range == "auto":
                restore_triggers()
                session.configure_measurement_digits(function, -1.0, digits)
                session.read()
                requested_range = session.auto_range_value
                if not isfinite(requested_range) or requested_range <= 0:
                    raise ValueError("Invalid autorange value")
            session.configure_measurement_digits(function, requested_range, digits)
            seconds = c_double()
            with session.lock():
                native_status = get_period(session._interpreter.get_session_handle(), byref(seconds))
            if native_status < 0:
                raise api.errors.DriverError(native_status, "GetMeasurementPeriod failed")
            if not isfinite(seconds.value) or seconds.value <= 0:
                raise ValueError("Invalid measurement period")
            period = seconds.value
            return requested_range

    def read():
        require_open()
        with vendor("ReadFailed", "NI-DMM could not complete the measurement."):
            value, middle, received, uncertainty = timed(session.read)
        return {"Value": value, "TimestampUTC": middle, "ReceivedAtUTC": received, "TimeUncertainty_s": uncertainty}

    def start(requested):
        nonlocal sequence
        require_open()
        if not isfinite(period):
            raise NumericalError("Configure the NI-DMM before starting acquisition.",
                                 identifier="labkit:nidmm:NotConfigured")
        with vendor("AcquisitionFailed", "NI-DMM could not start buffered acquisition."):
            try:
                session.buffer_size = 100000
                session.configure_multi_point(1, 10_000_000, api.SampleTrigger.INTERVAL, timedelta(seconds=requested))
                _, middle, _, uncertainty = timed(session.initiate)
            except vendor_errors:
                stop()
                raise
        sequence = 0
        return {"StartedAtUTC": middle, "RequestedPeriod_s": requested, "MeasurementPeriod_s": period,
                "StartUncertainty_s": uncertainty}

    def fetch():
        nonlocal sequence
        require_open()
        with vendor("ReadFailed", "NI-DMM buffered acquisition failed."):
            backlog, status = session.read_status()
            values = np.asarray(session.fetch_multi_point(backlog, maximum_time=0) if backlog else [], dtype=float)
        batch = {"Values": values[:, None], "Status": Text(status.name), "FirstSequence": sequence + 1,
                 "ReceivedAtUTC": DateTimeValue(datetime.now(UTC), DISPLAY)}
        sequence += values.size
        return batch

    def stop():
        if closed:
            return
        with suppress(*vendor_errors):
            session.abort()
        with suppress(*vendor_errors):
            restore_triggers()

    def close():
        nonlocal closed
        if not closed:
            stop()
            closed = True
            with suppress(*vendor_errors):
                session.close()

    operations = {"configure": (configure, 3), "read": (read, 0), "startBuffered": (start, 1),
                  "fetchAvailable": (fetch, 0), "measurementPeriod": (lambda: period, 0),
                  "stopBuffered": (stop, 0), "close": (close, 0)}
    return {"Model": model, "DriverVersion": version,
            **{key: AnonymousFunction(*operation) for key, operation in operations.items()}}
