"""Resolve and emit the supported MATLAB function closure from declared entry symbols."""
import argparse
import ast
from collections import deque
from dataclasses import dataclass
from functools import cache
from importlib import import_module
from ntpath import isreserved
from pathlib import Path
import re

from ast_probe import ParsedSources, TranslationError, fail, static_method
from facade_requirements import SDK_ROOT, require_facade
from matlab_source import SourceResolutionError, qualified_parts, resolve_private_source, resolve_source, source_owner
from translate_ast import BASE_IMPORTS, BUILTINS, LINKED_IMPORTS, OPTIONAL_BUILTINS, Emitter, named_constraints


@dataclass(frozen=True)
class FacadeLink:
    function: str
    outputs: int
    modules: tuple[str, ...] = ()
    groups: tuple[str, ...] = ()

    @property
    def target(self):
        return f"_m_sdk.{self.function}"


LINKS = {
    "labkit.rhs.indexFile": FacadeLink("index_rhs_file", 2, modules=("rhs_link.py",)),
    "labkit.rhs.readWindow": FacadeLink("read_rhs_window", 2, modules=("rhs_link.py",)),
    "labkit.biosignal.readRecording": FacadeLink(
        "read_biosignal_recording", 2, modules=("biosignal_link.py",), groups=("mat",)),
    "labkit.dta.loadFile": FacadeLink("load_dta_file", 2, modules=("dta_link.py",)),
    "labkit.dta.detectPulses": FacadeLink("detect_dta_pulses", 2, modules=("dta_link.py",)),
    "labkit.dta.detectType": FacadeLink("detect_dta_type", 2, modules=("dta_tables.py",)),
    "labkit.app.source.emptyRecords": FacadeLink("empty_records", 1),
    "labkit.app.source.paths": FacadeLink("source_paths", 1),
    "labkit.app.source.record": FacadeLink("source_record", 1),
    "labkit.app.event.TableCellSelection": FacadeLink("table_cell_selection", 1),
    "labkit.app.event.ListSelection": FacadeLink("list_selection", 1),
}


def runtime_requirements(target_references, *, mat_objects=False):
    modules = set()
    groups = set()
    for name, (_, module, group) in OPTIONAL_BUILTINS.items():
        if BUILTINS[name] in target_references:
            if module:
                modules.add(module)
            if group:
                groups.add(group)
    for link in LINKS.values():
        if link.target in target_references:
            modules.update(link.modules)
            groups.update(link.groups)
    modules.update(module + ".py" for alias, module in LINKED_IMPORTS.items()
                   if any(target.startswith(alias + ".") for target in target_references))
    if {"_m_runtime.graphics_surface", BUILTINS["openfig"]} & target_references:
        modules.add("surface_geometry.py")
    if "nidmm_runtime.py" in modules:
        groups.add("nidmm")
    if "serial_runtime.py" in modules:
        groups.add("serial")
    if "video_runtime.py" in modules:
        groups.add("video")
    needs_timetable_writer = {BUILTINS["timetable"], BUILTINS["save"]} <= target_references
    needs_dmm_archive = {"_m_nidmm.open_backend", BUILTINS["save"]} <= target_references
    uses_mat_files = bool({BUILTINS["load"], BUILTINS["save"]} & target_references)
    if "_m_mat.save_mat_fields" in target_references:
        # Field types are determined by the scalar struct at runtime.
        groups.update(("mat", "mat-objects"))
        modules.add("mat_objects.py")
    elif needs_timetable_writer or needs_dmm_archive or (mat_objects and uses_mat_files):
        groups.add("mat-objects")
        modules.add("mat_objects.py")
    return modules, sorted(groups)


ANCHOR_RUNTIME_ENTRIES = {
    "runtime.anchorCurve": "labkit.app.interaction.interpolateAnchorPath",
    "runtime.insertAnchor": "labkit.app.internal.interaction.addOrInsertAnchor",
}
PLOT_STYLE_ROLE = "runtime.adjustPlotStyle"
PLOT_STYLE_SOURCE = SDK_ROOT / "+labkit" / "+app" / "+internal" / "+native" / "private" / "applyAxesStyleCommand.m"
# App SDK calls cross the target runtime boundary unless explicitly shared.
SHARED_SOURCE_SYMBOLS = frozenset({
    "labkit.app.interaction.interpolateAnchorPath",
    "labkit.app.interaction.scaleBarGeometry",
    "labkit.app.interaction.scaleCalibration",
})


