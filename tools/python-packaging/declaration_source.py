"""Evaluate the side-effect-free declaration subset using the compiler's AST."""
import argparse
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
import re
from sys import float_info

import numpy as np

from miss_hit_core import m_ast as a

from ast_probe import ParsedSources, TranslationError, fail, literal_number, literal_text, require_unique_named_options
from facade_requirements import SDK_ROOT, check_facade_requirements, require_facade
from matlab_source import APP_ENTRYPOINT, SourceResolutionError, resolve_private_source, resolve_source
from matlab_subset import InputParser, char, colon, hex2dec, nan_array, pairwise, reshape, string_array
from matlab_values import NestedFunction, NumericalError, Text, Unsupported

DECLARATION_FACADES = {"labkit.image.fileDialogFilter", "labkit.thermal.fileDialogFilter"}

LAYOUT_CONSTRUCTORS = {
    "workbench", "workspace", "workspacePage", "tab", "section", "group",
    "fileList", "field", "rangeField", "slider", "plotArea", "button", "statusPanel", "dataTable",
}


class DeclarationStruct(dict):
    """Scalar MATLAB structure in the pure declaration evaluator."""


class DeclarationRequirements(dict):
    def __init__(self, origin):
        super().__init__()
        self.origin = origin


class DeclarationOptions(dict):
    """Keep a constructor's location during normalization without serializing it."""

    def __init__(self, values, location):
        super().__init__(values)
        self.location = location


class DeclarationCell(list):
    """Distinguish cell literals from ordinary declaration arrays."""

    def __init__(self, values, *, is_row=True):
        super().__init__(values)
        self.is_row = is_row


class DeclarationStringRow(list):
    """A string row that participates in horizontal concatenation."""


@dataclass(frozen=True)
class DeclarationLambda:
    source: Path
    parameters: tuple
    expression: object
    captures: dict


class DeclarationEmptyStruct:
    def __init__(self, fields):
        self.fields = frozenset(fields)


def launch_adapter(primary, package, evaluator, entry):
    """Accept thin launch wrappers and a two-output request adapter."""
    body = primary.n_body.l_statements
    definition = package + ".definition"

    def launch(statements, receiver, argument, *, initial=False):
        if len(statements) != 1 or not isinstance(statements[0], a.Compound_Assignment_Statement):
            return False
        statement = statements[0]
        call = statement.n_rhs
        if ([str(item) for item in statement.l_lhs] != ["varargout{1:nargout}"]
                or not isinstance(call, a.Reference) or str(call.n_ident) != receiver + ".launch"
                or len(call.l_args) != 1):
            return False
        arg = call.l_args[0]
        if initial:
            return (isinstance(arg, a.Name_Value_Pair) and str(arg.n_name) == "InitialInput"
                    and str(arg.n_value) == argument)
        return isinstance(arg, a.Cell_Reference) and str(arg) == argument + "{:}"

    if launch(body, definition, "varargin"):
        return None
    if len(body) == 2 and isinstance(body[0], a.Simple_Assignment_Statement):
        first = body[0]
        if (isinstance(first.n_rhs, a.Reference) and str(first.n_rhs.n_ident) == definition
                and not first.n_rhs.l_args and launch(body[1:], str(first.n_lhs), "varargin")):
            return None
    if (len(body) == 2 and isinstance(body[0], a.Compound_Assignment_Statement)
            and len(body[0].l_lhs) == 2 and isinstance(body[0].n_rhs, a.Reference)
            and isinstance(body[1], a.If_Statement) and len(body[1].l_actions) == 2):
        request = body[0].n_rhs
        symbol = str(request.n_ident)
        project, args = map(str, body[0].l_lhs)
        normal, seeded = body[1].l_actions
        if (symbol.startswith(package + ".") and [str(x) for x in request.l_args] == ["varargin"]
                and str(normal.n_expr) == f"isempty({project})" and seeded.kind() == "else"
                and launch(normal.n_body.l_statements, definition, args)
                and launch(seeded.n_body.l_statements, definition, project, initial=True)):
            target = evaluator.resolve(symbol, entry, request)
            if target is not None:
                return {"kind": "simple", "symbol": symbol, "file": target.relative_to(evaluator.root).as_posix()}
    fail(primary, "declaration", "Unsupported launch wrapper. Expected a direct Definition launch "
         "or a two-output launch request adapter.", code="invalid-app-entrypoint", symbol=entry.stem)


