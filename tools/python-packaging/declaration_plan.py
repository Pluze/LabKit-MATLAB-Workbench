"""Normalize the supported App SDK declaration graph for the Python workbench."""
from copy import deepcopy
from datetime import date
from functools import cache
from math import isfinite
from pathlib import Path
import re

from miss_hit_core import m_ast

from build_diagnostics import TranslationError, source_error
from declaration_source import DeclarationEvaluator, evaluate_declaration
from target.bundle_manifest import package_app_key

# R2025a default lines palette, verified against the native reference.
PALETTE = [[.066, .443, .745], [.866, .329, 0], [.929, .694, .125],
           [.521, .086, .819], [.231, .666, .196], [.184, .745, .937], [.819, .015, .545]]

# Defaults mirrored from the App SDK LayoutNode contract for the supported nodes.
CONTROLS = {"Label": "", "Value": [], "Limits": [], "Step": [],
            "ValueDisplayFormat": "", "Enabled": True, "Bind": "", "OnValueChanged": None}
DEFAULTS = {
    "workbench": {"LinkedPages": False, "Workspace": None, "Usage": [], "UsageTitle": "Usage", "HeaderAction": None},
    "workspace": {"Title": "Workspace"},
    "workspacePage": {"Heading": "", "Subtitle": "", "Note": ""},
    "section": {}, "tab": {},
    "group": {"Layout": "auto", "Title": "", "ColumnWidths": []},
    "field": {**CONTROLS, "Kind": "text", "Choices": []},
    "rangeField": {"Label": "", "Value": [], "Limits": [], "Enabled": True, "Bind": "", "OnValueChanged": None},
    "slider": {**CONTROLS, "Limits": [0, 1], "LabelPosition": "left", "LiveUpdate": False, "ShowValue": True},
    "fileList": {"Label": "", "Mode": "files", "Filters": [], "SelectionMode": "multiple",
                 "MaxFiles": {"nonfinite": "positiveInfinity"}, "ShowStatus": True, "ChooseLabel": "Choose",
                 "FolderLabel": "Choose Folder", "RecursiveFolderLabel": "Choose Folder Recursively",
                 "RemoveLabel": "Remove", "ClearLabel": "Clear",
                 "ChooseTooltip": "", "EmptyText": "No files selected", "AllowDuplicatePaths": False, "PathFilter": [],
                 "PathFilterDescription": "supported", "Bind": "", "SelectionBind": "", "SourceRole": "",
                 "SourceIdPrefix": "", "OnSelectionChanged": None},
    "plotArea": {"Title": "", "Layout": "single", "AxisIds": ["main"], "AxisTitles": [], "XLabels": [], "RowWeights": [],
                 "YLabels": [], "ColumnWidths": [], "ScrollZoomAxes": [], "ViewModes": [], "OnValueChanged": None, "Interactions": []},
    "button": {"BusyMessage": "", "Enabled": True, "Tooltip": ""},
    "dataTable": {"Title": "", "Columns": [], "RowNames": [], "ColumnEditable": False, "OnCellSelectionChanged": None, "OnCellEdited": None},
    "statusPanel": {"Title": "Status", "Text": [], "Lines": 5, "Presentation": "text"},
}
CAPABILITIES = {
    "fileList": ["filePaths", "fileItemStatuses", "listSelection", "enabled", "text"],
    "field": ["value", "choices", "limits", "enabled", "text"],
    "rangeField": ["value", "limits", "enabled"],
    "slider": ["value", "limits", "enabled", "text"],
    "plotArea": ["renderPlot", "value", "text"],
    "button": ["enabled", "text"],
    "statusPanel": ["text"],
    "dataTable": ["tableData", "tableCellSelection", "enabled"],
}
POSITIONAL = {
    "workbench": ("children",), "workspace": ("child",), "workspacePage": ("id", "title", "children"),
    "tab": ("id", "title", "children"), "section": ("id", "title", "children"),
    "group": ("id", "children"), "field": ("id",), "rangeField": ("id",), "slider": ("id",),
    "fileList": ("id",), "plotArea": ("id", "renderer"),
    "button": ("id", "label", "callback"), "statusPanel": ("id",), "dataTable": ("id",),
}


def reject_options(options, reason, *, code, symbol):
    location = getattr(options, "location", None)
    if location is None:
        raise TranslationError(reason)
    raise source_error(location, "declaration", reason, code=code, symbol=symbol)


