"""MATLAB package, private-folder, and owning-root source resolution."""
from os import listdir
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


def require_portable_spelling(root, relative, symbol):
    """Reject a lookup that would resolve differently on another filesystem."""
    directory = root
    for component in relative.parts:
        folded = component.casefold()
        matches = sorted(name for name in listdir(directory) if name.casefold() == folded)
        if len(matches) > 1:
            raise SourceResolutionError(
                f"MATLAB symbol {symbol} has case-colliding source names: {matches}",
                code="ambiguous-source-case", symbol=symbol)
        if not matches:
            raise SourceResolutionError(f"MATLAB symbol {symbol} changed during source lookup",
                                        code="source-changed", symbol=symbol)
        if matches[0] != component:
            raise SourceResolutionError(
                f"MATLAB symbol {symbol} requires the exact source path spelling {matches[0]!r} "
                f"instead of {component!r}", code="source-case-mismatch", symbol=symbol)
        directory /= component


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
            require_portable_spelling(root, relative, symbol)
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
    owning_folder = private.parent
    require_portable_spelling(owning_folder, candidate.relative_to(owning_folder), name)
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