PRIVATE_ADAPTERS = {
    SDK_ROOT / "+labkit/+nidmm/private" / local: (f"_m_nidmm.{target}", 1)
    for local, target in {
        "niDmmAvailability.m": "availability",
        "niDmmDiscovery.m": "discover",
        "openNiDmmBackend.m": "open_backend",
    }.items()
}


def is_shared_source_symbol(name, find_source):
    parts = name.split(".")
    return (name in SHARED_SOURCE_SYMBOLS
            or (len(parts) == 3 and parts[0] == "labkit" and parts[1] not in {"app", "contract"}
                and parts[2] != "version"
                and find_source(f"labkit.{parts[1]}.version", (SDK_ROOT,)) is not None))


def linked_runtime_references(tree, source_functions):
    namespaces = BASE_IMPORTS | LINKED_IMPORTS
    used = set()
    for statement in tree.body:
        for node in ast.walk(statement):
            if not isinstance(node, ast.Attribute) or not isinstance(node.value, ast.Name):
                continue
            alias = node.value.id
            if alias not in namespaces:
                continue
            target = f"{alias}.{node.attr}"
            if target in used:
                continue
            if not hasattr(import_module(namespaces[alias]), node.attr):
                reason = f"missing Python target {target}"
                if isinstance(statement, ast.FunctionDef):
                    fail(source_functions[statement.name], "link", reason)
                raise TranslationError(f"link: {reason}")
            used.add(target)
    return used


