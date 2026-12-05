"""Unit conversion between metric and imperial. The calculation modules use metric only."""
import math

from .jsnum import RangeError, fmt, jsround, to_number

CM_PER_IN = 2.54
KG_PER_LB = 0.45359237
CM3_PER_FT3 = 28316.846592

SYSTEMS = ["metric", "imperial"]
# Metric value = input value x factor.
FACTOR = {
    "metric": {"length": 1, "weight": 1, "volume": 1, "ratio": 1},
    "imperial": {"length": CM_PER_IN, "weight": KG_PER_LB, "volume": CM3_PER_FT3, "ratio": 1},
}
# Which kind of unit each setting uses.
SETTING_KINDS = {
    "vol": "volume", "fill": "ratio", "wt": "weight",
    "palletL": "length", "palletW": "length", "maxH": "length",
    "truckL": "length", "truckW": "length", "truckPayload": "weight", "palletTare": "weight",
    "truckH": "length",  # blank = no pallet stacking in the truck
}
LINE_KINDS = {"length": "length", "width": "length", "height": "length", "weight": "weight"}

DEFAULTS = {
    "metric": {"vol": "", "fill": "0.85", "wt": "1000", "palletL": "120", "palletW": "100", "maxH": "150",
               "truckL": "1615", "truckW": "259", "truckPayload": "20000", "palletTare": "20", "truckH": ""},
    "imperial": {"vol": "", "fill": "0.85", "wt": "2200", "palletL": "48", "palletW": "40", "maxH": "60",
                 "truckL": "636", "truckW": "102", "truckPayload": "44000", "palletTare": "45", "truckH": ""},
}


def _check(system):
    if system not in SYSTEMS:
        raise RangeError("Unknown unit system: " + str(system))


def to_metric(n, kind, system):
    _check(system)
    return n * FACTOR[system][kind]


def from_metric(n, kind, system):
    _check(system)
    return n / FACTOR[system][kind]


def convert_text(text, kind, src, dst):
    """Convert one text value. Blank or non-numeric text stays as it is."""
    s = "" if text is None else str(text).strip()
    if s == "" or src == dst:
        return "" if text is None else str(text)
    n = to_number(s)
    if not math.isfinite(n):
        return str(text)
    return fmt(jsround(from_metric(to_metric(n, kind, src), kind, dst), 3))


def default_settings(system):
    _check(system)
    return dict(DEFAULTS[system])


def derived_volume_cm3(m):
    """Usable volume = footprint x stack height x fill factor. NaN when an input is missing."""
    v = m["palletL"] * m["palletW"] * m["maxH"] * m["fill"]
    return v if v > 0 and math.isfinite(v) else math.nan


def settings_to_metric(settings, system):
    """Settings as numbers in metric. Blank or bad text gives NaN. A blank volume is derived."""
    _check(system)
    out = {}
    for k, kind in SETTING_KINDS.items():
        s = "" if settings.get(k) is None else str(settings[k]).strip()
        out[k] = math.nan if s == "" else to_metric(to_number(s), kind, system)
    if not math.isfinite(out["vol"]):
        out["vol"] = derived_volume_cm3(out)
    return out


def lines_to_metric(lines, system):
    """Full-precision metric copy of the lines. Bad text stays bad."""
    _check(system)
    if system == "metric":
        return [dict(l) for l in lines]
    result = []
    for l in lines:
        o = dict(l)
        for k, kind in LINE_KINDS.items():
            s = "" if l.get(k) is None else str(l[k]).strip()
            n = to_number(s)
            if s != "" and math.isfinite(n):
                o[k] = fmt(to_metric(n, kind, system))
        result.append(o)
    return result
