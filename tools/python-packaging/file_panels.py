"""Source-record file panel transactions for the declaration-driven target."""
from pathlib import Path

import numpy as np
from PySide6 import QtWidgets as W

from callback_runtime import dialog_context, notify_context
from matlab_values import StructVector
from sdk_links import list_selection, source_paths, source_record
from workbench import Unsupported, binding


def bound(state, path):
    parent, leaf = binding(state, path)
    return parent[leaf]


def source_records(state, config):
    records = bound(state, config["Bind"])
    if type(records) is dict:
        records = StructVector([records])
    if not isinstance(records, StructVector):
        raise Unsupported("File panel Bind must contain canonical source records")
    source_paths(records)
    if len({record["id"] for record in records}) != len(records):
        raise Unsupported("File panel source IDs must be unique")
    return records


def visible_records(state, config):
    return [record for record in source_records(state, config) if record["role"] == config["SourceRole"]]


class FilePanels:
    def __init__(self, refresh, context, picker, entries):
        self.refresh = refresh
        self.context = context
        self.picker = picker
        self.entries = entries

    def paths(self, state, node):
        return [record["path"] for record in visible_records(state, node["Configuration"])]

    def pick(self, workbench, node):
        if self.picker is not None:
            return self.picker(node["Id"])
        config = node["Configuration"]
        pairs = config["Filters"]
        if isinstance(pairs, str):
            pairs = [pairs]
        if pairs and isinstance(pairs[0], list):
            pairs = [item for pair in pairs for item in pair]
        filters = ";;".join(f"{description} ({pattern.replace(';', ' ')})"
                            for pattern, description in zip(pairs[::2], pairs[1::2], strict=True))
        if config["SelectionMode"] == "single":
            filename, _ = W.QFileDialog.getOpenFileName(workbench, config["Label"], "", filters)
            return [filename] if filename else []
        return W.QFileDialog.getOpenFileNames(workbench, config["Label"], "", filters)[0]

    def pick_folder(self, node, recursive):
        chosen = dialog_context(self.context, "chooseInputFolder", "")
        if chosen["Cancelled"]:
            return None
        root = Path(chosen["Value"])
        if not root.is_dir():
            raise Unsupported("Selected source folder is unavailable")
        config = node["Configuration"]
        filters = config["Filters"]
        filters = [filters] if isinstance(filters, str) else np.asarray(filters, dtype=object).ravel().tolist()
        if len(filters) % 2 == 0:
            filters = filters[::2]
        patterns = {part.strip() for value in filters for part in value.split(";") if part.strip()}
        if any(Path(pattern).name != pattern or pattern in (".", "..") for pattern in patterns):
            raise Unsupported("Folder import filters must be filename patterns")
        search = root.rglob if recursive else root.glob
        paths = sorted({str(path) for pattern in patterns for path in search(pattern) if path.is_file()})
        if recursive and len(paths) > 500:
            confirmation = dialog_context(self.context, "chooseOption",
                                          f"Recursive scan found {len(paths)} matching file(s). Continue?",
                                          ["Continue", "Cancel"], Title="Large folder scan",
                                          DefaultChoice="Cancel", CancelChoice="Cancel")
            if confirmation["Cancelled"] or confirmation["Value"] != "Continue":
                return None
        return paths

    def filter_paths(self, config, current, paths):
        role = config.get("PathFilter")
        if not role:
            return paths
        known = {record["path"] for record in current}
        proposed = [path for path in paths if path not in known]
        if not proposed:
            return paths
        mask = np.asarray(self.entries[role](np.asarray(proposed, dtype=str)))
        if (mask.dtype.kind != "b" or mask.size != len(proposed) or mask.ndim > 2
                or (mask.ndim == 2 and mask.shape[0] != 1)):
            raise Unsupported("fileList PathFilter must return one logical value per newly proposed path.")
        accepted = mask.ravel().tolist()
        accepted_count = sum(accepted)
        rejected_count = len(accepted) - accepted_count
        if not rejected_count:
            return paths
        description = config["PathFilterDescription"]
        if accepted_count:
            message = (f"Kept {accepted_count} {description} file(s) and filtered "
                       f"{rejected_count} unsupported file(s).")
        else:
            message = f"No {description} files matched. Filtered {rejected_count} unsupported file(s)."
        notify_context(self.context, "alert", message, "Unsupported files filtered")
        decisions = iter(accepted)
        return [path for path in paths if path in known or next(decisions)]

    def prepare(self, state, node, event, value):
        config = node["Configuration"]
        records = source_records(state, config)
        visible = visible_records(state, config)
        if event == "sourcesChanged":
            paths, action, removed = value
            importing_folder = action in ("FolderLabel", "RecursiveFolderLabel")
            maximum = config["MaxFiles"]
            if importing_folder:
                paths = list(dict.fromkeys(paths))
                if isinstance(maximum, (int, float)):
                    paths = paths[:int(maximum)]
            if importing_folder or action == "ChooseLabel":
                paths = self.filter_paths(config, visible, paths)
            if not config["AllowDuplicatePaths"]:
                paths = list(dict.fromkeys(paths))
            if isinstance(maximum, (int, float)) and len(paths) > maximum:
                raise Unsupported("File list exceeds its configured capacity")
            if action == "RemoveLabel":
                replacement = [record for i, record in enumerate(visible, 1) if i not in removed]
            else:
                replacement = self.reconcile(visible, paths, config["SourceRole"], config["SourceIdPrefix"])
            first = next((i for i, record in enumerate(records) if record["role"] == config["SourceRole"]), len(records))
            updated = StructVector([*records[:first], *replacement,
                                    *(record for record in records[first:] if record["role"] != config["SourceRole"])],
                                   fields=records.fields, column=records.column)
            parent, leaf = binding(state, config["Bind"])
            parent[leaf] = updated
            if self.refresh is not None:
                state = self.refresh(state, self.context)
            visible = replacement
            count = len(visible) if config["SelectionMode"] == "multiple" else min(1, len(visible))
            indices = list(range(1, count + 1)) if importing_folder or action == "ChooseLabel" else []
        else:
            indices = value["Indices"]
        if any(type(index) is not int or not 1 <= index <= len(visible) for index in indices):
            raise Unsupported("File panel selection index is out of range")
        if config["SelectionBind"]:
            selected = list_selection(Ids=[visible[i - 1]["id"] for i in indices], Indices=indices)
            parent, leaf = binding(state, config["SelectionBind"])
            parent[leaf] = selected
        else:
            selected = list_selection(Indices=indices)
        return state, "listSelectionChanged", selected

    @staticmethod
    def reconcile(current, paths, role, prefix):
        reserved = {record["id"] for record in current}
        remaining = list(current)
        replacement = []
        next_index = 1
        for path in paths:
            match = next((i for i, record in enumerate(remaining) if record["path"] == path), None)
            if match is not None:
                replacement.append(remaining.pop(match))
            else:
                while f"{prefix}-{next_index}" in reserved:
                    next_index += 1
                replacement.append(source_record(f"{prefix}-{next_index}", role, path))
                next_index += 1
        return replacement

    @staticmethod
    def operations(state, node):
        config = node["Configuration"]
        visible = visible_records(state, config)
        operations = [
            {"target": node["Id"], "kind": "filePaths", "value": [record["path"] for record in visible]},
        ]
        if not config["SelectionBind"]:
            return operations
        selection = bound(state, config["SelectionBind"])
        selection = list_selection(Ids=selection["Ids"], Indices=selection["Indices"])
        indices = selection["Indices"]
        ids = selection["Ids"]
        if (any(not 1 <= index <= len(visible) for index in indices)
                or ids and ids != [visible[i - 1]["id"] for i in indices]):
            raise Unsupported("File panel selection does not match its source identities")
        operations.append({"target": node["Id"], "kind": "listSelection", "value": selection})
        return operations
