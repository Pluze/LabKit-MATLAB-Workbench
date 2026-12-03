"""Parse trusted MATLAB sources using MISS_HIT without running the emitter."""
from hashlib import sha256
from pathlib import Path
import sys

from miss_hit_core import config, errors, m_ast, m_lexer, m_parser


def parse(path, source=None):
    handler = errors.Message_Handler("debug")
    handler.register_file(str(path))
    if source is None:
        source = path.read_text(encoding="utf-8")
    lexer = m_lexer.MATLAB_Lexer(handler, source, str(path))
    return m_parser.MATLAB_Parser(handler, lexer, config.Config()).parse_file()


def parse_functions(path, source=None):
    return {str(node.n_sig.n_name): node for node in getattr(parse(path, source), "l_functions", ())}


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
