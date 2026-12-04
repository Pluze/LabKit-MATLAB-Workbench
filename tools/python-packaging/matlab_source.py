"""MATLAB package, private-folder, and owning-root source resolution."""
from pathlib import Path
import re

from build_diagnostics import TranslationError


APP_ENTRYPOINT = re.compile(r"labkit_[A-Za-z0-9_]+_app\.m")


class SourceResolutionError(TranslationError):
    """A source lookup failed before an AST caller location was known."""


def qualified_parts(symbol):
    parts = symbol.split(".")
    if not all(part.isascii() and part.isidentifier() for part in parts):
        raise SourceResolutionError(f"Invalid qualified MATLAB symbol: {symbol!r}",
                                    code="invalid-source-symbol", symbol=symbol)
    return parts


def resolve_source(symbol, roots):
    parts = qualified_parts(symbol)
    relative = Path(*("+" + part for part in parts[:-1]), parts[-1] + ".m")
    matches = set()
    for root in roots:
        path = root / relative
        if path.is_file():
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                raise SourceResolutionError(f"MATLAB symbol {symbol} resolves outside its declared root",
                                            code="source-outside-root", symbol=symbol)
            matches.add(resolved)
    if len(matches) > 1:
        raise SourceResolutionError(f"Ambiguous MATLAB symbol {symbol}: {sorted(map(str, matches))}",
                                    code="ambiguous-source-symbol", symbol=symbol)
    return next(iter(matches), None)


def resolve_private_source(symbol, caller):
    name, = qualified_parts(symbol)
    parent = caller.parent
    private = parent if parent.name == "private" else parent / "private"
    candidate = private / (name + ".m")
    if not candidate.is_file():
        return None
    resolved = candidate.resolve()
    if resolved.parent != private:
        raise SourceResolutionError(f"MATLAB private symbol {name} resolves outside its owning folder",
                                    code="source-outside-root", symbol=name)
    return resolved


def source_owner(source, roots):
    parents = [root for root in roots if source.is_relative_to(root)]
    if not parents or not source.is_file() or source.suffix != ".m":
        raise TranslationError(f"Declared source outside the configured roots: {source}")
    relative = source.relative_to(max(parents, key=lambda root: len(root.parts)))
    qualifiers = [part[1:] for part in relative.parts[:-1] if part.startswith("+")]
    if relative.parent.name == "private":
        qualifiers.append("private")
    return ".".join([*qualifiers, source.stem])
