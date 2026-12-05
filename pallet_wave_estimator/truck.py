"""Truck load estimate. All values are metric.

Floor positions only, unless opts["truckHeightCm"] turns on two-level stacking.
"""
import math

from .jsnum import RangeError, floor_eps as fl, fmt, jsround, to_number, total

EPS = 1e-9


def floor_positions(truck_l, truck_w, pallet_l, pallet_w):
    """Floor positions: the better of the two ways to turn the pallet."""
    a = fl(truck_l / pallet_l) * fl(truck_w / pallet_w)
    b = fl(truck_l / pallet_w) * fl(truck_w / pallet_l)
    if b > a:
        return {"positions": b, "alongL": fl(truck_l / pallet_w), "alongW": fl(truck_w / pallet_l), "turned": True}
    return {"positions": a, "alongL": fl(truck_l / pallet_l), "alongW": fl(truck_w / pallet_w), "turned": False}


def _overweight(weight):
    return {"type": "overweight",
            "message": "One pallet (" + fmt(jsround(weight, 1)) + " kg with tare) is heavier than the truck payload. It gets its own truck."}


def estimate(pallets, truck, footprint, tare_kg=0, opts=None):
    """Estimate trucks for pallets.

    pallets: list of dicts with weightKg (cargo weight) and, for stacking, heightCm.
    truck: lengthCm, widthCm, payloadKg. footprint: lengthCm, widthCm.
    tare_kg: empty pallet weight added to each pallet.
    opts (optional): truckHeightCm, palletBaseCm, maxStackKg. Without truckHeightCm there is no stacking.
    """
    tare = to_number(tare_kg)
    tare = 0 if (math.isnan(tare) or tare == 0) else tare
    if tare < 0:
        raise RangeError("Pallet tare weight cannot be negative.")
    for v, name in ((truck.get("lengthCm"), "Truck length"), (truck.get("widthCm"), "Truck width"),
                    (truck.get("payloadKg"), "Truck payload"), (footprint.get("lengthCm"), "Pallet length"),
                    (footprint.get("widthCm"), "Pallet width")):
        if not to_number(v) > 0:
            raise RangeError(name + " must be greater than 0.")
    layout = floor_positions(to_number(truck["lengthCm"]), to_number(truck["widthCm"]),
                             to_number(footprint["lengthCm"]), to_number(footprint["widthCm"]))
    payload = to_number(truck["payloadKg"])
    warnings = []
    gross = [to_number(p["weightKg"]) + tare for p in pallets]
    cargo_kg = jsround(total(to_number(p["weightKg"]) for p in pallets), 3)
    tare_total = jsround(tare * len(pallets), 3)
    gross_kg = jsround(cargo_kg + tare_total, 3)

    base = {"positionsPerTruck": layout["positions"], "layout": layout, "pallets": len(pallets),
            "cargoKg": cargo_kg, "tareKg": tare_total, "grossKg": gross_kg, "payloadKg": payload, "warnings": warnings}
    if layout["positions"] < 1:
        warnings.append({"type": "no-fit", "message": "The pallet footprint does not fit on the truck floor."})
        return {**base, "trucks": 0, "lowerBound": 0, "limit": "positions", "perTruck": []}
    if opts and opts.get("truckHeightCm") is not None:
        return {**base, **_estimate_stacked(pallets, layout, payload, tare, gross_kg, opts, warnings)}

    # Place the heaviest pallets first. Each truck has a position count and a payload.
    bins = []
    for w in sorted(gross, reverse=True):
        if w > payload + EPS:
            warnings.append(_overweight(w))
        target = next((b for b in bins if b["count"] < layout["positions"] and b["weight"] + w <= payload + EPS), None)
        if target is None:
            target = {"count": 0, "weight": 0}
            bins.append(target)
        target["count"] += 1
        target["weight"] += w
    by_positions = math.ceil(len(pallets) / layout["positions"] - EPS)
    by_weight = math.ceil(gross_kg / payload - EPS)
    return {**base, "trucks": len(bins),
            "lowerBound": max(by_positions, by_weight, 1) if pallets else 0,
            "limit": "weight" if by_weight > by_positions else "positions",
            "perTruck": _per_truck(bins, layout, payload, "count", "count")}


