"""Parse trusted MATLAB sources using MISS_HIT without running the emitter."""
from pathlib import Path
import sys

from miss_hit_core import config, errors, m_ast, m_lexer, m_parser


def parse(path):
    handler = errors.Message_Handler("debug")
    handler.register_file(str(path))
    lexer = m_lexer.MATLAB_Lexer(handler, path.read_text(), str(path))
    return m_parser.MATLAB_Parser(handler, lexer, config.Config()).parse_file()


def parse_functions(path):
    return {str(node.n_sig.n_name): node for node in getattr(parse(path), "l_functions", ())}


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
