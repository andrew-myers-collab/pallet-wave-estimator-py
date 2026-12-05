"""Layer-based stacking model. All values are metric.

Model:
- A layer holds one item, laid out in a grid on the pallet footprint.
- Cases per layer = best of the two grid rotations, capped by the weight limit.
- Layers per pallet = floor(max stack height / vertical case size).
- "upright" keeps the case height vertical. "any" picks the face that fits the most cases.
- Full layers of one item fill whole pallets. Leftover layers are packed first-fit,
  heaviest layer first, so heavy layers sit low.
- Consolidation packs layers from all orders on shared pallets.
"""
import math

from .estimator import INVALID_MESSAGE, line_values
from .jsnum import RangeError, floor_eps as fl, fmt, jsround, to_number, total

ORIENTATIONS = ["upright", "any"]
PATTERNS = ["grid", "pinwheel"]
EPS = 1e-9


def grid_fit(pl, pw, a, b):
    """Best grid of cases a x b on a footprint. Tries both rotations."""
    n1 = fl(pl / a) * fl(pw / b)
    n2 = fl(pl / b) * fl(pw / a)
    if n2 > n1:
        return {"perLayer": n2, "caseL": b, "caseW": a, "alongL": fl(pl / b), "alongW": fl(pw / a)}
    return {"perLayer": n1, "caseL": a, "caseW": b, "alongL": fl(pl / a), "alongW": fl(pw / b)}


def pinwheel_count(pl, pw, a, b):
    """Most cases of a two-block pinwheel on one layer. It can equal the plain grid count.

    A first block of i x j cases sits in a corner. The L-shaped rest is cut into two
    rectangles in both ways. Each rectangle gets its best grid.
    """
    best = grid_fit(pl, pw, a, b)["perLayer"]

    def cells(x, y):
        return 0 if x <= 0 or y <= 0 else grid_fit(x, y, a, b)["perLayer"]

    for x, y in ((a, b), (b, a)):
        for i in range(1, fl(pl / x) + 1):
            for j in range(1, fl(pw / y) + 1):
                u_l, u_w = i * x, j * y
                r_l, r_w = pl - u_l, pw - u_w
                n = i * j + max(cells(r_l, pw) + cells(u_l, r_w), cells(pl, r_w) + cells(r_l, u_w))
                best = max(best, n)
    return best


def plan_case(l, w, h, weight_kg, limits, opts=None):
    """Plan one case size. Returns None when not even one case fits."""
    use_pin = "pinwheel" in ((opts or {}).get("patterns") or [])
    pl, pw = limits["palletLengthCm"], limits["palletWidthCm"]
    mh, mw = limits["maxHeightCm"], limits["maxWeightKg"]
    # Each option is (footprint a, footprint b, vertical v).
    faces = [(l, w, h), (l, h, w), (w, h, l)] if limits.get("orientation") == "any" else [(l, w, h)]
    weight_cap = fl(mw / weight_kg) if weight_kg > 0 else math.inf
    best = None
    for a, b, v in faces:
        fit = grid_fit(pl, pw, a, b)
        layers = fl(mh / v)
        pattern, count = "grid", fit["perLayer"]
        if use_pin:
            pin = pinwheel_count(pl, pw, a, b)
            if pin > count:
                pattern, count = "pinwheel", pin
        per_layer = min(count, weight_cap)
        max_cases = 0 if layers < 1 or per_layer < 1 else min(per_layer * layers, weight_cap)
        if best is None or max_cases > best["maxCases"]:
            best = {"pattern": pattern, "maxCases": max_cases, "perLayer": per_layer, "layersByHeight": layers,
                    "verticalCm": v, "caseL": fit["caseL"], "caseW": fit["caseW"],
                    "alongL": fit["alongL"], "alongW": fit["alongW"]}
    return best if best["maxCases"] > 0 else None


def check_limits(limits):
    for key, name in (("palletLengthCm", "Pallet length"), ("palletWidthCm", "Pallet width"),
                      ("maxHeightCm", "Maximum stack height"), ("maxWeightKg", "Maximum pallet weight")):
        if not to_number(limits.get(key)) > 0:
            raise RangeError(name + " must be greater than 0.")
    orientation = limits.get("orientation")
    if orientation is not None and orientation not in ORIENTATIONS:
        raise RangeError('Orientation must be "upright" or "any".')


def check_patterns(opts):
    p = (opts or {}).get("patterns")
    if p is None:
        return
    if not isinstance(p, list) or not all(x in PATTERNS for x in p):
        raise RangeError('Patterns must be a list of "grid" and "pinwheel".')


def make_layer(order, item, cases, plan, unit_weight):
    layer = {
        "order": order, "item": item, "cases": cases,
        "heightCm": plan["verticalCm"], "weightKg": cases * unit_weight,
        "caseL": plan["caseL"], "caseW": plan["caseW"], "alongL": plan["alongL"], "alongW": plan["alongW"],
        "volumeCm3": cases * plan["caseL"] * plan["caseW"] * plan["verticalCm"],
    }
    if plan["pattern"] == "pinwheel":
        layer["pattern"] = "pinwheel"
    return layer