def _per_truck(bins, layout, payload, fill_key, pallets_key):
    return [{"truck": i, "pallets": b[pallets_key], "weightKg": jsround(b["weight"], 3),
             "positionFillPct": jsround(b[fill_key] / layout["positions"] * 100, 1),
             "weightFillPct": jsround(b["weight"] / payload * 100, 1)} for i, b in enumerate(bins, start=1)]


def _estimate_stacked(pallets, layout, payload, tare, gross_kg, opts, warnings):
    """Two-level stacking. Pair pallets into columns, then place the columns first-fit."""
    height = to_number(opts["truckHeightCm"])
    if not height > 0:
        raise RangeError("Truck height must be greater than 0.")
    base_cm = 15 if opts.get("palletBaseCm") is None else to_number(opts["palletBaseCm"])
    if not base_cm >= 0:
        raise RangeError("Pallet base height cannot be negative.")
    max_stack = 500 if opts.get("maxStackKg") is None else to_number(opts["maxStackKg"])
    if not max_stack > 0:
        raise RangeError("Maximum stack weight must be greater than 0.")

    items = [{"h": to_number(p["heightCm"]) + base_cm, "g": to_number(p["weightKg"]) + tare, "used": False} for p in pallets]
    items.sort(key=lambda x: x["g"], reverse=True)  # stable: ties keep the input order
    columns = []
    for i, lower in enumerate(items):
        if lower["used"]:
            continue
        lower["used"] = True
        col = {"weight": lower["g"], "count": 1}
        for up in items[i + 1:]:
            if up["used"]:
                continue
            if lower["h"] + up["h"] <= height + EPS and up["g"] <= max_stack + EPS and lower["g"] + up["g"] <= payload + EPS:
                up["used"] = True
                col["weight"] += up["g"]
                col["count"] = 2
                break
        columns.append(col)
    columns.sort(key=lambda c: c["weight"], reverse=True)
    bins = []
    for c in columns:
        if c["weight"] > payload + EPS:
            warnings.append(_overweight(c["weight"]))
        target = next((b for b in bins if b["columns"] < layout["positions"] and b["weight"] + c["weight"] <= payload + EPS), None)
        if target is None:
            target = {"columns": 0, "pallets": 0, "weight": 0}
            bins.append(target)
        target["columns"] += 1
        target["pallets"] += c["count"]
        target["weight"] += c["weight"]
    stacked_pairs = len([c for c in columns if c["count"] == 2])
    by_positions = math.ceil(len(columns) / layout["positions"] - EPS)
    by_weight = math.ceil(gross_kg / payload - EPS)
    return {"columns": len(columns), "stackedPairs": stacked_pairs, "stackedPositions": stacked_pairs,
            "trucks": len(bins), "lowerBound": max(by_positions, by_weight, 1) if pallets else 0,
            "limit": "weight" if by_weight > by_positions else "positions",
            "perTruck": _per_truck(bins, layout, payload, "columns", "pallets")}


def axle_check(truck_result, spec):
    """Simple axle split of the heaviest truck. Not a legal axle check. No spec gives None.

    spec: tractorTareKg, steerMaxKg, driveMaxKg, ratioSteer.
    """
    if spec is None:
        return None
    for k in ("tractorTareKg", "steerMaxKg", "driveMaxKg", "ratioSteer"):
        v = spec.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise RangeError("Axle spec " + k + " must be a number of 0 or more.")
    if spec["ratioSteer"] > 1:
        raise RangeError("Axle spec ratioSteer cannot be more than 1.")
    trucks = (truck_result or {}).get("perTruck") or []
    if not trucks:
        return None
    heavy = trucks[0]
    for t in trucks[1:]:
        if t["weightKg"] > heavy["weightKg"]:
            heavy = t
    gross = jsround(heavy["weightKg"] + spec["tractorTareKg"], 3)
    steer = jsround(gross * spec["ratioSteer"], 3)
    drive = jsround(gross - steer, 3)
    warnings = []
    if steer > spec["steerMaxKg"] + EPS:
        warnings.append({"type": "steer-axle", "message": "Steer axle load " + fmt(steer) + " kg is above the maximum of " + fmt(spec["steerMaxKg"]) + " kg."})
    if drive > spec["driveMaxKg"] + EPS:
        warnings.append({"type": "drive-axle", "message": "Drive axle load " + fmt(drive) + " kg is above the maximum of " + fmt(spec["driveMaxKg"]) + " kg."})
    return {"steerKg": steer, "driveKg": drive, "ok": not warnings, "warnings": warnings, "grossKg": gross, "truck": heavy["truck"]}
