"""Evaluate the side-effect-free declaration subset using the compiler's AST."""
import argparse
import json
from pathlib import Path

from miss_hit_core import m_ast as a

from ast_probe import parse_functions
from link_matlab import resolve_source
from translate_ast import TranslationError, fail

LAYOUT_CONSTRUCTORS = {
    "workbench", "workspace", "workspacePage", "tab", "section", "group",
    "fileList", "field", "slider", "plotArea", "button", "statusPanel", "dataTable",
}


class DeclarationString(str):
    """MATLAB string scalar, distinct from a character literal in expressions."""


class DeclarationCell(list):
    """Distinguish cell literals from ordinary declaration arrays."""


def evaluate_declaration(source_root, *, source_files=None):
    root = Path(source_root).resolve()
    entries = sorted(root.glob("labkit_*_app.m"))
    definitions = sorted(root.glob("+*/definition.m"))
    if len(entries) != 1 or len(definitions) != 1:
        raise TranslationError("An App root must have one entrypoint and one owning definition")
    evaluator = DeclarationEvaluator(root)
    symbol = definitions[0].parent.name[1:] + ".definition"
    source = resolve_source(symbol, (root,))
    app = evaluator.function(source, "definition")
    if not isinstance(app, dict) or app.get("constructor") != "labkit.app.Definition":
        raise TranslationError(f"{source}: declaration did not return a LabKit Definition")
    if app["arguments"]:
        raise TranslationError(f"{source}: Definition requires named options")
    if app["options"].get("Entrypoint") != entries[0].stem:
        raise TranslationError(f"{source}: declaration entrypoint does not match {entries[0].name}")
    if source_files is not None:
        source_files.update(evaluator.files)
    return app["options"]


class DeclarationEvaluator:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.active = set()

    def functions(self, source):
        if source not in self.files:
            self.files[source] = parse_functions(source)
        return self.files[source]

    def function(self, source, name, arguments=()):
        function = self.functions(source).get(name)
        if function is None:
            raise TranslationError(f"{source}: missing declaration helper {name}")
        params = function.n_sig.l_inputs
        outputs = function.n_sig.l_outputs
        if len(arguments) > len(params) or len(outputs) != 1 or function.l_nested:
            fail(function, "declaration", "expected one output and positional inputs")
        defaults = self.positional_defaults(function, params)
        if not function.l_validation and len(arguments) != len(params):
            fail(function, "declaration", "incorrect declaration input count")
        key = source, name
        if key in self.active:
            fail(function, "declaration", "recursive declaration helper")
        self.active.add(key)
        try:
            scope = dict(zip(map(str, params), arguments))
            for param in params[len(arguments):]:
                parameter = str(param)
                default = defaults.get(parameter)
                if default is None:
                    fail(param, "declaration", f"missing required input {parameter}")
                scope[parameter] = self.expression(source, scope, default)
            for node in function.n_body.l_statements:
                if not isinstance(node, a.Simple_Assignment_Statement) or not isinstance(node.n_lhs, a.Identifier):
                    fail(node, "declaration", "expected a local assignment")
                scope[str(node.n_lhs)] = self.expression(source, scope, node.n_rhs)
            if str(outputs[0]) not in scope:
                fail(function, "declaration", "unassigned output")
            return scope[str(outputs[0])]
        finally:
            self.active.remove(key)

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

    def expression(self, source, scope, node):
        if isinstance(node, (a.String_Literal, a.Char_Array_Literal)):
            value = node.t_string.value
            if isinstance(node, a.String_Literal):
                return DeclarationString(value.replace('""', '"'))
            return value.replace("''", "'")
        if isinstance(node, a.Number_Literal):
            token = str(node)
            return int(token) if token.isdecimal() else float(token)
        if isinstance(node, a.Identifier):
            name = str(node)
            if name in scope:
                return scope[name]
            if name in ("true", "false"):
                return name == "true"
            fail(node, "declaration", f"unresolved name {name}")
        if isinstance(node, a.Unary_Operation) and node.t_op.value in ("+", "-"):
            value = self.expression(source, scope, node.n_expr)
            if type(value) not in (int, float):
                fail(node, "declaration", "expected a signed numeric scalar")
            return -value if node.t_op.value == "-" else value
        if isinstance(node, a.Selection):
            record = self.expression(source, scope, node.n_prefix)
            key = str(node.n_field)
            if not isinstance(record, dict) or key not in record:
                fail(node, "declaration", f"unresolved field {key}")
            return record[key]
        if isinstance(node, a.Binary_Operation) and node.t_op.value == "+":
            left = self.expression(source, scope, node.n_lhs)
            right = self.expression(source, scope, node.n_rhs)
            if isinstance(left, str) and isinstance(right, str) and (
                    isinstance(left, DeclarationString) or isinstance(right, DeclarationString)):
                return DeclarationString(left + right)
            fail(node, "declaration", "expected scalar string concatenation")
        if isinstance(node, (a.Cell_Expression, a.Matrix_Expression)):
            rows = [[self.expression(source, scope, item) for item in row.l_items]
                    for row in node.n_content.l_items]
            if len(rows) <= 1:
                values = rows[0] if rows else []
            elif all(len(row) == 1 for row in rows):
                values = [row[0] for row in rows]
            else:
                values = rows
            return DeclarationCell(values) if isinstance(node, a.Cell_Expression) else values
        if isinstance(node, a.Function_Pointer):
            symbol = str(node.n_name)
            local = "." not in symbol and symbol in self.functions(source)
            target = source if local else resolve_source(symbol, (self.root,))
            if target is None:
                fail(node, "declaration", f"unresolved callback {symbol}")
            return {"symbol": symbol, "file": target.relative_to(self.root).as_posix(),
                    "kind": "scopedfunction" if local else "simple"}
        if isinstance(node, a.Reference):
            symbol = str(node.n_ident)
            args, options = [], {}
            for arg in node.l_args:
                if isinstance(arg, a.Name_Value_Pair):
                    key = str(arg.n_name)
                    if key in options:
                        fail(arg, "declaration", f"duplicate option {key}")
                    options[key] = self.expression(source, scope, arg.n_value)
                elif options:
                    fail(arg, "declaration", "positional argument after named options")
                else:
                    args.append(self.expression(source, scope, arg))
            if symbol == "labkit.contract.requirements":
                if options or len(args) % 2 or not all(isinstance(arg, str) for arg in args):
                    fail(node, "declaration", "requirements need text name/version pairs")
                return dict(zip(args[::2], args[1::2], strict=True))
            if symbol == "labkit.app.Definition" or (
                    symbol.startswith("labkit.app.layout.") and symbol.rsplit(".", 1)[-1] in LAYOUT_CONSTRUCTORS):
                return {"constructor": symbol, "arguments": args, "options": options}
            local = "." not in symbol and symbol in self.functions(source)
            target = source if local else resolve_source(symbol, (self.root,))
            if target is not None and not options:
                return self.function(target, symbol.rsplit(".", 1)[-1], args)
            if symbol == "struct" and not options and len(args) % 2 == 0:
                fields, values = args[::2], args[1::2]
                if not all(isinstance(key, str) for key in fields) or any(
                        isinstance(value, DeclarationCell) for value in values):
                    fail(node, "declaration", "struct requires text keys and non-cell scalar-record fields")
                return dict(zip(fields, values, strict=True))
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
