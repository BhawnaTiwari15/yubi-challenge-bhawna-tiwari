"""Typed errors: callers can distinguish bad input from numerical failure."""


class BondEngineError(Exception):
    """Base class for all engine errors."""


class ValidationError(BondEngineError):
    """Input violates a contract (bad term sheet, settlement outside bond life, etc.)."""


class NoSolutionError(BondEngineError):
    """Yield solver cannot find a root for the given price."""