def validate_definition_metadata(definition):
    required = ("AppId", "Title", "Family", "AppVersion", "Updated", "Workbench")
    for field in required:
        if field not in definition:
            reject_options(definition, f"Definition requires {field}",
                           code="invalid-definition-options", symbol=field)
    for field in ("Title", "Family", "DisplayName"):
        value = definition.get(field, definition["Title"])
        if not isinstance(value, str) or not value:
            reject_options(definition, f"Definition {field} must be nonempty scalar text",
                           code="invalid-definition-options", symbol=field)
    try:
        package_app_key(definition["AppId"])
    except ValueError as error:
        reject_options(definition, str(error), code="invalid-definition-options", symbol="AppId")
    version = definition["AppVersion"]
    part = r"(?:0|[1-9][0-9]*)"
    if not isinstance(version, str) or not re.fullmatch(rf"{part}[.]{part}[.]{part}", version):
        reject_options(definition, "Definition AppVersion must use X.Y.Z syntax",
                       code="invalid-definition-options", symbol="AppVersion")
    updated = definition["Updated"]
    try:
        if not isinstance(updated, str) or date.fromisoformat(updated).isoformat() != updated:
            raise ValueError
    except ValueError:
        reject_options(definition, "Definition Updated must be a valid YYYY-MM-DD date",
                       code="invalid-definition-options", symbol="Updated")
    definition.setdefault("DisplayName", definition["Title"])


@cache
def workbench_presentation():
    repository = Path(__file__).resolve().parents[2]
    native = repository / "+labkit/+app/+internal/+native"
    evaluator = DeclarationEvaluator(repository)
    appearance = evaluator.function(native / "lightAppearance.m", "lightAppearance")
    source = native / "private/nativeLayoutPolicy.m"
    # Read the literal policy assignment. MATLAB's persistent cache is runtime-only.
    function = evaluator.functions(source)["nativeLayoutPolicy"]
    assignment, = (node for node in function.n_body.l_statements
                   if isinstance(node, m_ast.Simple_Assignment_Statement) and str(node.n_lhs) == "policy")
    layout = evaluator.expression(source, {}, assignment.n_rhs)
    instructions = evaluator.function(native / "private/reconcileInteractions.m",
                                      "defaultInteractionInstructions")
    return appearance, layout, instructions


def source_plan(source_root, commit, *, source_files=None, parsed_sources=None):
    definition = evaluate_declaration(source_root, source_files=source_files, parsed_sources=parsed_sources)
    permitted = {"AppId", "AppVersion", "Entrypoint", "Title", "DisplayName", "Family", "Updated",
                 "Requirements", "Workbench", "CreateState", "RefreshState", "PresentWorkbench", "OnStart"}
    unknown = set(definition) - permitted
    if unknown:
        reject_options(definition, f"Unsupported Definition options: {sorted(unknown)}",
                       code="invalid-definition-options", symbol="labkit.app.Definition")
    validate_definition_metadata(definition)
    workbench = definition.pop("Workbench")
    for role in ("RefreshState", "PresentWorkbench", "OnStart"):
        definition.setdefault(role, [])
    requirements = definition.get("Requirements", {})
    definition["Requirements"] = {"type": "labkit.requirements", "facades": [
        {"facade": name, "range": version} for name, version in requirements.items()]}
    appearance, layout, _ = workbench_presentation()
    plan = {"schema": 1, "commit": commit, "definition": definition, "graphicsPalette": PALETTE,
            "appearance": appearance, "layoutPolicy": layout, "nodes": layout_nodes(workbench)}
    if definition.launch_adapter:
        plan["launchAdapter"] = definition.launch_adapter
    return plan