def merge_layers(layers, max_weight, warnings):
    """Merge two partial layers into one mixed layer. Only the loose layers merge.

    Rules: same case footprint, heights within 1 cm, the cases fit the cells of one
    full layer, and the weight stays within the pallet limit. The larger height wins.
    """
    used = set()
    out = []

    def partial(l):
        return l.get("cells", 0) > 0 and l["cases"] < l["cells"]

    for i, a in enumerate(layers):
        if i in used:
            continue
        used.add(i)
        if partial(a):
            j = next((x for x in range(i + 1, len(layers)) if x not in used and _can_merge(a, layers[x], max_weight, partial)), -1)
            if j >= 0:
                b = layers[j]
                used.add(j)
                m = {**a,
                     "item": a["item"] + " + " + b["item"], "orders": list(dict.fromkeys([a["order"], b["order"]])),
                     "cases": a["cases"] + b["cases"], "weightKg": a["weightKg"] + b["weightKg"],
                     "volumeCm3": a["volumeCm3"] + b["volumeCm3"], "heightCm": max(a["heightCm"], b["heightCm"]),
                     "items": [{"item": a["item"], "order": a["order"], "cases": a["cases"]},
                               {"item": b["item"], "order": b["order"], "cases": b["cases"]}]}
                warnings.append({"type": "mixed", "message": "Two partial layers share one layer: " + m["item"] + " (" + fmt(m["cases"]) + " cases)."})
                out.append(m)
                continue
        out.append(a)
    return out


def _can_merge(a, b, max_weight, partial):
    return (partial(b) and b["caseL"] == a["caseL"] and b["caseW"] == a["caseW"]
            and abs(b["heightCm"] - a["heightCm"]) <= 1 + EPS
            and a["cases"] + b["cases"] <= min(a["cells"], b["cells"])
            and a["weightKg"] + b["weightKg"] <= max_weight + EPS)


def finish_pallet(pallet_id, layers):
    orders = []
    for l in layers:
        orders.extend(l.get("orders") or [l["order"]])
    return {
        "id": pallet_id, "layers": layers, "orders": list(dict.fromkeys(orders)),
        "cases": total(l["cases"] for l in layers),
        "heightCm": jsround(total(l["heightCm"] for l in layers), 3),
        "weightKg": jsround(total(l["weightKg"] for l in layers), 3),
    }


def pack_layers(layers, max_height, max_weight, strategy=None):
    """Pack single layers into pallets. The default is first-fit, heaviest layer first.

    strategy "best" is best-fit decreasing: tallest layer first, into the pallet it
    fills most. Each pallet is then sorted heaviest layer first.
    """
    best = strategy == "best"
    if best:
        ordered = sorted(layers, key=lambda l: (-l["heightCm"], -l["weightKg"]))
    else:
        ordered = sorted(layers, key=lambda l: (-l["weightKg"], -l["heightCm"]))

    def fits(b, layer):
        return b["h"] + layer["heightCm"] <= max_height + EPS and b["w"] + layer["weightKg"] <= max_weight + EPS

    bins = []
    for layer in ordered:
        target = None
        if best:
            for b in bins:
                if fits(b, layer) and (target is None or b["h"] > target["h"]):
                    target = b
        else:
            target = next((b for b in bins if fits(b, layer)), None)
        if target is None:
            target = {"h": 0, "w": 0, "layers": []}
            bins.append(target)
        target["layers"].append(layer)
        target["h"] += layer["heightCm"]
        target["w"] += layer["weightKg"]
    if best:
        for b in bins:
            b["layers"].sort(key=lambda l: -l["weightKg"])
    return [b["layers"] for b in bins]


def pack_refined(layers, max_height, max_weight):
    """Run first-fit and best-fit. Keep fewer pallets, then less wasted height. A tie keeps first-fit."""
    ff = pack_layers(layers, max_height, max_weight)
    bf = pack_layers(layers, max_height, max_weight, "best")

    def waste(bins):
        w = 0
        for b in bins:
            w += max_height - total(l["heightCm"] for l in b)
        return w

    if len(bf) < len(ff):
        return bf
    if len(bf) == len(ff) and waste(bf) < waste(ff) - EPS:
        return bf
    return ff