def link(entries, roots, facade_links=None, *, declared_sources=None, context_roles=None, source_files=None, renderer_factories=None,
         target_references=None, parsed_sources=None, runtime_entries=(), app_assets=None, required_facades=None,
         definition_metadata=None):
    roots = tuple(Path(root).resolve() for root in roots)
    find_source = cache(resolve_source)
    find_private_source = cache(resolve_private_source)
    facade_links = {name: (link.target, link.outputs) for name, link in LINKS.items()} | (facade_links or {})
    declared_sources = declared_sources or {}
    context_roles = context_roles or {}
    context_slots = {}
    parsed_sources = parsed_sources if parsed_sources is not None else ParsedSources()
    used_sources = set()
    pending = deque()
    seen = set()
    emitted = {}
    source_functions = {}
    named_targets = {}
    variadic_targets = set()
    owners = {}
    asset_members = {}
    definition_source, metadata = definition_metadata or (None, {})
    needs_metadata = False

    def load(source):
        used_sources.add(source)
        return parsed_sources.functions(source)

    def schedule(symbol, source, function, context_slot=None):
        prior = owners.setdefault(symbol, source)
        if prior != source:
            raise TranslationError(f"MATLAB owner {symbol} maps to both {prior} and {source}")
        key = (symbol, source, function)
        node = load(source).get(function)
        if node is None:
            raise TranslationError(f"{source}: missing MATLAB function {function}")
        if context_slot is not None:
            arity = len(node.n_sig.l_inputs)
            slot = context_slot if context_slot >= 0 else arity + context_slot
            if not 0 <= slot < arity:
                raise TranslationError(f"Invalid CallbackContext position for {symbol}.{function}")
            prior_slot = context_slots.get(key)
            if prior_slot is not None and prior_slot != slot:
                raise TranslationError(f"Conflicting CallbackContext positions for {symbol}.{function}")
            if prior_slot is None:
                context_slots[key] = slot
                # A second pass may add typed call edges after a previously untyped pass.
                if key in seen and key not in pending:
                    pending.append(key)
        if key not in seen:
            seen.add(key)
            pending.append(key)
        # Length-prefixed names distinguish package components and file-local helpers.
        parts = [*qualified_parts(symbol), function]
        python_name = "_linked_" + "".join(f"{len(part)}_{part}" for part in parts)
        named_targets[python_name] = tuple(str(item.n_name.n_field) for item in named_constraints(node))
        if node.n_sig.l_inputs and str(node.n_sig.l_inputs[-1]) == "varargin":
            variadic_targets.add(python_name)
        return python_name, len(node.n_sig.l_outputs)

    public = {}
    public_arities = {}
    for entry in entries:
        if entry in declared_sources:
            raw_source, function = declared_sources[entry]
            source = Path(raw_source).resolve()
            owner = source_owner(source, roots)
            public[entry], public_arities[entry] = schedule(owner, source, function, context_roles.get(entry))
            if entry == "lifecycle.OnStart":
                signature = load(source)[function].n_sig
                if len(signature.l_inputs) != 2 or len(signature.l_outputs) != 1:
                    raise TranslationError("OnStart requires state and context inputs and one state output")
            continue
        source = find_source(entry, roots)
        if source is None:
            raise TranslationError(f"Unknown MATLAB entry symbol {entry}")
        public[entry] = schedule(entry, source, entry.rsplit(".", 1)[-1])[0]

    events = {name for role, name in public.items() if role.startswith(("event.", "interaction."))}
    for role in runtime_entries:
        if role == PLOT_STYLE_ROLE:
            source = PLOT_STYLE_SOURCE
            symbol = source.stem
        else:
            symbol = ANCHOR_RUNTIME_ENTRIES[role]
            source = find_source(symbol, (SDK_ROOT,))
        if source is None or not source.is_file():
            raise TranslationError(f"Missing SDK runtime source: {symbol}")
        public[role] = schedule(symbol, source, symbol.rsplit(".", 1)[-1])[0]

    while pending:
        owner, source, function = pending.popleft()
        functions = load(source)
        node = functions[function]

        def resolve(name, slot, location=None):
            nonlocal needs_metadata
            try:
                if name in functions and not static_method(functions[name]):
                    return schedule(owner, source, name, slot)
                if required_facades is not None and not source.is_relative_to(SDK_ROOT / "+labkit"):
                    require_facade(node, name, required_facades, "link")
                if name in facade_links:
                    return facade_links[name]
                if is_shared_source_symbol(name, find_source):
                    dependency = find_source(name, (SDK_ROOT,))
                    if dependency is not None:
                        return schedule(name, dependency, name.rsplit(".", 1)[-1], slot)
                    return None
                if "." not in name:
                    dependency = find_private_source(name, source)
                    if dependency is None:
                        return None
                    if dependency in PRIVATE_ADAPTERS:
                        used_sources.add(dependency)
                        return PRIVATE_ADAPTERS[dependency]
                    return schedule(source_owner(dependency, (*roots, SDK_ROOT)), dependency, name, slot)
                dependency = find_source(name, roots)
                if dependency is None:
                    class_name, _, method = name.rpartition(".")
                    class_file = find_source(class_name, roots)
                    if class_file is None or not static_method(parsed_sources.functions(class_file).get(method)):
                        return None
                    return schedule(class_name, class_file, method, slot)
                if dependency == definition_source:
                    needs_metadata = True
                    return "_linked_app_definition_metadata", 1
                return schedule(name, dependency, name.rsplit(".", 1)[-1], slot)
            except SourceResolutionError as error:
                fail(location if location is not None else node, "link", str(error),
                     code=error.code, symbol=error.symbol)

        def asset_path(location, parts):
            app_folder, source_root, assets = app_assets
            if (not source.is_relative_to(source_root)
                    or any(not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", part) or part.endswith((" ", "."))
                           for part in parts)):
                fail(location, "link", "expected a portable asset path within the owning App")
            candidate = source.parent.joinpath(*parts)
            relative = candidate.relative_to(source_root)
            if any(isreserved(part) for part in relative.parts):
                fail(location, "link", f"nonportable App asset path: {relative.as_posix()}")
            name = f"assets/{relative.as_posix()}"
            archive_name = f"{app_folder}/{name}"
            # A ZIP can contain paths that collapse to one file or directory on
            # Windows and on default macOS volumes.
            for member in (*relative.parents, relative):
                if member == Path("."):
                    continue
                spelling = member.as_posix()
                entry = (spelling, member == relative)
                previous = asset_members.setdefault(spelling.casefold(), entry)
                if previous != entry:
                    fail(location, "link", f"App asset paths collide on case-insensitive filesystems: "
                                          f"{previous[0]} and {spelling}")
            if not candidate.is_file():
                fail(location, "link", f"missing or linked App asset {'/'.join(parts)}")
            if archive_name not in assets:
                directory = source_root
                for part in relative.parts:
                    if not any(entry.name == part for entry in directory.iterdir()):
                        fail(location, "link",
                             f"App asset path must match filesystem spelling: {relative.as_posix()}")
                    directory /= part
                if candidate.resolve() != candidate:
                    fail(location, "link", f"missing or linked App asset {'/'.join(parts)}")
                assets[archive_name] = candidate.read_bytes()
            return name

        encoder = Emitter({}, resolve=resolve, named_targets=named_targets, variadic_targets=variadic_targets,
                          asset_path=asset_path if app_assets is not None else None)
        python_name = schedule(owner, source, function)[0]
        encoder.event_callback = python_name in events
        emitted[(owner, function)] = encoder.function(
            node, generated_name=python_name, context_slot=context_slots.get((owner, source, function)))
        source_functions[python_name] = node

    imports = [f"import {module} as {alias}" for alias, module in BASE_IMPORTS.items()]
    lines = []
    lines.extend(emitted.values())
    if needs_metadata:
        fields = ", ".join(f"{key!r}: _m_runtime.text({value!r})" for key, value in metadata.items())
        lines.append("def _linked_app_definition_metadata(*, _m_nargout=1):\n"
                     f"    return {{{fields}}}")
    for role, arguments in (renderer_factories or {}).items():
        handles = [f"_m_runtime.NestedFunction({public.pop(key)}, {public_arities[key]})"
                   for key in arguments]
        arguments_code = ", ".join(handles)
        public[role] = f"_m_runtime.RendererFactory({public[role]}, ({arguments_code},))"
    lines.append("ENTRIES = {" + ", ".join(f"{key!r}: {value}" for key, value in public.items()) + "}")
    tree = ast.parse("\n\n".join(lines), "<linked MATLAB closure>")
    used_targets = linked_runtime_references(tree, source_functions)
    imports.extend(f"import {module} as {alias}" for alias, module in LINKED_IMPORTS.items()
                   if any(target.startswith(alias + ".") for target in used_targets))
    output = "\n\n".join([*imports, *lines]) + "\n"
    compile(output, "<linked MATLAB closure>", "exec")
    if source_files is not None:
        source_files.update(used_sources)
    if target_references is not None:
        target_references.update(used_targets)
    return output, tuple(emitted)