def layout_nodes(layout):
    if not isinstance(layout, dict):
        raise TranslationError("Expected a LabKit layout constructor")
    symbol = layout["constructor"]
    kind = symbol.rsplit(".", 1)[-1]
    args, options = layout["arguments"], layout["options"]
    if kind == "workspace" and not args:
        args = [None]
    if kind not in POSITIONAL or len(args) != len(POSITIONAL[kind]):
        reject_options(options, f"Unsupported positional arguments for layout {kind}",
                       code="invalid-layout-options", symbol=symbol)
    unknown = set(options) - DEFAULTS[kind].keys()
    if unknown:
        reject_options(options, f"Unsupported layout {kind} options: {sorted(unknown)}",
                       code="invalid-layout-options", symbol=symbol)
    config = {**deepcopy(DEFAULTS[kind]), **options}
    values = dict(zip(POSITIONAL[kind], args, strict=True))
    node_id = values.get("id", "application" if kind == "workbench" else kind)
    if kind in ("field", "rangeField", "slider", "fileList") and "Label" not in options:
        config["Label"] = node_id
    if kind == "fileList":
        for key, default in {"SourceRole": node_id, "SourceIdPrefix": node_id,
                             "ChooseTooltip": config["ChooseLabel"]}.items():
            if key not in options:
                config[key] = default
    if kind == "rangeField":
        limits = config["Limits"] or [0, 1]
        value = config["Value"] or limits
        if (not all(isinstance(row, list) and len(row) == 2
                    and all(type(item) in (int, float) and isfinite(item) for item in row)
                    for row in (limits, value))
                or limits[0] >= limits[1] or not all(limits[0] <= item <= limits[1] for item in value)
                or not (config["Bind"] or config["OnValueChanged"])):
            reject_options(options, f"Invalid range field declaration: {node_id}",
                           code="invalid-layout-options", symbol=symbol)
        config.update(Limits=limits, Value=value)
    children = list(values.get("children", []))
    axes, signals = [], []
    if kind in ("field", "rangeField", "slider", "fileList", "plotArea"):
        if kind == "plotArea" and config["ViewModes"] and not config["OnValueChanged"]:
            reject_options(options, "Plot view modes require an OnValueChanged callback",
                           code="invalid-layout-options", symbol=symbol)
        if kind == "fileList":
            handler = config.pop("OnSelectionChanged")
            signal, payload = "listSelectionChanged", "labkit.app.event.ListSelection"
        else:
            handler = config.pop("OnValueChanged")
            signal, payload = "valueChanged", ""
        if handler:
            signals.append({"Id": f"{node_id}__{signal}", "Signal": signal,
                            "PayloadClass": payload, "AcceptsPayload": True, "Callback": handler})
    if kind == "dataTable":
        editable = config["ColumnEditable"]
        flags = [editable] if type(editable) is bool else editable
        if type(flags) is not list or not all(type(flag) is bool for flag in flags):
            reject_options(options, "Layout ColumnEditable must be a logical scalar or row",
                           code="invalid-layout-options", symbol=symbol)
        columns = config["Columns"]
        column_count = 1 if isinstance(columns, str) else len(columns) if isinstance(columns, list) else 0
        if len(flags) != 1 and column_count and len(flags) != column_count:
            reject_options(options, "Layout ColumnEditable must be scalar or match Columns",
                           code="invalid-layout-options", symbol=symbol)
        if any(flags) and not config["OnCellEdited"]:
            reject_options(options, f"Editable dataTable {node_id} must declare OnCellEdited",
                           code="invalid-layout-options", symbol=symbol)
        for option, signal, payload in (("OnCellSelectionChanged", "cellSelectionChanged", "TableCellSelection"),
                                        ("OnCellEdited", "cellEdited", "TableCellEdit")):
            handler = config.pop(option)
            if handler:
                signals.append({"Id": f"{node_id}__{signal}", "Signal": signal,
                                "PayloadClass": f"labkit.app.event.{payload}",
                                "AcceptsPayload": True, "Callback": handler})
    if kind == "workbench":
        usage = config.pop("Usage")
        title = config.pop("UsageTitle")
        workspace, action = config.pop("Workspace"), config["HeaderAction"]
        if not isinstance(config["LinkedPages"], bool) or config["LinkedPages"] and (
                not workspace or not children or len(children) != len(workspace.get("pages", []))
                or any(child["constructor"] != "labkit.app.layout.tab" for child in children)):
            reject_options(options, "LinkedPages requires one control tab per workspace page",
                           code="invalid-layout-options", symbol=symbol)
        if usage:
            section = _constructor("section", ["applicationUsageSection", title, [
                _constructor("statusPanel", ["applicationUsage"], {"Title": title, "Text": usage})]])
            if children and children[0]["constructor"] == "labkit.app.layout.tab":
                children[0] = deepcopy(children[0])
                children[0]["arguments"][2].append(section)
            else:
                children.append(section)
        config["HeaderAction"] = action["arguments"][0] if action else ""
        children.extend(item for item in (workspace, action) if item)
    elif kind in ("section", "tab", "workspacePage"):
        config["Title"] = values["title"]
    elif kind == "workspace":
        children = layout.get("pages", [values["child"]] if values["child"] else [])
    elif kind == "slider" and config["Value"] == [] and config["Limits"]:
        config["Value"] = config["Limits"][0]
    elif kind == "plotArea":
        axes = config.pop("AxisIds")
        if isinstance(axes, str):
            axes = [axes]
        if not axes:
            reject_options(options, "Python source plan requires nonempty plot AxisIds",
                           code="invalid-layout-options", symbol=symbol)
        if "Layout" not in options:
            config["Layout"] = "stack" if len(axes) > 1 else "single"
        if "RowWeights" in options:
            weights = config["RowWeights"]
            if (config["Layout"] != "stack" or not isinstance(weights, list) or len(weights) != len(axes)
                    or any(type(w) not in (int, float) or not 1 <= w <= 2147483647 or int(w) != w for w in weights)):
                reject_options(options, "RowWeights requires one positive integer per stacked axis",
                               code="invalid-layout-options", symbol=symbol)
        scroll_zoom = config["ScrollZoomAxes"] or ["xy"] * len(axes)
        if isinstance(scroll_zoom, str):
            scroll_zoom = [scroll_zoom]
        if (not isinstance(scroll_zoom, list) or len(scroll_zoom) != len(axes)
                or any(mode not in ("xy", "x", "y") for mode in scroll_zoom)):
            reject_options(options, "ScrollZoomAxes requires an x, y, or xy mode for each axis",
                           code="invalid-layout-options", symbol=symbol)
        config["ScrollZoomAxes"] = scroll_zoom
        config["Interactions"] = [interaction_plan(item, axes) for item in config["Interactions"]]
    elif kind == "button":
        config["Label"] = values["label"]
        if "Tooltip" not in options:
            config["Tooltip"] = values["label"]
        signals.append({"Id": f"{node_id}__pressed", "Signal": "pressed", "PayloadClass": "",
                        "AcceptsPayload": False, "Callback": values["callback"]})
    branches = [layout_nodes(child) for child in children]
    page_ids = [branch[0]["Id"] for branch in branches] if kind == "workspace" and layout.get("pages") else []
    capabilities = ["text"] if kind == "workspacePage" and config["Heading"] else CAPABILITIES.get(kind, [])
    node = {"Kind": kind, "Id": node_id, "ChildIds": [branch[0]["Id"] for branch in branches],
            "Capabilities": capabilities, "Signals": signals,
            "Renderer": values.get("renderer", []), "AxisIds": axes, "PageIds": page_ids,
            "InitialPage": layout.get("initialPage", ""), "Configuration": config}
    return [node, *(descendant for branch in branches for descendant in branch)]


