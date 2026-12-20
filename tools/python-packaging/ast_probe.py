"""Parse trusted MATLAB sources using MISS_HIT without running the emitter."""
from hashlib import sha256
from math import isfinite
from pathlib import Path
import sys

from miss_hit_core import config, errors, m_ast, m_lexer, m_parser


from build_diagnostics import TranslationError, fail, source_error


def require_unique_named_options(arguments, phase):
    """Reject repeated Name=Value options at the original source argument."""
    seen = set()
    for arg in arguments:
        if isinstance(arg, m_ast.Name_Value_Pair):
            key = str(arg.n_name)
            if key in seen:
                fail(arg, phase, f"duplicate Name=Value option {key}", code="duplicate-named-option", symbol=key)
            seen.add(key)


def literal_number(node, phase, *, allow_complex=False):
    token = str(node)
    imaginary = token.endswith(("i", "j"))
    if imaginary and not allow_complex:
        fail(node, phase, f"unsupported numeric literal {token}")
    try:
        value = float(token[:-1] if imaginary else token)
    except ValueError:
        fail(node, phase, f"unsupported numeric literal {token}")
    if not isfinite(value):
        fail(node, phase, f"numeric literal {token} exceeds the finite range")
    if token.isdecimal():
        return int(token)
    return complex(0, value) if imaginary else value


def literal_text(node):
    quote = '"' if isinstance(node, m_ast.String_Literal) else "'"
    return node.t_string.value.replace(quote * 2, quote)


def parse(path, source=None):
    handler = errors.Message_Handler("debug")
    handler.register_file(str(path))
    if source is None:
        source = path.read_text(encoding="utf-8")
    try:
        lexer = m_lexer.MATLAB_Lexer(handler, source, str(path))
        return m_parser.MATLAB_Parser(handler, lexer, config.Config()).parse_file()
    except errors.Error as error:
        raise source_error(error.location, "parse", error.message) from error


def parse_functions(path, source=None):
    tree = parse(path, source)
    functions = {str(node.n_sig.n_name): node for node in getattr(tree, "l_functions", ())}
    cls = getattr(tree, "n_classdef", None)
    if (cls is not None and str(cls.n_name) == path.stem and not cls.l_super and not cls.l_attr
            and not cls.l_properties and not cls.l_events and not cls.l_enumerations):
        for block in cls.l_methods:
            if [(str(attr.n_name), attr.n_value) for attr in block.l_attr] != [("Static", None)]:
                continue
            for node in block.l_items:
                if isinstance(node, m_ast.Function_Definition):
                    name = str(node.n_sig.n_name)
                    if name in functions:
                        fail(node, "link", f"Ambiguous method or file-local function {name}")
                    functions[name] = node
    return functions


def static_method(node):
    return isinstance(getattr(node, "n_parent", None), m_ast.Special_Block)


class ParsedSources:
    """Retain the parsed source and its exact byte hash for a single build."""

    def __init__(self):
        self._files = {}

    def _load(self, path):
        if path not in self._files:
            resolved = path.resolve()
            if resolved not in self._files:
                raw = resolved.read_bytes()
                source = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
                self._files[resolved] = (parse_functions(resolved, source), sha256(raw).hexdigest())
            self._files[path] = self._files[resolved]
        return self._files[path]

    def retain_under(self, root):
        """Release App-local syntax trees between independent preflight checks."""
        self._files = {path: entry for path, entry in self._files.items() if path.is_relative_to(root)}

    def functions(self, path):
        return self._load(path)[0]

    def digest(self, path):
        return self._load(path)[1]


class Inventory(m_ast.AST_Visitor):
    def __init__(self):
        self.counts = {}

    def visit(self, node, parent, relation):
        name = type(node).__name__
        self.counts[name] = self.counts.get(name, 0) + 1

    def visit_end(self, node, parent, relation):
        pass


if __name__ == "__main__":
    for file in sys.argv[1:]:
        path = Path(file)
        tree = parse(path)
        inventory = Inventory()
        tree.visit(None, inventory, "root")
        print(path.name, "PARSED", inventory.counts)