def evaluate_declaration(source_root, *, source_files=None, parsed_sources=None):
    root = Path(source_root).resolve()
    entries = sorted(path for path in root.glob("labkit_*_app.m")
                     if APP_ENTRYPOINT.fullmatch(path.name) and path.is_file())
    definitions = sorted(path for path in root.glob("+*/definition.m") if path.is_file())
    if len(entries) != 1 or len(definitions) != 1:
        raise TranslationError(
            f"{root}: declaration: Expected one entrypoint and one package definition.m, "
            f"found {len(entries)} and {len(definitions)}.",
            phase="declaration", location=str(root), code="app-source-root")
    entry, = entries
    definition_path, = definitions
    entry_location = f"{entry}:1"
    if entry.is_symlink():
        raise TranslationError(f"{entry_location}: declaration: App entrypoint must be a regular source file",
                               phase="declaration", location=entry_location,
                               code="invalid-app-entrypoint", symbol=entry.stem)
    evaluator = DeclarationEvaluator(root, parsed_sources)
    primary = next(iter(evaluator.functions(entry).values()), None)
    if primary is None:
        raise TranslationError(f"{entry_location}: declaration: primary function must match {entry.stem}",
                               phase="declaration", location=entry_location,
                               code="invalid-app-entrypoint", symbol=entry.stem)
    if str(primary.n_sig.n_name) != entry.stem:
        fail(primary, "declaration", f"primary function must match {entry.stem}",
             code="invalid-app-entrypoint", symbol=entry.stem)
    symbol = definition_path.parent.name[1:] + ".definition"
    try:
        source = resolve_source(symbol, (root,))
    except SourceResolutionError as error:
        location = f"{definition_path}:1"
        raise TranslationError(f"{location}: declaration: {error}", phase="declaration",
                               location=location, code=error.code, symbol=error.symbol) from error
    app = evaluator.function(source, "definition")
    definition = evaluator.functions(source)["definition"]
    if not isinstance(app, dict) or app.get("constructor") != "labkit.app.Definition":
        fail(definition, "declaration", "declaration did not return a LabKit Definition")
    if app["arguments"]:
        fail(definition, "declaration", "Definition requires named options")
    if app["options"].get("Entrypoint") != entry.stem:
        fail(definition, "declaration", f"declaration entrypoint does not match {entry.name}",
             code="invalid-app-entrypoint", symbol=entry.stem)
    try:
        json.dumps(app["options"])
    except TypeError as error:
        fail(definition, "declaration", f"declaration contains an unevaluated value: {error}")
    requirements = app["options"].get("Requirements", {})
    check_facade_requirements(requirements, getattr(requirements, "origin", definition),
                              evaluator.parsed_sources, evaluator.sdk_files)
    for symbol, node in evaluator.facade_calls.items():
        require_facade(node, symbol, requirements, "declaration")
    if source_files is not None:
        source_files.update(evaluator.files)
        source_files.update(evaluator.sdk_files)
    app["options"].launch_adapter = launch_adapter(primary, definition_path.parent.name[1:], evaluator, entry)
    return app["options"]


