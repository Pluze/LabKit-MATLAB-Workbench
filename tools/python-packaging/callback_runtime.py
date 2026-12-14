"""Implement the LabKit CallbackContext contract independently of Qt."""
from dataclasses import dataclass
import json
from math import isfinite
import re

import numpy as np

from matlab_values import AnonymousFunction, MISSING, NestedFunction, NumericalError, Unsupported, invoke_handle, invoke_nested


class CallbackContext:
    """Notification capabilities offered by the current target platform."""

    def __init__(self, *, alert, inform, log=None, dialog=None):
        if not callable(alert) or not callable(inform):
            raise NumericalError("labkit:app:runtime:InvariantFailure: Invalid notification backend.")
        self.alert = alert
        self.inform = inform
        self.log = log
        self.dialog = dialog
        self.resources = {}
        self.post_event = None
        self.closed = False

    @staticmethod
    def _dispose_resource(entry):
        value, cleanup = entry
        if cleanup is not None:
            invoke_handle(cleanup, 0, value)

    def close_resources(self):
        self.closed = True
        self.post_event = None
        failures = []
        while self.resources:
            _, entry = self.resources.popitem()
            try:
                self._dispose_resource(entry)
            except Exception as error:
                failures.append(error)
        if failures:
            raise NumericalError("One or more runtime resources failed to clean up.",
                                 identifier="labkit:app:runtime:ResourceCleanupFailed") from ExceptionGroup(
                                     "Resource cleanup failures", failures)


def post_context(context, event_id, update):
    if not isinstance(context, CallbackContext):
        raise NumericalError("Posted events require an active runtime.",
                             identifier="labkit:app:runtime:InvariantFailure")
    if (not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]*", event_id)
            or not isinstance(update, NestedFunction) or update.outputs != 1
            or getattr(update.function, "_m_inputs", None) != 2):
        raise NumericalError("Expected a semantic event ID and a state/context update.",
                             identifier="labkit:app:contract:InvalidValue")
    if context.closed:
        return
    if not callable(context.post_event):
        raise NumericalError("Posted events require an active runtime.",
                             identifier="labkit:app:runtime:InvariantFailure")
    context.post_event(event_id, lambda state: invoke_nested(update, 1, state, context))


def resource_context(context, method, resource_id, *args, clone):
    if not isinstance(context, CallbackContext):
        raise NumericalError("labkit:app:runtime:InvariantFailure: CallbackContext is unavailable.")
    if not isinstance(resource_id, str) or not resource_id:
        raise NumericalError("labkit:app:contract:InvalidValue: Expected a nonempty resource ID.")
    if method == "getResource":
        entry = context.resources.get(resource_id)
        return clone(entry[0]) if entry is not None else np.empty((0, 0))
    if method == "removeResource":
        entry = context.resources.pop(resource_id, None)
        if entry is not None:
            context._dispose_resource(entry)
        return None
    value, cleanup = args
    if isinstance(cleanup, np.ndarray) and not cleanup.size:
        cleanup = None
    if cleanup is not None and not (
            isinstance(cleanup, AnonymousFunction) and cleanup.arity == 1
            or isinstance(cleanup, NestedFunction) and cleanup.outputs == 0
            and getattr(cleanup.function, "_m_inputs", None) == 1):
        raise NumericalError("labkit:app:contract:InvalidValue: Cleanup must accept one value and return no outputs.")
    if resource_id in context.resources:
        context._dispose_resource(context.resources[resource_id])
    context.resources[resource_id] = (clone(value), cleanup)
    return None


def notify_context(context, method, message, title):
    if not isinstance(context, CallbackContext):
        raise NumericalError("labkit:app:runtime:InvariantFailure: CallbackContext is unavailable.")
    if not isinstance(message, str) or not isinstance(title, str):
        raise NumericalError("labkit:app:contract:InvalidValue: Dialog message and title must be scalar text.")
    if method == "alert":
        context.alert(message, title)
    elif method == "inform":
        context.inform(message, title)
    else:
        raise Unsupported(f"Unsupported CallbackContext notification: {method}")


@dataclass(frozen=True)
class Choice:
    value: object
    cancelled: bool = False

    def __post_init__(self):
        if not isinstance(self.cancelled, (bool, np.bool_)):
            raise NumericalError("labkit:app:contract:InvalidValue: Choice Cancelled must be logical.")

    def __getitem__(self, name):
        if name == "Value":
            return self.value
        if name == "Cancelled":
            return self.cancelled
        raise Unsupported(f"Unlinked Choice property: {name}")


def dialog_context(context, operation, *args, **options):
    if not isinstance(context, CallbackContext) or not callable(context.dialog):
        raise NumericalError(f"labkit:app:runtime:InvariantFailure: Unavailable dialog {operation}.")
    if operation == "chooseOption":
        prompt, choices = args
        choices = ([choices] if isinstance(choices, str)
                   else np.asarray(choices, dtype=object).ravel(order="F").tolist())
        if (not isinstance(prompt, str) or not choices or not all(isinstance(item, str) for item in choices)
                or len(set(choices)) != len(choices)):
            raise NumericalError("labkit:app:contract:InvalidValue: Expected unique text choices.")
        title = options.get("Title", "Choose an option")
        default = options.get("DefaultChoice", choices[0])
        cancel = options.get("CancelChoice", choices[0])
        if (not all(isinstance(item, str) for item in (title, default, cancel))
                or default not in choices or cancel not in choices):
            raise NumericalError("labkit:app:contract:InvalidValue: Invalid dialog option.")
        args = (prompt, choices, title, default, cancel)
    elif not isinstance(args[-1], str):
        raise NumericalError("labkit:app:contract:InvalidValue: Dialog start path must be scalar text.")
    result = context.dialog(operation, *args)
    if not isinstance(result, Choice):
        raise NumericalError("labkit:app:runtime:InvariantFailure: Dialog backend must return Choice.")
    return result


