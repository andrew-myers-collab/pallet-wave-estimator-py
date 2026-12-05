"""Cube-only pallet estimate and the CSV helpers."""
import math

from .jsnum import RangeError, fmt, jsround, num, to_number, total

COLUMNS = ["order", "item", "qty", "length_cm", "width_cm", "height_cm", "weight_kg"]
RESULT_COLUMNS = ["order", "cases", "cube_pallets", "layer_pallets", "unplaced"]
INVALID_MESSAGE = "Line {} skipped: needs order, quantity > 0, positive dimensions, weight >= 0."


def parse_csv(text):
    """Split CSV text into rows of fields. Handles quotes, CRLF, and blank rows."""
    rows, row, field, in_quotes = [], [], "", False
    src = (text or "").removeprefix("﻿")
    i = 0
    while i < len(src):
        c = src[i]
        nxt = src[i + 1] if i + 1 < len(src) else ""
        if in_quotes:
            if c == '"' and nxt == '"':
                field += '"'
                i += 1
            elif c == '"':
                in_quotes = False
            else:
                field += c
        elif c == '"':
            in_quotes = True
        elif c == ",":
            row.append(field)
            field = ""
        elif c in "\r\n":
            if c == "\r" and nxt == "\n":
                i += 1
            row.append(field)
            field = ""
            if any(f.strip() for f in row):
                rows.append(row)
            row = []
        else:
            field += c
        i += 1
    row.append(field)
    if any(f.strip() for f in row):
        rows.append(row)
    return rows


def lines_from_csv(text):
    """Turn CSV text into line dicts. The header row is optional."""
    rows = parse_csv(text)
    if rows and _is_nan(to_number(rows[0][2] if len(rows[0]) > 2 else None)):
        rows.pop(0)
    keys = ["order", "item", "qty", "length", "width", "height", "weight"]
    return [{k: (r[n].strip() if n < len(r) else "") for n, k in enumerate(keys)} for r in rows]


def _is_nan(x):
    return math.isnan(x)


def csv_field(v):
    s = "" if v is None else fmt(v) if not isinstance(v, str) else v
    if any(ch in s for ch in '",\r\n'):
        return '"' + s.replace('"', '""') + '"'
    return s


def lines_to_csv(lines):
    out = [",".join(COLUMNS)]
    for l in lines:
        out.append(",".join(csv_field(l.get(k)) for k in ("order", "item", "qty", "length", "width", "height", "weight")))
    return "\n".join(out) + "\n"


def line_values(l):
    """Return (order, qty, L, W, H, weight) and whether the line is valid."""
    qty, length, width, height, wt = (num(l.get(k)) for k in ("qty", "length", "width", "height", "weight"))
    order_id = str(l.get("order") or "").strip()
    nums = [qty, length, width, height, wt]
    ok = bool(order_id) and all(math.isfinite(x) for x in nums) and qty > 0 and length > 0 and width > 0 and height > 0 and wt >= 0
    return order_id, qty, length, width, height, wt, ok


def estimate(lines, opts):
    """Estimate pallets per order. Orders do not share pallets.

    pallets = max(ceil(volume / usable volume), ceil(weight / max weight)), at least 1.
    opts: {"usableVolumeCm3": number, "maxWeightKg": number}
    """
    usable = to_number(opts.get("usableVolumeCm3"))
    max_wt = to_number(opts.get("maxWeightKg"))
    if not usable > 0:
        raise RangeError("Usable pallet volume must be greater than 0.")
    if not max_wt > 0:
        raise RangeError("Maximum pallet weight must be greater than 0.")
    warnings = []
    orders = {}
    skipped = 0
    for n, l in enumerate(lines, start=1):
        order_id, qty, length, width, height, wt, ok = line_values(l)
        item = str(l.get("item") or "").strip() or "line " + str(n)
        label = order_id + " / " + item
        if not ok:
            skipped += 1
            warnings.append({"type": "invalid", "line": n, "message": INVALID_MESSAGE.format(n)})
            continue
        case_vol = length * width * height
        if case_vol > usable:
            warnings.append({"type": "oversize-volume", "line": n, "label": label, "caseVolumeCm3": jsround(case_vol, 0),
                             "message": label + ": one case (" + fmt(jsround(case_vol, 0)) + " cm3) is larger than the usable pallet volume."})
        if wt > max_wt:
            warnings.append({"type": "oversize-weight", "line": n, "label": label, "caseWeightKg": wt,
                             "message": label + ": one case (" + fmt(wt) + " kg) is heavier than the pallet maximum."})
        o = orders.setdefault(order_id, {"order": order_id, "lines": 0, "cases": 0, "volumeCm3": 0, "weightKg": 0})
        o["lines"] += 1
        o["cases"] += qty
        o["volumeCm3"] += case_vol * qty
        o["weightKg"] += wt * qty

    rows = []
    for o in orders.values():
        by_vol = math.ceil(o["volumeCm3"] / usable - 1e-9)
        by_wt = math.ceil(o["weightKg"] / max_wt - 1e-9)
        pallets = max(by_vol, by_wt, 1)
        rows.append({
            "order": o["order"], "lines": o["lines"], "cases": o["cases"],
            "volumeCm3": jsround(o["volumeCm3"], 2), "weightKg": jsround(o["weightKg"], 3),
            "pallets": pallets, "limit": "weight" if by_wt > by_vol else "volume",
            "volumeFillPct": jsround(o["volumeCm3"] / (pallets * usable) * 100, 1),
            "weightFillPct": jsround(o["weightKg"] / (pallets * max_wt) * 100, 1),
        })

    # The totals add the rounded row values, as the original does.
    t_orders = len(rows)
    t_cases = total(r["cases"] for r in rows)
    t_pallets = total(r["pallets"] for r in rows)
    t_vol = total(r["volumeCm3"] for r in rows)
    t_wt = total(r["weightKg"] for r in rows)
    totals = {
        "orders": t_orders, "cases": t_cases, "pallets": t_pallets,
        "volumeCm3": jsround(t_vol, 2), "weightKg": jsround(t_wt, 3),
        "volumeFillPct": jsround(t_vol / (t_pallets * usable) * 100, 1) if t_pallets else 0,
        "weightFillPct": jsround(t_wt / (t_pallets * max_wt) * 100, 1) if t_pallets else 0,
        # Lower bound if all orders could share pallets.
        "pooledPallets": max(math.ceil(t_vol / usable - 1e-9), math.ceil(t_wt / max_wt - 1e-9), 1) if t_orders else 0,
        "skippedLines": skipped,
    }
    return {"orders": rows, "totals": totals, "warnings": warnings}


def suggest_fill(stack_result):
    """Achieved fill of a layer-model result, rounded to 2 decimals. None with no pallets."""
    pallets = stack_result and stack_result.get("pallets")
    lim = stack_result and stack_result.get("limits")
    if not pallets or not lim:
        return None
    vol = 0
    for p in pallets:
        vol += total(l["volumeCm3"] for l in p["layers"])
    return jsround(vol / (len(pallets) * lim["palletLengthCm"] * lim["palletWidthCm"] * lim["maxHeightCm"]), 2)


def results_to_csv(cube, stack):
    """One row per order of the layer-model result. A missing cube order counts as 0."""
    cube_by = {o["order"]: o for o in (cube or {}).get("orders", [])}
    out = [",".join(RESULT_COLUMNS)]
    for o in stack["orders"]:
        c = cube_by.get(o["order"])
        out.append(",".join(csv_field(v) for v in (o["order"], o["cases"], c["pallets"] if c else 0, o["pallets"], o["unplacedCases"])))
    return "\n".join(out) + "\n"
