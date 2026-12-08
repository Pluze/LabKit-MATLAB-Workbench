"""Compile an App declaration for the generic, capability-checked workbench target."""
from copy import deepcopy
from math import isfinite
from pathlib import Path
import re

from ast_probe import TranslationError
from link_matlab import ANCHOR_RUNTIME_ENTRIES, PLOT_STYLE_ROLE, link_declaration
from target.bundle_manifest import app_entrypoints

NODE_KINDS = {"workbench", "tab", "workspace", "workspacePage", "group", "section",
              "statusPanel", "button", "field", "rangeField", "slider", "fileList", "plotArea", "dataTable"}
FIELD_KINDS = {"choice", "numeric", "logical", "text", "readonly"}


def has_callback(value):
    if isinstance(value, dict):
        return ("symbol" in value and "file" in value) or any(has_callback(item) for item in value.values())
    return isinstance(value, list) and any(has_callback(item) for item in value)


def compile_declared(document, source_root, *, source_files=None, target_references=None, parsed_sources=None,
                     assets=None, required_facades=None):
    if document.get("schema") != 1:
        raise TranslationError("Unknown App declaration schema")
    runtime = deepcopy(document)
    definition = runtime["definition"]
    app = definition["AppId"]
    app_folder = app_entrypoints(app)[0].removesuffix("/declaration.json")
    references = []
    for role in ("CreateState", "RefreshState", "PresentWorkbench", "OnStart"):
        ref = definition.pop(role, None)
        if ref:
            references.append({**ref, "owner": f"lifecycle.{role}"})
    if definition["Entrypoint"] == "labkit_FigureStudio_app":
        references.append({"owner": "launcher.PlotHandoff", "kind": "simple",
                           "symbol": "figure_studio.launchRequest", "file": "+figure_studio/launchRequest.m"})
    seen = {node["Id"] for node in runtime["nodes"]}
    if len(seen) != len(runtime["nodes"]):
        raise TranslationError(f"{app}: duplicate layout node")
    seen_axes = set()
    use_anchor_runtime = False
    use_plot_runtime = False
    for node in runtime["nodes"]:
        kind, node_id = node["Kind"], node["Id"]
        config = node["Configuration"]
        widths = config.get("ColumnWidths", [])
        if widths and kind in ("group", "plotArea"):
            count = len(node["ChildIds"] if kind == "group" else node["AxisIds"])
            if (not isinstance(widths, list) or len(widths) != count
                    or any(not (type(width) in (int, float) and isfinite(width) and 0 < width <= 16777215
                                or isinstance(width, str) and width in ("fit", "1x"))
                           for width in widths)):
                raise TranslationError(f"{app}: invalid ColumnWidths for {node_id}")
            if kind == "group" and config["Layout"] != "horizontal":
                raise TranslationError(f"{app}: group ColumnWidths requires horizontal layout: {node_id}")
        if kind == "fileList" and config.get("PathFilter"):
            role = f"configuration.{node_id}.PathFilter"
            references.append({**config["PathFilter"], "owner": role})
            config["PathFilter"] = role
        renderer = node.get("Renderer")
        if kind == "plotArea":
            use_plot_runtime = True
            if (not renderer or renderer.get("unlinked") or config["Layout"] not in ("single", "stack", "pair")):
                raise TranslationError(f"{app}: unsupported renderer or plot layout {node_id}")
            role = f"renderer.{node_id}"
            references.append({**renderer, "owner": role})
            node["Renderer"] = {"symbol": role}
        if kind == "plotArea":
            for interaction in config.get("Interactions", []):
                target = interaction["Id"]
                use_anchor_runtime |= interaction["Kind"] == "anchorPath"
                settings = interaction["Configuration"]
                axes = settings["Axes"] if interaction["Kind"] == "pairedAnchors" else [settings["Axis"]]
                occupations = {(node_id, axis, interaction["Kind"]) for axis in axes}
                if target in seen or seen_axes.intersection(occupations):
                    raise TranslationError(f"{app}: duplicate interaction or occupied axes: {target}")
                seen.add(target)
                seen_axes.update(occupations)
                for signal in interaction["Signals"]:
                    role = f"interaction.{target}.{signal['Signal']}"
                    references.append({**signal["Callback"], "owner": role})
                    signal["Callback"] = {"symbol": role}
        if (kind not in NODE_KINDS or (renderer and kind != "plotArea") or has_callback(config)
                or (kind == "field" and node["Configuration"]["Kind"] not in FIELD_KINDS)):
            raise TranslationError(f"{app}: unsupported node {node_id} ({kind})")
        if kind == "dataTable":
            editable = config["ColumnEditable"]
            if not isinstance(editable, bool) and (not isinstance(editable, list)
                    or not all(isinstance(flag, bool) for flag in editable)):
                raise TranslationError(f"{app}: invalid editable column flags for {node_id}")
            if (any(editable) if isinstance(editable, list) else editable) and not any(
                    signal["Signal"] == "cellEdited" for signal in node["Signals"]):
                raise TranslationError(f"{app}: editable table requires an edit callback for {node_id}")
        if kind == "fileList" and (config["Mode"] != "files" or not config["Bind"]):
            raise TranslationError(f"{app}: unsupported file panel options for {node_id}")
        for signal in node["Signals"]:
            role = f"event.{node_id}.{signal['Signal']}"
            expected = {"button": "pressed", "field": "valueChanged", "rangeField": "valueChanged", "slider": "valueChanged", "plotArea": "valueChanged",
                        "fileList": "listSelectionChanged", "dataTable": "cellSelectionChanged"}.get(kind)
            payload = {"fileList": "labkit.app.event.ListSelection",
                       "dataTable": "labkit.app.event.TableCellSelection"}.get(kind, "")
            if kind == "dataTable" and signal["Signal"] == "cellEdited":
                expected, payload = "cellEdited", "labkit.app.event.TableCellEdit"
            if signal["Signal"] != expected or signal.get("PayloadClass", "") != payload:
                raise TranslationError(f"{app}: unsupported event contract {role}")
            references.append({**signal["Callback"], "owner": role})
            signal["Callback"] = {"symbol": role, "file": "compiled declaration"}
    # The declaration evaluator already validated the owning definition. A
    # callback can read its metadata without constructing MATLAB SDK objects.
    definitions = list(Path(source_root).glob("+*/definition.m"))
    metadata = {key: definition[key] for key in (
        "AppId", "AppVersion", "Entrypoint", "Title", "DisplayName", "Family", "Updated") if key in definition}
    runtime_entries = tuple(ANCHOR_RUNTIME_ENTRIES) if use_anchor_runtime else ()
    if use_plot_runtime:
        runtime_entries += (PLOT_STYLE_ROLE,)
    generated, closure = link_declaration(
        references, source_root, [source_root], source_files=source_files,
        target_references=target_references, parsed_sources=parsed_sources,
        runtime_entries=runtime_entries,
        required_facades=required_facades,
        app_assets=(app_folder, source_root, assets) if assets is not None else None,
        definition_metadata=(definitions[0].resolve(), metadata) if len(definitions) == 1 else None)
    runtime.pop("initialProject", None)
    runtime.pop("initialSession", None)
    return app, runtime, generated, closure