class DeclarationEvaluator:
    def __init__(self, root, parsed_sources=None):
        self.sdk_files = set()
        self.facade_calls = {}
        self.root = root
        self.parsed_sources = parsed_sources if parsed_sources is not None else ParsedSources()
        self.files = set()
        self.active = set()

    def functions(self, source):
        self.files.add(source)
        return self.parsed_sources.functions(source)

    def resolve(self, symbol, caller, node):
        try:
            if "." not in symbol:
                if symbol in self.functions(caller):
                    return caller
                if caller.is_relative_to(self.root):
                    private = resolve_private_source(symbol, caller)
                    if private is not None:
                        return private
            return resolve_source(symbol, (self.root,))
        except SourceResolutionError as error:
            fail(node, "declaration", str(error), code=error.code, symbol=error.symbol)

    def function(self, source, name, arguments=(), *, requested=1):
        function = self.functions(source).get(name)
        if function is None:
            raise TranslationError(f"{source}: missing declaration helper {name}")
        params = function.n_sig.l_inputs
        variadic = bool(params and str(params[-1]) == "varargin")
        if variadic:
            params = params[:-1]
        outputs = function.n_sig.l_outputs
        if function.l_nested:
            fail(function, "declaration", "nested function closures in declaration helpers are unsupported")
        if not 1 <= requested <= len(outputs):
            fail(function, "declaration", f"requested {requested} outputs but {name} declares {len(outputs)}")
        if not variadic and len(arguments) > len(params):
            fail(function, "declaration", "too many positional inputs")
        defaults = self.positional_defaults(function, params)
        if not function.l_validation and (len(arguments) < len(params) or
                                          not variadic and len(arguments) != len(params)):
            fail(function, "declaration", "incorrect declaration input count")
        key = source, name
        if key in self.active:
            fail(function, "declaration", "recursive declaration helper")
        self.active.add(key)
        try:
            scope = {"nargout": requested, **dict(zip(map(str, params), arguments))}
            if variadic:
                scope["varargin"] = DeclarationCell(arguments[len(params):])
            for param in params[len(arguments):]:
                parameter = str(param)
                default = defaults.get(parameter)
                if default is None:
                    fail(param, "declaration", f"missing required input {parameter}")
                scope[parameter] = self.expression(source, scope, default)
            self.statements(source, scope, function.n_body)
            result = []
            for output in map(str, outputs[:requested]):
                if output not in scope:
                    fail(function, "declaration", f"unassigned output {output}")
                result.append(scope[output])
            return result[0] if requested == 1 else tuple(result)
        finally:
            self.active.remove(key)

    def statements(self, source, scope, body):
        for node in body.l_statements:
            if isinstance(node, a.Simple_Assignment_Statement):
                target = node.n_lhs
                value = self.expression(source, scope, node.n_rhs)
                if isinstance(target, a.Identifier):
                    scope[str(target)] = value
                    continue
                if (isinstance(target, a.Reference) and isinstance(target.n_ident, a.Identifier)
                        and len(target.l_args) == 1):
                    name = str(target.n_ident)
                    row = scope.get(name)
                    if isinstance(row, DeclarationStringRow) and isinstance(value, str):
                        key = self.expression(source, scope, target.l_args[0])
                        index = self.row_index(target, key, row, name)
                        updated = DeclarationStringRow(row)
                        updated[index] = Text(value)
                        scope[name] = updated
                        continue
                if isinstance(target, a.Selection):
                    receiver = self.expression(source, scope, target.n_prefix)
                    name = str(target.n_field)
                    if isinstance(target.n_prefix, a.Identifier) and isinstance(receiver, dict):
                        if isinstance(receiver, DeclarationStruct):
                            scope[str(target.n_prefix)] = DeclarationStruct(receiver, **{name: value})
                            continue
                        if name in receiver:
                            scope[str(target.n_prefix)] = {**receiver, name: value}
                            continue
                    if isinstance(receiver, InputParser) and name == "FunctionName" and isinstance(value, str):
                        receiver[name] = value
                        continue
            elif isinstance(node, a.Compound_Assignment_Statement):
                targets = [str(target) for target in node.l_lhs]
                if not isinstance(node.n_rhs, a.Reference) or not all(
                        name == "~" or name.isidentifier() for name in targets):
                    fail(node, "declaration", "multiple outputs require a static call and local destinations")
                result = self.expression(source, scope, node.n_rhs, requested=len(targets))
                values = (result,) if len(targets) == 1 else result
                for name, value in zip(targets, values, strict=True):
                    if name != "~":
                        scope[name] = value
                continue
            elif isinstance(node, a.If_Statement):
                for action in node.l_actions:
                    if action.kind() == "else" or self.condition(source, scope, action.n_expr):
                        self.statements(source, scope, action.n_body)
                        break
                continue
            elif isinstance(node, a.Naked_Expression_Statement) and isinstance(node.n_expr, a.Reference):
                call = node.n_expr
                if isinstance(call.n_ident, a.Selection):
                    receiver = self.expression(source, scope, call.n_ident.n_prefix)
                    if isinstance(receiver, InputParser):
                        self.parse_option_call(source, scope, call, receiver)
                        continue
            fail(node, "declaration", "expected a supported declaration statement")

    @staticmethod
    def row_index(node, key, row, symbol):
        if type(key) not in (int, float) or not 1 <= key <= len(row) or int(key) != key:
            fail(node, "declaration", f"invalid scalar index for {symbol}")
        return int(key) - 1

    def condition(self, source, scope, expression):
        value = self.expression(source, scope, expression)
        if type(value) not in (int, float, bool):
            fail(expression, "declaration", "condition must be a real or logical scalar")
        return bool(value)

    def parse_option_call(self, source, scope, call, receiver):
        args = self.arguments(source, scope, call.l_args)
        name = str(call.n_ident.n_field)
        try:
            if name == "addParameter" and len(args) == 3:
                key, default, validator = args
                if not isinstance(validator, dict) or validator.get("kind") != "scopedfunction":
                    fail(call, "declaration", "expected a local inputParser validator")

                def validate(value, *, _m_nargout=1):
                    return self.function(self.root / validator["file"], validator["symbol"], (value,))

                receiver.add_parameter(key, default, NestedFunction(validate, 1))
            elif name == "parse":
                receiver.parse(*args)
            else:
                fail(call, "declaration", f"unsupported inputParser syntax: {name}")
        except (NumericalError, Unsupported) as error:
            fail(call, "declaration", str(error))

    def arguments(self, source, scope, arguments):
        values = []
        for arg in arguments:
            if isinstance(arg, a.Cell_Reference) and len(arg.l_args) == 1 and isinstance(arg.l_args[0], a.Reshape):
                items = self.expression(source, scope, arg.n_ident)
                if not isinstance(items, DeclarationCell) or not items.is_row:
                    fail(arg, "declaration", "expected a cell row for argument expansion")
                values.extend(items)
            else:
                values.append(self.expression(source, scope, arg))
        return values

    def positional_defaults(self, function, params):
        blocks = function.l_validation
        if not blocks:
            return {}
        block = blocks[0]
        if len(blocks) != 1 or block.l_attr or len(block.l_items) != len(params):
            fail(block, "declaration", "expected one positional input arguments block")
        defaults = {}
        for param, constraint in zip(params, block.l_items, strict=True):
            if (not isinstance(constraint, a.Entity_Constraints)
                    or not isinstance(constraint.n_name, a.Identifier)
                    or str(constraint.n_name) != str(param)
                    or constraint.l_dim_constraint or constraint.n_class_name
                    or constraint.l_fun_constraint):
                fail(constraint, "declaration", "only untyped positional defaults are supported")
            defaults[str(param)] = constraint.n_default_value
        return defaults

    def workspace_method(self, source, scope, node, args, options):
        receiver = self.expression(source, scope, node.n_ident.n_prefix)
        if not isinstance(receiver, dict) or receiver.get("constructor") != "labkit.app.layout.workspace":
            fail(node, "declaration", "page methods require a workspace")
        method = str(node.n_ident.n_field)
        pages = receiver.get("pages", [])
        if not args or not isinstance(args[0], str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", args[0]):
            fail(node, "declaration", "expected a workspace page ID")
        page_id = args[0]
        page_ids = [page["arguments"][0] for page in pages]
        if method == "initialPage":
            if len(args) != 1 or options or page_id not in page_ids:
                fail(node, "declaration", "workspace initial page must refer to a declared page")
            return {**receiver, "initialPage": page_id}
        if receiver["arguments"] or page_id in page_ids or len(args) != 3:
            fail(node, "declaration", "expected a unique page on a workspace without direct content")
        _, title, content = args
        children = list(content) if isinstance(content, DeclarationCell) and content.is_row else [content]
        allowed = {"plotArea", "dataTable", "group", "section", "field", "slider", "fileList", "button", "statusPanel"}
        if (not isinstance(title, str) or not title or not children
                or any(not isinstance(child, dict) or child.get("constructor", "").rsplit(".", 1)[-1] not in allowed
                       for child in children)
                or set(options) - {"Heading", "Subtitle", "Note"}
                or not all(isinstance(value, str) for value in options.values())):
            fail(node, "declaration", "invalid workspace page content or text options")
        page = {"constructor": "labkit.app.layout.workspacePage",
                "arguments": [page_id, title, children], "options": DeclarationOptions(options, node.loc())}
        return {**receiver, "pages": [*pages, page],
                "initialPage": receiver.get("initialPage", page_id)}

    def nested_factory(self, source, symbol, args):
        function = self.functions(source).get(symbol.rsplit(".", 1)[-1])
        if function is None:
            return None
        outputs = function.n_sig.l_outputs
        if not function.l_nested or len(outputs) != 1 or len(args) != len(function.n_sig.l_inputs):
            return None
        statements = function.n_body.l_statements
        last = statements[-1] if statements else None
        if (not isinstance(last, a.Simple_Assignment_Statement)
                or str(last.n_lhs) != str(outputs[0]) or not isinstance(last.n_rhs, a.Function_Pointer)):
            return None
        nested = str(last.n_rhs.n_name)
        if nested not in {str(item.n_sig.n_name) for item in function.l_nested}:
            return None
        return {"kind": "nestedFactory", "symbol": symbol, "file": source.relative_to(self.root).as_posix(),
                "nestedSymbol": nested, "arguments": args}

    def expression(self, source, scope, node, *, requested=1):
        if isinstance(node, a.String_Literal):
            return Text(literal_text(node))
        if isinstance(node, a.Char_Array_Literal):
            return literal_text(node)
        if isinstance(node, a.Number_Literal):
            return literal_number(node, "declaration")
        if isinstance(node, a.Identifier):
            name = str(node)
            if name in scope:
                return scope[name]
            if name == "inputParser":
                return InputParser()
            if name in ("true", "false"):
                return name == "true"
            if name in ("eps", "realmax"):
                return float_info.epsilon if name == "eps" else float_info.max
            fail(node, "declaration", f"unresolved name {name}")
        if isinstance(node, a.Range_Expression):
            first = self.expression(source, scope, node.n_first)
            last = self.expression(source, scope, node.n_last)
            stride = self.expression(source, scope, node.n_stride) if node.n_stride else 1
            try:
                return colon(first, last, stride).tolist()
            except (ValueError, Unsupported) as error:
                fail(node, "declaration", str(error))
        if isinstance(node, a.Unary_Operation) and node.t_op.value in ("+", "-"):
            value = self.expression(source, scope, node.n_expr)
            if type(value) not in (int, float):
                fail(node, "declaration", "expected a signed numeric scalar")
            return -value if node.t_op.value == "-" else value
        if isinstance(node, (a.Selection, a.Dynamic_Selection)):
            record = self.expression(source, scope, node.n_prefix)
            key = (str(node.n_field) if isinstance(node, a.Selection)
                   else self.expression(source, scope, node.n_field))
            if isinstance(record, InputParser) and key == "Results":
                return record["Results"]
            if not isinstance(record, dict) or not isinstance(key, str) or key not in record:
                fail(node, "declaration", f"unresolved field {key}")
            return record[key]
        if isinstance(node, a.Binary_Operation) and node.t_op.value in ("==", "~="):
            left = self.expression(source, scope, node.n_lhs)
            right = self.expression(source, scope, node.n_rhs)
            scalar_text = (isinstance(left, str) and isinstance(right, str)
                           and (isinstance(left, Text) or isinstance(right, Text)
                                or len(left) == len(right) == 1))
            scalar_real = type(left) in (int, float, bool) and type(right) in (int, float, bool)
            if not (scalar_text or scalar_real):
                fail(node, "declaration", "equality requires comparable scalar values")
            return (left == right) == (node.t_op.value == "==")
        if isinstance(node, a.Binary_Operation) and node.t_op.value == "/":
            row = self.expression(source, scope, node.n_lhs)
            scale = self.expression(source, scope, node.n_rhs)
            if (isinstance(row, list) and all(type(item) in (int, float) for item in row)
                    and type(scale) in (int, float) and scale):
                return [item / scale for item in row]
            fail(node, "declaration", "row division requires numeric values and a nonzero scalar")
        if isinstance(node, a.Binary_Operation) and node.t_op.value == ".^":
            left = self.expression(source, scope, node.n_lhs)
            right = self.expression(source, scope, node.n_rhs)
            for value in (left, right):
                if not (type(value) in (int, float) or type(value) is list
                        and all(type(item) in (int, float) for item in value)):
                    fail(node, "declaration", "elementwise power requires real scalars or rows")
            try:
                with np.errstate(invalid="raise", over="raise", divide="raise"):
                    result = pairwise("float_power", left, right)
                    return result.item() if result.ndim == 0 else result.ravel().tolist()
            except (Unsupported, ValueError, FloatingPointError) as error:
                fail(node, "declaration", str(error))
        if isinstance(node, a.Binary_Operation) and node.t_op.value in ("&&", "||"):
            left = self.condition(source, scope, node.n_lhs)
            if node.t_op.value == "&&":
                return left and self.condition(source, scope, node.n_rhs)
            return left or self.condition(source, scope, node.n_rhs)
        if isinstance(node, a.Binary_Operation) and node.t_op.value == "-":
            left = self.expression(source, scope, node.n_lhs)
            right = self.expression(source, scope, node.n_rhs)
            if type(left) in (int, float) and type(right) in (int, float):
                return left - right
            fail(node, "declaration", "subtraction requires real scalar operands")
        if isinstance(node, a.Binary_Operation) and node.t_op.value == "+":
            left = self.expression(source, scope, node.n_lhs)
            right = self.expression(source, scope, node.n_rhs)
            if isinstance(left, DeclarationStringRow) and isinstance(right, DeclarationStringRow):
                if len(left) != len(right):
                    fail(node, "declaration", "incompatible string row lengths")
                return DeclarationStringRow(Text(a + b) for a, b in zip(left, right, strict=True))
            if isinstance(left, DeclarationStringRow) and isinstance(right, str):
                return DeclarationStringRow(Text(item + right) for item in left)
            if isinstance(right, DeclarationStringRow) and isinstance(left, str):
                return DeclarationStringRow(Text(left + item) for item in right)
            if isinstance(left, str) and isinstance(right, str) and (
                    isinstance(left, Text) or isinstance(right, Text)):
                return pairwise("add", left, right)
            fail(node, "declaration", "expected scalar or row string concatenation")
        if isinstance(node, (a.Cell_Expression, a.Matrix_Expression)):
            rows = []
            for row in node.n_content.l_items:
                if not row.l_items:
                    continue
                values = []
                for item in row.l_items:
                    if isinstance(item, a.Selection):
                        record = self.expression(source, scope, item.n_prefix)
                        key = str(item.n_field)
                        if isinstance(record, DeclarationEmptyStruct):
                            if key not in record.fields:
                                fail(item, "declaration", f"unresolved field {key}")
                            continue
                        if type(record) is list and record and all(isinstance(entry, dict) for entry in record):
                            if any(key not in entry for entry in record):
                                fail(item, "declaration", f"unresolved field {key}")
                            values.extend(entry[key] for entry in record)
                            continue
                        if isinstance(record, dict) and key in record:
                            value = record[key]
                        else:
                            value = self.expression(source, scope, item)
                    else:
                        value = self.expression(source, scope, item)
                    if isinstance(node, a.Matrix_Expression) and isinstance(value, DeclarationStringRow):
                        values.extend(value)
                    else:
                        values.append(value)
                rows.append(values)
            if isinstance(node, a.Matrix_Expression) and any(
                    isinstance(value, DeclarationCell) for row in rows for value in row):
                if all(len(row) == 1 and isinstance(row[0], DeclarationCell) and row[0].is_row for row in rows) and len(rows) > 1:
                    if len({len(row[0]) for row in rows}) != 1:
                        fail(node, "declaration", "cell rows must have the same width")
                    return DeclarationCell([list(row[0]) for row in rows], is_row=False)
                if len(rows) != 1 or not all(isinstance(value, DeclarationCell) and value.is_row
                                             for value in rows[0]):
                    fail(node, "declaration", "only horizontal concatenation of cell rows is supported")
                return DeclarationCell(item for value in rows[0] for item in value)
            if len(rows) <= 1:
                values = rows[0] if rows else []
            elif all(len(row) == 1 for row in rows) and (
                    isinstance(node, a.Cell_Expression) or not all(type(row[0]) is bool for row in rows)):
                values = [row[0] for row in rows]
            else:
                values = rows
            if isinstance(node, a.Cell_Expression):
                return DeclarationCell(values, is_row=len(rows) <= 1)
            if len(rows) == 1 and all(isinstance(value, Text) for value in values):
                return values[0] if len(values) == 1 else DeclarationStringRow(values)
            return values
        if isinstance(node, a.Lambda_Function):
            parameters = tuple(map(str, node.l_parameters))
            if not all(name.isidentifier() for name in parameters) or len(set(parameters)) != len(parameters):
                fail(node, "declaration", "anonymous helpers require distinct named parameters")
            return DeclarationLambda(source, parameters, node.n_body, scope.copy())
        if isinstance(node, a.Function_Pointer):
            symbol = str(node.n_name)
            target = self.resolve(symbol, source, node)
            if target is None:
                fail(node, "declaration", f"unresolved MATLAB function handle @{symbol}",
                     code="unresolved-function-handle", symbol=symbol)
            return {"symbol": symbol, "file": target.relative_to(self.root).as_posix(),
                    "kind": "scopedfunction" if target == source and "." not in symbol else "simple"}
        if isinstance(node, a.Reference):
            symbol = str(node.n_ident)
            require_unique_named_options(node.l_args, "declaration")
            args, options = [], {}
            for arg in node.l_args:
                if isinstance(arg, a.Name_Value_Pair):
                    key = str(arg.n_name)
                    options[key] = self.expression(source, scope, arg.n_value)
                elif isinstance(arg, a.Cell_Reference):
                    args.extend(self.arguments(source, scope, (arg,)))
                else:
                    args.append(self.expression(source, scope, arg))
            local_field = (isinstance(node.n_ident, (a.Selection, a.Dynamic_Selection))
                           and isinstance(node.n_ident.n_prefix, a.Identifier)
                           and str(node.n_ident.n_prefix) in scope)
            if requested > 1:
                if options or not all(part.isidentifier() for part in symbol.split(".")) or symbol in scope or local_field:
                    fail(node, "declaration", "multiple outputs require a static positional declaration helper")
                target = self.resolve(symbol, source, node)
                if target is None:
                    fail(node, "declaration", f"unresolved multi-output declaration helper {symbol}")
                return self.function(target, symbol.rsplit(".", 1)[-1], args, requested=requested)
            if (isinstance(node.n_ident, a.Selection) and str(node.n_ident.n_field) in ("page", "initialPage")
                    and (isinstance(node.n_ident.n_prefix, a.Reference)
                         or isinstance(node.n_ident.n_prefix, a.Identifier)
                         and str(node.n_ident.n_prefix) in scope)):
                return self.workspace_method(source, scope, node, args, options)
            if symbol in scope or local_field:
                helper = self.expression(source, scope, node.n_ident)
                if isinstance(helper, DeclarationLambda) and not options and len(args) == len(helper.parameters):
                    bindings = dict(zip(helper.parameters, args, strict=True))
                    return self.expression(helper.source, helper.captures | bindings, helper.expression)
                if isinstance(helper, list) and not options and len(args) == 1:
                    if (isinstance(helper, DeclarationCell) and not helper.is_row
                            or not isinstance(helper, DeclarationCell) and any(
                                isinstance(item, list) for item in helper)):
                        fail(node, "declaration", f"only scalar indexing of declaration rows is supported: {symbol}")
                    item = helper[self.row_index(node, args[0], helper, symbol)]
                    return DeclarationCell([item]) if isinstance(helper, DeclarationCell) else item
                fail(node, "declaration", f"unsupported local call {symbol}")
            if symbol in DECLARATION_FACADES:
                self.facade_calls.setdefault(symbol, node)
                evaluator = self if self.root == SDK_ROOT else DeclarationEvaluator(SDK_ROOT, self.parsed_sources)
                target = resolve_source(symbol, (SDK_ROOT,))
                if target is None:
                    fail(node, "declaration", f"missing SDK declaration facade {symbol}")
                pairs = list(args)
                for name, value in options.items():
                    pairs.extend((name, value))
                result = evaluator.function(target, symbol.rsplit(".", 1)[-1], pairs)
                self.sdk_files.update(evaluator.files)
                return result
            if (symbol == "repmat" and not options and len(args) == 3 and isinstance(args[0], Text)
                    and args[1] == 1 and type(args[2]) in (int, float) and 0 <= args[2] == int(args[2])):
                return DeclarationStringRow([args[0]] * int(args[2]))
            if symbol == "inputParser" and not args and not options:
                return InputParser()
            if symbol in ("logical", "islogical", "isnumeric", "isscalar") and len(args) == 1 and not options:
                value = args[0]
                scalar = type(value) in (bool, int, float)
                if symbol == "logical":
                    if not scalar:
                        fail(node, "declaration", "logical requires a real or logical scalar")
                    return bool(value)
                return {"islogical": type(value) is bool, "isnumeric": type(value) in (int, float),
                        "isscalar": scalar or isinstance(value, Text)}[symbol]
            if symbol == "labkit.contract.requirements":
                if options or len(args) % 2 or not all(isinstance(arg, str) for arg in args):
                    fail(node, "declaration", "requirements need text name/version pairs")
                result = DeclarationRequirements(node)
                for name, version_range in zip(args[::2], args[1::2], strict=True):
                    name = name.strip().lower().removeprefix("labkit.")
                    if not re.fullmatch(r"[a-z0-9_]+", name) or not version_range.strip():
                        fail(node, "declaration", "invalid facade name or empty version range")
                    if name in result:
                        fail(node, "declaration", f"duplicate facade requirement: {name}")
                    result[name] = version_range.strip()
                return result
            if symbol == "labkit.contract.versionInfo" and not options and len(args) == 5:
                return {"facade": args[0], "current": args[1], "compatible": args[2]}
            if symbol in ("labkit.app.Definition", "labkit.app.interaction.rectangle",
                          "labkit.app.interaction.scaleReference", "labkit.app.interaction.interval",
                          "labkit.app.interaction.anchorPath", "labkit.app.interaction.pairedAnchors",
                          "labkit.app.interaction.pointSlots", "labkit.app.interaction.regionSelection") or (
                    symbol.startswith("labkit.app.layout.") and symbol.rsplit(".", 1)[-1] in LAYOUT_CONSTRUCTORS):
                return {"constructor": symbol, "arguments": args,
                        "options": DeclarationOptions(options, node.loc())}
            target = self.resolve(symbol, source, node)
            if target is not None and not options:
                factory = self.nested_factory(target, symbol, args)
                if factory is not None:
                    return factory
                return self.function(target, symbol.rsplit(".", 1)[-1], args)
            if symbol in ("NaN", "nan") and not options:
                try:
                    return nan_array(*args)
                except (ValueError, Unsupported) as error:
                    fail(node, "declaration", str(error))
            if symbol in ("true", "false") and not options:
                if not args:
                    return symbol == "true"
                if (len(args) == 2 and type(args[0]) in (int, float) and args[0] == 1
                        and type(args[1]) in (int, float) and isfinite(args[1]) and 0 <= args[1] == int(args[1])):
                    return [symbol == "true"] * int(args[1])
                fail(node, "declaration", f"{symbol} requires scalar or row dimensions")
            if symbol == "reshape" and not options and len(args) == 3 and args[1] == 1:
                value, _, columns = args
                if isinstance(value, Text):
                    value = DeclarationStringRow([value])
                if not isinstance(value, DeclarationCell) and isinstance(value, list):
                    is_string = isinstance(value, DeclarationStringRow)
                    try:
                        data = np.asarray(value, dtype=str if is_string else None)
                        if data.dtype.kind not in ("U" if is_string else "biuf"):
                            raise Unsupported("reshape requires a real, logical or string array")
                        result = reshape(data, 1, np.array([]) if columns == [] else columns)
                    except (ValueError, Unsupported) as error:
                        fail(node, "declaration", str(error))
                    row = result[0].tolist()
                    return DeclarationStringRow(map(Text, row)) if is_string else row
                fail(node, "declaration", "reshape requires a real, logical or string array")
            if symbol == "struct" and not options and len(args) % 2 == 0:
                fields, values = args[::2], args[1::2]
                if not all(isinstance(key, str) for key in fields):
                    fail(node, "declaration", "struct requires text keys")
                cells = [value for value in values if isinstance(value, DeclarationCell)]
                if cells:
                    if all(not value for value in cells):
                        return DeclarationEmptyStruct(fields)
                    fail(node, "declaration", "nonempty struct cell expansion is unsupported")
                return DeclarationStruct(zip(fields, values, strict=True))
            if symbol in ("hex2dec", "char", "string") and not options and len(args) == 1:
                value = args[0]
                if symbol == "string" and isinstance(value, DeclarationStringRow):
                    return value
                if symbol == "string" and isinstance(value, DeclarationCell):
                    if not value.is_row or not all(isinstance(item, str) for item in value):
                        fail(node, "declaration", "string requires a cell row of scalar text")
                    return DeclarationStringRow(Text(item) for item in value)
                if symbol == "string" and isinstance(value, list) and all(type(item) in (int, float, bool) for item in value):
                    return DeclarationStringRow(Text(string_array(item)) for item in value)
                operation = {"hex2dec": hex2dec, "char": char, "string": string_array}[symbol]
                try:
                    converted = operation(value)
                except (ValueError, Unsupported) as error:
                    fail(node, "declaration", str(error))
                return Text(converted) if symbol == "string" else converted
            fail(node, "declaration", f"unsupported declaration call {symbol}")
        fail(node, "declaration", f"unsupported expression {type(node).__name__}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(evaluate_declaration(args.source_root), sort_keys=True, indent=2))
    except TranslationError as error:
        parser.error(str(error))