def estimate(lines, limits, opts=None):
    """Run the layer model.

    limits: palletLengthCm, palletWidthCm, maxHeightCm, maxWeightKg, orientation.
    opts: consolidate, mixLayers, refine (default false), patterns (default ["grid"]).
    """
    opts = opts or {}
    check_limits(limits)
    check_patterns(opts)
    refine, consolidate, mix_layers = bool(opts.get("refine")), bool(opts.get("consolidate")), bool(opts.get("mixLayers"))
    mh, mw = to_number(limits["maxHeightCm"]), to_number(limits["maxWeightKg"])
    lim = {"palletLengthCm": to_number(limits["palletLengthCm"]), "palletWidthCm": to_number(limits["palletWidthCm"]),
           "maxHeightCm": mh, "maxWeightKg": mw, "orientation": limits.get("orientation") or "upright"}
    warnings, order_rows, groups, unplaced_lines = [], {}, {}, []
    skipped = 0

    for n, l in enumerate(lines, start=1):
        order_id, qty, length, width, height, wt, ok = line_values(l)
        item = str(l.get("item") or "").strip() or "line " + str(n)
        label = order_id + " / " + item
        if not ok:
            skipped += 1
            warnings.append({"type": "invalid", "line": n, "message": INVALID_MESSAGE.format(n)})
            continue
        row = order_rows.setdefault(order_id, {"order": order_id, "lines": 0, "cases": 0, "weightKg": 0, "unplacedCases": 0, "pallets": 0})
        row["lines"] += 1
        row["cases"] += qty
        row["weightKg"] += wt * qty

        plan = plan_case(length, width, height, wt, lim, opts)
        if plan is None:
            row["unplacedCases"] += qty
            unplaced_lines.append(n)
            warnings.append({"type": "unplaceable", "line": n, "label": label,
                             "message": label + ": one case does not fit the pallet footprint, the stack height, or the weight limit. It is not placed."})
            continue
        group = groups.setdefault("ALL" if consolidate else order_id, {"fullPallets": [], "loose": []})

        # Whole pallets of one item. When weight limits the pallet, the top layer is partial.
        solid = math.floor(qty / plan["maxCases"])
        for _ in range(solid):
            layers = []
            left = plan["maxCases"]
            while left > 0:
                layers.append(make_layer(order_id, item, min(left, plan["perLayer"]), plan, wt))
                left -= plan["perLayer"]
            group["fullPallets"].append(layers)
        # The remainder goes to the shared pool as single layers.
        left = qty - solid * plan["maxCases"]
        while left > 0:
            cases = min(left, plan["perLayer"])
            layer = make_layer(order_id, item, cases, plan, wt)
            if mix_layers:
                layer["cells"] = plan["perLayer"]  # cells of one full layer, used only for merging
            group["loose"].append(layer)
            left -= cases

    pallets = []
    for g in groups.values():
        for layers in g["fullPallets"]:
            pallets.append(finish_pallet("P" + str(len(pallets) + 1), layers))
        loose = merge_layers(g["loose"], mw, warnings) if mix_layers else g["loose"]
        packed = pack_refined(loose, mh, mw) if refine else pack_layers(loose, mh, mw)
        for layers in packed:
            pallets.append(finish_pallet("P" + str(len(pallets) + 1), layers))
    for p in pallets:
        for o in p["orders"]:
            order_rows[o]["pallets"] += 1

    orders = [{**r, "weightKg": jsround(r["weightKg"], 3)} for r in order_rows.values()]
    n_pal = len(pallets)
    sum_h = total(p["heightCm"] for p in pallets)
    sum_w = total(p["weightKg"] for p in pallets)
    totals = {
        "orders": len(orders), "pallets": n_pal,
        "cases": total(o["cases"] for o in orders),
        "placedCases": total(p["cases"] for p in pallets),
        "unplacedCases": total(o["unplacedCases"] for o in orders),
        "weightKg": jsround(sum_w, 3),
        "heightFillPct": jsround(sum_h / (n_pal * mh) * 100, 1) if n_pal else 0,
        "weightFillPct": jsround(sum_w / (n_pal * mw) * 100, 1) if n_pal else 0,
        "skippedLines": skipped, "consolidated": consolidate,
    }
    return {"pallets": pallets, "orders": orders, "totals": totals, "warnings": warnings,
            "unplacedLines": unplaced_lines, "limits": lim}


def placed_lines(lines, stack):
    """The lines the layer model placed. Use them to compare both methods on the same cases."""
    skip = set(stack["unplacedLines"])
    return [l for i, l in enumerate(lines, start=1) if i not in skip]


def compare(cube_placed, stack, cube_all=None):
    """Compare the cube-only and layer results on the cases both methods place.

    The cases the layer model cannot place are reported on their own.
    """
    key = "pooledPallets" if stack["totals"]["consolidated"] else "pallets"
    cube_pallets = cube_placed["totals"][key]
    cube_all_pallets = cube_all["totals"][key] if cube_all else cube_pallets
    layer_pallets = stack["totals"]["pallets"]
    return {
        "cubePallets": cube_pallets, "layerPallets": layer_pallets,
        "difference": layer_pallets - cube_pallets,
        "differencePct": jsround((layer_pallets - cube_pallets) / cube_pallets * 100, 1) if cube_pallets else 0,
        "unplacedCases": stack["totals"]["unplacedCases"],
        "unplacedLines": len(stack["unplacedLines"]),
        "cubePalletsForUnplaced": cube_all_pallets - cube_pallets,
    }
