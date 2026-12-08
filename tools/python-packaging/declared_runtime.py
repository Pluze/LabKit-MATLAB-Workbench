"""Run a declaration whose lifecycle and event entries were compiled together."""
import json
import logging
from time import perf_counter

import numpy as np

from PySide6 import QtWidgets as W

from dialog_runtime import choose
from file_panels import FilePanels
from callback_runtime import CallbackContext
from snapshot_contract import Snapshot, snapshot_operation
from plot_runtime import renderer_for_callback
from snapshot_runtime import prepare_snapshot
from session_log import SessionLog
from workbench import Workbench, bind_callback, binding


def presenter(entries, file_panels, renderers, base_title):
    custom = entries.get("lifecycle.PresentWorkbench")
    if custom is None and file_panels is None and not renderers:
        return None

    def prepare(workbench, candidate):
        snapshot = custom(candidate) if custom else Snapshot()
        if not isinstance(snapshot, Snapshot):
            raise ValueError("PresentWorkbench must return a Snapshot")
        base = Snapshot()
        sources = []
        for node in workbench.nodes.values():
            target, config, kind = node["Id"], node["Configuration"], node["Kind"]
            if "enabled" in node["Capabilities"]:
                base = snapshot_operation(base, "enabled", target, config.get("Enabled", True))
            if kind == "button":
                base = snapshot_operation(base, "text", target, config["Label"])
            elif kind == "fileList":
                sources.extend(file_panels.operations(candidate, node))
            elif kind == "workspacePage" and "text" in node["Capabilities"]:
                base = snapshot_operation(base, "text", target, "")
            elif kind == "statusPanel":
                text = config["Text"]
                base = snapshot_operation(base, "text", target, "\n".join(text) if isinstance(text, list) else text)
            elif kind in ("field", "rangeField", "slider"):
                field_kind = config.get("Kind", kind)
                if field_kind == "choice":
                    choices = config["Choices"]
                    base = snapshot_operation(base, "choices", target, choices)
                if kind == "rangeField":
                    base = snapshot_operation(base, "limits", target, config["Limits"])
                if config["Bind"]:
                    parent, leaf = binding(candidate, config["Bind"])
                    base = snapshot_operation(base, "value", target, parent[leaf])
                elif field_kind not in ("readonly", "slider"):
                    value = config["Value"]
                    if value == []:
                        if field_kind == "choice":
                            value = (base.operations[-1]["value"] or [""])[0]
                        else:
                            value = {"numeric": 0, "logical": False, "text": ""}[field_kind]
                    base = snapshot_operation(base, "value", target, value)
        operations = {(item["target"], item["kind"]): item for item in (*base.operations, *sources)}
        operations.update({(item["target"], item["kind"]): item for item in snapshot.operations})
        apply_snapshot = prepare_snapshot(workbench, operations.values(), renderers)
        title = base_title
        if snapshot.subtitle:
            title += " — " + snapshot.subtitle

        def apply():
            apply_snapshot()
            workbench.setWindowTitle(title)

        return apply

    return prepare


def declared_window(document, entries, *, notice=None, picker=None, dialog=None,
                    initial_input=None, open_plot_in_studio=None):
    def deliver(kind, message, title):
        if notice is not None:
            notice(kind, message, title)
        elif kind == "alert":
            W.QMessageBox.critical(window, title, message)
        else:
            W.QMessageBox.information(window, title, message)

    started = perf_counter()
    window = None
    session_log = SessionLog()
    session_log.record("info", "session.started", "Session started.", "runtime.lifecycle")

    def log(severity, event, message, category, audience, exception, attributes):
        levels = {"trace": logging.DEBUG, "debug": logging.DEBUG, "info": logging.INFO,
                  "warning": logging.WARNING, "error": logging.ERROR, "critical": logging.CRITICAL}
        if not session_log.record(severity, event, message, category, audience, exception, attributes):
            return
        diagnostic = f"{event} [{category}/{audience}] {message}"
        if exception is not None:
            diagnostic += f" ({exception['identifier']}: {exception['message']})"
        if attributes:
            diagnostic += " " + json.dumps(attributes, ensure_ascii=False, separators=(",", ":"))
        logging.getLogger("labkit.app").log(levels[severity], "%s", diagnostic,
                                            extra={"labkit_attributes": attributes})

    context = CallbackContext(log=log, dialog=dialog or (lambda *args: choose(window, *args)), alert=lambda message, title: deliver("alert", message, title),
                              inform=lambda message, title: deliver("inform", message, title))
    try:
        create_state = entries.get("lifecycle.CreateState")
        initial = np.array([]) if initial_input is None else initial_input
        state = {} if create_state is None else create_state(context, initial)
        handlers = {}
        for node in document["nodes"]:
            for signal in node["Signals"]:
                role = f"event.{node['Id']}.{signal['Signal']}"
                handlers[role] = bind_callback(entries[role], signal["AcceptsPayload"], context)
        for node in document["nodes"]:
            for interaction in node["Configuration"].get("Interactions", []):
                for signal in interaction["Signals"]:
                    role = signal["Callback"]["symbol"]
                    handlers[role] = bind_callback(entries[role], True, context)
        file_panels = (FilePanels(entries.get("lifecycle.RefreshState"), context, picker, entries)
                       if any(node["Kind"] == "fileList" for node in document["nodes"]) else None)
        renderers = {node["Renderer"]["symbol"]: renderer_for_callback(entries[node["Renderer"]["symbol"]], node, document.get("graphicsPalette"))
                     for node in document["nodes"] if node["Kind"] == "plotArea"}
        prepare_view = presenter(entries, file_panels, renderers, document["definition"]["Title"])
        window = Workbench(document, handlers, initial_state=state, prepare_view=prepare_view, file_panels=file_panels,
                           close_resources=context.close_resources, interaction_entries=entries,
                           session_log=session_log, open_plot_in_studio=open_plot_in_studio)
        context.post_event = window.posted.emit
        start = entries.get("lifecycle.OnStart")
        if start is not None:
            window.start(start, context)
        session_log.record("debug", "startup.completed", "Initialized workbench.", "startup", "developer",
                           duration_seconds=perf_counter() - started)
    except Exception:
        if window is not None:
            window.close()
            window.deleteLater()
        else:
            try:
                context.close_resources()
            except ValueError:
                logging.getLogger("labkit.app").exception("App resource cleanup failed")
        raise
    return window