def interaction_plan(item, axes):
    symbol = item["constructor"]
    kind = symbol.rsplit(".", 1)[-1]
    options = item["options"]
    if kind not in ("rectangle", "scaleReference", "interval", "anchorPath", "pairedAnchors", "pointSlots", "regionSelection") or len(item["arguments"]) != 2:
        reject_options(options, "Unsupported plot interaction",
                       code="invalid-interaction-options", symbol=symbol)
    target, changed = item["arguments"]
    axis_key = "Axes" if kind == "pairedAnchors" else "Axis"
    allowed = {axis_key, "Style", "Instruction"}
    if kind in ("rectangle", "pointSlots", "regionSelection"):
        allowed.add("OnBackgroundPressed")
    elif kind == "interval":
        allowed.add("OnScrolled")
    if kind == "pointSlots":
        allowed.add("OnSelectionChanged")
    if (not isinstance(target, str) or not target.isascii() or not target.isidentifier()
            or not isinstance(changed, dict)
            or set(options) - allowed):
        reject_options(options, f"Invalid {kind} declaration",
                       code="invalid-interaction-options", symbol=symbol)
    if kind == "pairedAnchors":
        targets = options.get("Axes")
        if (not isinstance(targets, list) or len(targets) < 2
                or not all(isinstance(axis, str) and axis in axes for axis in targets)
                or len(set(targets)) != len(targets)):
            reject_options(options, f"Invalid paired interaction axes: {target}",
                           code="invalid-interaction-options", symbol=symbol)
        axis_config = {"Axes": targets}
    else:
        axis = options.get("Axis", "main")
        if axis not in axes:
            reject_options(options, f"Unknown interaction axis: {axis}",
                           code="invalid-interaction-options", symbol=symbol)
        axis_config = {"Axis": axis}
    style = options.get("Style", {})
    style_keys = {"color", "lineWidth"}
    if kind == "rectangle":
        style_keys.update(("movable", "resizable"))
    elif kind == "interval":
        style_keys.update(("faceColor", "faceAlpha"))
    elif kind == "anchorPath":
        style_keys.update(("closed", "style", "maxPoints"))
    elif kind == "pairedAnchors":
        style_keys.add("maxPoints")
    elif kind == "regionSelection":
        style_keys.update(("lineStyle", "pointThreshold"))
    elif kind == "pointSlots":
        style_keys.update(("selectedColor", "placeSelectedOnBackground"))
    if not isinstance(style, dict) or set(style) - style_keys:
        reject_options(options, f"Unsupported interaction style: {target}",
                       code="invalid-interaction-options", symbol=symbol)
    color = style.get("color", [1, 1, 0])
    width = style.get("lineWidth", 1.5)
    instruction = options.get("Instruction", "")
    if instruction == "":
        _, _, instructions = workbench_presentation()
        instruction = instructions.get(kind, "")
    background = options.get("OnBackgroundPressed")
    scroll = options.get("OnScrolled")
    selection = options.get("OnSelectionChanged")
    if kind == "regionSelection":
        threshold = style.get("pointThreshold", 2)
        if (type(threshold) not in (int, float) or not isfinite(threshold) or threshold < 0
                or style.get("lineStyle", "--") not in ("-", "--", ":", "-.")):
            reject_options(options, f"Invalid region selection style: {target}",
                           code="invalid-interaction-options", symbol=symbol)
    if kind == "pointSlots":
        selected_color = style.get("selectedColor", [1, .9, .15])
        if (not isinstance(selected_color, list) or len(selected_color) != 3
                or not all(type(channel) in (int, float) and 0 <= channel <= 1 for channel in selected_color)
                or not isinstance(style.get("placeSelectedOnBackground", False), bool)
                or selection and not isinstance(selection, dict)):
            reject_options(options, f"Invalid point slots presentation: {target}",
                           code="invalid-interaction-options", symbol=symbol)
    if kind == "interval":
        face = style.get("faceColor", color)
        alpha = style.get("faceAlpha", 0.12)
        if (not isinstance(face, list) or len(face) != 3
                or not all(type(component) in (int, float) and 0 <= component <= 1 for component in face)
                or type(alpha) not in (int, float) or not 0 <= alpha <= 1
                or scroll and not isinstance(scroll, dict)):
            reject_options(options, f"Invalid interval presentation: {target}",
                           code="invalid-interaction-options", symbol=symbol)
    if kind in ("anchorPath", "pairedAnchors"):
        capacity = style.get("maxPoints")
        minimum_capacity = 1 if kind == "pairedAnchors" else 2
        if (not isinstance(style.get("closed", False), bool)
                or style.get("style", "Curve") not in ("Curve", "Straight lines")
                or capacity is not None and (type(capacity) is not int or capacity < minimum_capacity)):
            reject_options(options, f"Invalid anchor path style: {target}",
                           code="invalid-interaction-options", symbol=symbol)
    if (not isinstance(color, list) or len(color) != 3
            or not all(type(channel) in (int, float) and 0 <= channel <= 1 for channel in color)
            or type(width) not in (int, float) or not isfinite(width) or width <= 0
            or not all(isinstance(style.get(key, True), bool) for key in ("movable", "resizable"))
            or not isinstance(instruction, str) or background and not isinstance(background, dict)):
        reject_options(options, f"Invalid interaction presentation: {target}",
                       code="invalid-interaction-options", symbol=symbol)
    return {"Id": target, "Kind": kind, "Capabilities": [kind],
            "Configuration": {**axis_config, "Style": style, "Instruction": instruction},
            "Signals": [{"Signal": signal, "Callback": handle}
                        for signal, handle in (("interactionChanged", changed),
                                               ("backgroundPressed", background),
                                               ("selectionChanged", selection),
                                               ("scrolled", scroll))
                        if handle]}



def _constructor(kind, arguments, options=None):
    return {"constructor": f"labkit.app.layout.{kind}", "arguments": arguments, "options": options or {}}
