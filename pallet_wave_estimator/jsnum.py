"""Number helpers that match the number rules of the original (JavaScript).

Python rounds halves to even and prints 5.0 for 5. The original rounds halves up
and prints 5. These helpers keep the reports equal to the original.
"""
import math
import re

_DECIMAL = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?")


class RangeError(ValueError):
    """A limit or an option has a value that cannot work."""


def to_number(v):
    """Convert like Number(v). Text that is not a number gives NaN. None gives NaN."""
    if v is None:
        return math.nan
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s == "":
        return 0.0
    if _DECIMAL.fullmatch(s):
        return float(s)
    if s in ("Infinity", "+Infinity"):
        return math.inf
    if s == "-Infinity":
        return -math.inf
    return math.nan


def num(v):
    """Like the num() of the original: blank or None gives NaN."""
    if v == "" or v is None:
        return math.nan
    return to_number(v)


def jsround(x, digits):
    """Round half up, like Math.round(x * 10**d) / 10**d."""
    scale = 10 ** digits
    return math.floor(x * scale + 0.5) / scale


def floor_eps(x, eps=1e-9):
    """Floor with a small tolerance for float noise."""
    return math.floor(x + eps)


def total(values):
    """Add in order. Python sum() on floats uses compensated addition, so avoid it."""
    t = 0
    for v in values:
        t += v
    return t


def fmt(v):
    """Text of a value as the original prints it."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        return repr(v)
    return str(v)