class ExportCancelled(Exception):
    """Stop a cancelled export before the callback reports success."""


def export_variable(context, name, value, save):
    choice = dialog_context(context, "chooseOutputFile", ["*.mat", "MAT variable"], name + ".mat")
    if choice.cancelled:
        raise ExportCancelled
    save(choice.value, {name: value})


def private_log_text(message):
    if not isinstance(message, str) or len(message.encode("utf-16-le", errors="surrogatepass")) > 1024:
        raise NumericalError("labkit:app:contract:InvalidValue: Invalid retained log message.")
    path = r"(?<![\w:])(?:[^\W\d_]:[/\\]|\\\\[^\W_]|/[^\W_])"
    filename = r"(?<=[^\W_])\.(?:csv|mat|json|txt|png|jpg|jpeg|tif|tiff|avi|xlsx|dta|rhs)(?![^\W_])"
    if re.search(path, message) or re.search(filename, message, re.IGNORECASE):
        raise NumericalError("labkit:app:contract:UnsafeLogData: A log message contains a path or original filename.")
    return message


def private_log_attributes(attributes):
    """Validate the retained scalar facts from SessionEventValidator."""
    def unsafe():
        raise NumericalError("Session event attributes contain an invalid retained value.",
                             identifier="labkit:app:contract:UnsafeLogData")

    def scalar(value):
        if isinstance(value, np.ndarray) and value.size == 1 and value.dtype.kind in "bifu":
            return value.item()
        return value.item() if isinstance(value, np.generic) else value

    def finite_number(value):
        if type(value) not in (int, float, bool):
            return False
        try:
            return isfinite(value)
        except OverflowError:
            return False

    def semantic(value, limit):
        return isinstance(value, str) and len(value) <= limit and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]*", value)

    if type(attributes) is not dict or len(attributes) > 16:
        unsafe()
    controlled = {"enum", "unit", "reason", "runtimeAlias", "sourceAlias"}
    sensitive = ("subject", "device", "serial", "sample", "signal", "path", "file", "name", "value",
                 "data", "content", "metadata", "message", "freetext", "user", "identifier")
    projected = {}
    for key, value in attributes.items():
        if not semantic(key, 63):
            unsafe()
        value = scalar(value)
        if key == "dimensions":
            if type(value) is not dict or not 1 <= len(value) <= 4:
                unsafe()
            dimensions = {}
            for axis, extent in value.items():
                extent = scalar(extent)
                if not (semantic(axis, 63) and type(extent) in (int, float)
                        and finite_number(extent) and extent >= 1 and int(extent) == extent):
                    unsafe()
                dimensions[axis] = int(extent)
            projected[key] = dict(sorted(dimensions.items()))
            continue
        if isinstance(value, str):
            if key == "unit":
                factor = r"[A-Za-zµμΩ°]+(?:\^-?[1-9][0-9]*)?"
                valid = len(value) <= 24 and re.fullmatch(rf"(?:1|%|a\.u\.|{factor}(?:[*/.]{factor})*)", value)
            elif key == "sourceAlias":
                valid = len(value) <= 64 and re.fullmatch(r"source-[1-9][0-9]*", value)
            else:
                valid = key in controlled and semantic(value, 64)
            if not valid:
                unsafe()
        elif finite_number(value):
            fact = key in ("ordinal", "count") or key.endswith(("Count", "Index", "DurationSeconds"))
            normalized = re.sub(r"[._-]", "", key).lower()
            if key not in controlled and not fact and (
                    normalized.endswith("id") or any(part in normalized for part in sensitive)):
                unsafe()
        else:
            unsafe()
        projected[key] = value
    if len(projected) + len(projected.get("dimensions", {})) > 16:
        unsafe()
    encoded = json.dumps(projected, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 1024:
        unsafe()
    return dict(sorted(projected.items()))


def log_context(context, severity, event_name, message, *, Category="workflow", Audience="user", Exception=None, Attributes=MISSING):
    if not isinstance(context, CallbackContext) or not callable(context.log):
        raise NumericalError("labkit:app:runtime:InvariantFailure: Logging backend is unavailable.")
    tokens = (severity, event_name, Category, Audience)
    if not all(isinstance(token, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]*", token)
               for token in tokens):
        raise NumericalError("labkit:app:contract:InvalidValue: Expected semantic identifiers.")
    severity, audience = severity.lower(), Audience.lower()
    if severity not in {"trace", "debug", "info", "warning", "error", "critical"} or audience not in {"user", "developer"}:
        raise NumericalError("labkit:app:contract:InvalidValue: Invalid log severity or audience.")
    message = private_log_text(message)
    exception = None
    if Exception is not None and not (isinstance(Exception, np.ndarray) and not Exception.size):
        if not isinstance(Exception, NumericalError):
            raise NumericalError("labkit:app:contract:InvalidValue: Expected a caught MATLAB exception.")
        identifier = Exception.identifier
        if len(identifier) > 256 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]*", identifier):
            identifier = "diagnostic:unspecified"
        try:
            detail = private_log_text(Exception.message)
        except NumericalError:
            detail = "Exception details omitted by diagnostic policy."
        exception = {"identifier": identifier, "message": detail}
    attributes = {} if Attributes is MISSING else private_log_attributes(Attributes)
    context.log(severity, event_name, message, Category, audience, exception, attributes)
