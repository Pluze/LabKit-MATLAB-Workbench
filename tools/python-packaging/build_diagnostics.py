"""Structured diagnostics shared across Python build phases."""


class TranslationError(ValueError):
    """Source rejected by the Python build."""

    def __init__(self, message, *, phase=None, location=None, code=None, symbol=None):
        super().__init__(message)
        self.phase = phase
        self.location = location
        self.code = code
        self.symbol = symbol


def source_error(location, phase, reason, *, code=None, symbol=None):
    prefix = location.short_string()
    return TranslationError(f"{prefix}: {phase}: {reason}", phase=phase, location=prefix,
                            code=code, symbol=symbol)


def fail(node, phase, reason, *, code=None, symbol=None):
    raise source_error(node.loc(), phase, reason, code=code, symbol=symbol)