def link_declaration(references, repository, roots, facade_links=None, *, source_files=None, target_references=None,
                     parsed_sources=None, runtime_entries=(), app_assets=None, required_facades=None,
                     definition_metadata=None):
    """Compile extracted roles using the exact source identified by MATLAB."""
    sources = {}
    renderer_factories = {}

    def source_for(ref, role):
        symbol = ref["symbol"]
        file = Path(ref["file"])
        if not ref["file"]:
            raise TranslationError(f"{role}: unsupported or unresolved MATLAB handle {symbol!r}")
        if file.is_absolute() or ".." in file.parts:
            raise TranslationError(f"{role}: expected a repository-relative source path")
        function = symbol.rsplit(">", 1)[-1].rsplit(".", 1)[-1]
        qualified_parts(function)
        return Path(repository) / file, function

    for ref in references:
        role = ref["owner"]
        if role in sources:
            raise TranslationError(f"Duplicate MATLAB declaration role: {role}")
        kind = ref["kind"]
        if kind == "nestedFactory":
            arguments = ref["arguments"]
            if not role.startswith("renderer.") or not arguments:
                raise TranslationError(f"{role}: expected a renderer factory with handle arguments")
            renderer_factories[role] = handles = []
            for index, argument in enumerate(arguments):
                if not isinstance(argument, dict) or argument.get("kind") not in ("simple", "scopedfunction"):
                    raise TranslationError(f"{role}: unsupported renderer factory argument {index + 1}")
                key = f"{role}:argument:{index}"
                sources[key] = source_for(argument, role)
                handles.append(key)
        elif kind not in ("simple", "scopedfunction"):
            raise TranslationError(f"{role}: unsupported MATLAB handle {ref['symbol']!r}")
        sources[role] = source_for(ref, role)
    roles = {}
    for role in sources:
        if role == "lifecycle.CreateState":
            roles[role] = 0
        elif role in ("lifecycle.RefreshState", "lifecycle.OnStart") or role.startswith(("event.", "interaction.")):
            roles[role] = -1
    return link(sources, roots, facade_links, declared_sources=sources, context_roles=roles,
                source_files=source_files, renderer_factories=renderer_factories,
                target_references=target_references, parsed_sources=parsed_sources,
                runtime_entries=runtime_entries, app_assets=app_assets, required_facades=required_facades,
                definition_metadata=definition_metadata)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, action="append", required=True)
    cli.add_argument("--entry", action="append", required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    code, functions = link(args.entry, args.root)
    args.output.write_text(code, encoding="utf-8")
    print(f"Linked {len(functions)} source functions")
