"""Validate App facade requirements against the checkout's MATLAB metadata."""
from pathlib import Path
import re

from ast_probe import TranslationError, fail

SDK_ROOT = Path(__file__).resolve().parents[2]

VERSION = r"[0-9]+(?:\.[0-9]+){0,2}"


def require_facade(node, symbol, required, phase):
    """Check an App-owned call to a versioned public LabKit facade."""
    if not symbol.startswith("labkit."):
        return
    parts = symbol.split(".")
    if len(parts) < 3 or parts[1] in ("app", "contract") or parts[1] in required:
        return
    if (SDK_ROOT / "+labkit" / f"+{parts[1]}" / "version.m").is_file():
        fail(node, phase, f"undeclared LabKit facade {parts[1]!r} for call {symbol}",
             code="undeclared-facade", symbol=symbol)


def version_tuple(text):
    if not isinstance(text, str) or not re.fullmatch(VERSION, text):
        raise TranslationError(f"Invalid facade version: {text!r}")
    parts = tuple(map(int, text.split(".")))
    return parts + (0,) * (3 - len(parts))


def bounds(text):
    if not isinstance(text, str) or not text.strip():
        raise TranslationError("Expected a nonempty facade version range")
    lower = ((0, 0, 0), False)
    upper = ((float("inf"),), True)
    for token in text.split():
        constraint = re.fullmatch(rf"(>=|<=|==|>|<|=)({VERSION})", token)
        if constraint is None:
            raise TranslationError(f"Invalid facade version constraint: {token!r}")
        operator, value = constraint.groups()
        version = version_tuple(value)
        if operator in (">", ">=", "=", "=="):
            lower = max(lower, (version, operator == ">"))
        if operator in ("<", "<=", "=", "=="):
            upper = min(upper, (version, operator != "<"))
    return lower, upper


def check_facade_requirements(requirements, node, parsed_sources, source_files):
    from declaration_source import DeclarationEvaluator

    if not isinstance(requirements, dict):
        fail(node, "requirements", "invalid LabKit Requirements", code="invalid-requirements")
    evaluator = DeclarationEvaluator(SDK_ROOT, parsed_sources)
    for name, required in requirements.items():
        symbol = f"labkit.{name}"
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9_]+", name):
            fail(node, "requirements", f"invalid facade requirement: {name!r}",
                 code="invalid-facade", symbol=symbol)
        source = SDK_ROOT / "+labkit" / f"+{name}" / "version.m"
        if not source.is_file():
            fail(node, "requirements", f"unknown LabKit facade {name!r}",
                 code="unknown-facade", symbol=symbol)
        try:
            lower, upper = bounds(required)
        except TranslationError as error:
            fail(node, "requirements", str(error), code="invalid-facade-range", symbol=symbol)

        info = evaluator.function(source, "version")
        version_node = evaluator.functions(source)["version"]
        try:
            if not isinstance(info, dict) or info.get("facade") != name:
                raise TranslationError("mismatched facade version metadata")
            current = version_tuple(info.get("current"))
            advertised = info.get("compatible")
            if isinstance(advertised, str):
                advertised = [advertised]
            if not isinstance(advertised, list) or not advertised:
                raise TranslationError("missing advertised facade ranges")
            overlaps = False
            for item in advertised:
                offered_lower, offered_upper = bounds(item)
                start, excluded = max(lower, offered_lower)
                stop, included = min(upper, offered_upper)
                overlaps |= start < stop or (start == stop and not excluded and included)
        except TranslationError as error:
            fail(version_node, "requirements", str(error), code="invalid-facade-metadata", symbol=symbol)
        if lower > (current, False) or upper < (current, True) or not overlaps:
            fail(node, "requirements",
                 f"{symbol} current {info['current']} does not satisfy {required!r} "
                 f"with advertised ranges {advertised!r}",
                 code="incompatible-facade", symbol=symbol)
    source_files.update(evaluator.files)
