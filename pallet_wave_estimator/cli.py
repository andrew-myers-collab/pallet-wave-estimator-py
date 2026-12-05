"""Command line: `python -m pallet_wave_estimator demo [options]`.

Exit codes: 0 = report printed, 2 = usage or input error.
The original always exits 0 when it runs. It stops with an error on bad input.
"""
import sys
from pathlib import Path

from . import estimator as E
from . import stacking as S
from . import truck as T
from . import units as U
from .jsnum import RangeError, fmt, to_number

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "sample-wave.csv"
# Synthetic tractor values for the axle check.
AXLE_SPEC = {"tractorTareKg": 7500, "steerMaxKg": 7000, "driveMaxKg": 11500, "ratioSteer": 0.35}
FLAGS = {"--consolidate", "--any", "--mix", "--axle", "--pinwheel", "--refine", "--suggest-fill", "--csv"}
USAGE = """usage: python -m pallet_wave_estimator demo [options]
options:
  --consolidate      let layers from different orders share pallets
  --any              let the model lay a case on any face
  --mix              merge two partial layers with equal case footprints
  --truck-height CM  turn on two-level stacking in the truck
  --axle             add the axle load line
  --pinwheel         try the two-block pinwheel pattern
  --refine           also try best-fit packing of leftover layers
  --suggest-fill     add the suggested fill factor line
  --csv              print only the results CSV
  --input FILE       read the order lines from FILE (default: samples/sample-wave.csv)
"""


class UsageError(Exception):
    pass


def parse_args(argv):
    """Return the option dict. Raise UsageError on a wrong command or option."""
    if not argv or argv[0] != "demo":
        raise UsageError("the first argument must be: demo")
    opts = {"flags": set(), "truck_height": None, "input": None}
    i = 1
    while i < len(argv):
        a = argv[i]
        if a in FLAGS:
            opts["flags"].add(a)
        elif a in ("--truck-height", "--input"):
            if i + 1 >= len(argv):
                raise UsageError("missing value for " + a)
            i += 1
            opts["truck_height" if a == "--truck-height" else "input"] = argv[i]
        else:
            raise UsageError("unknown option: " + a)
        i += 1
    return opts


def build_report(lines, consolidate=False, orientation="upright", mix_layers=False, refine=False,
                 pinwheel=False, truck_height_cm=None):
    """Run the cube-only estimate, the layer model, and the truck estimate. Metric, default settings."""
    d = U.settings_to_metric(U.default_settings("metric"), "metric")
    cube_opts = {"usableVolumeCm3": d["vol"], "maxWeightKg": d["wt"]}
    cube_all = E.estimate(lines, cube_opts)
    limits = {"palletLengthCm": d["palletL"], "palletWidthCm": d["palletW"], "maxHeightCm": d["maxH"],
              "maxWeightKg": d["wt"], "orientation": orientation}
    stack = S.estimate(lines, limits, {"consolidate": consolidate, "mixLayers": mix_layers, "refine": refine,
                                       "patterns": ["grid", "pinwheel"] if pinwheel else ["grid"]})
    # Compare on the cases both methods place. Cases the layer model cannot place are reported apart.
    cube = E.estimate(S.placed_lines(lines, stack), cube_opts)
    truck = T.estimate(stack["pallets"], {"lengthCm": d["truckL"], "widthCm": d["truckW"], "payloadKg": d["truckPayload"]},
                       {"lengthCm": d["palletL"], "widthCm": d["palletW"]}, d["palletTare"],
                       None if truck_height_cm is None else {"truckHeightCm": truck_height_cm})
    return {"cubeAll": cube_all, "cube": cube, "stack": stack, "compare": S.compare(cube, stack, cube_all),
            "truck": truck, "suggestFill": E.suggest_fill(stack), "axle": T.axle_check(truck, AXLE_SPEC),
            "csv": E.results_to_csv(cube, stack), "settings": d}


def render(report, flags, orientation, consolidate, truck_height_cm):
    """The text of the demo, as the original prints it."""
    if "--csv" in flags:
        return report["csv"]
    cube_all, cube, stack, cmp, truck, d = (report[k] for k in ("cubeAll", "cube", "stack", "compare", "truck", "settings"))
    out = ["Orientation: " + orientation + ", consolidation: " + ("on" if consolidate else "off"),
           "Order".ljust(11) + "Cases".rjust(6) + "Cube".rjust(6) + "Layer".rjust(7) + "Unplaced".rjust(10)]
    for o in cube_all["orders"]:
        so = next(x for x in stack["orders"] if x["order"] == o["order"])
        co = next((x for x in cube["orders"] if x["order"] == o["order"]), None)
        out.append(o["order"].ljust(11) + fmt(o["cases"]).rjust(6) + (fmt(co["pallets"]) if co else "-").rjust(6)
                   + fmt(so["pallets"]).rjust(7) + fmt(so["unplacedCases"]).rjust(10))
    out.append("Usable volume " + fmt(d["vol"]) + " cm3 (footprint x height x fill " + fmt(d["fill"]) + ")")
    out.append("Like for like (placed cases): cube-only " + fmt(cmp["cubePallets"]) + " pallets, layer model " + fmt(cmp["layerPallets"])
               + " pallets (" + ("+" if cmp["difference"] >= 0 else "") + fmt(cmp["difference"]) + ", " + fmt(cmp["differencePct"]) + "%)")
    out.append("Not placed by the layer model: " + fmt(cmp["unplacedCases"]) + " cases in " + fmt(cmp["unplacedLines"])
               + " line(s); the cube-only total counts them as " + fmt(cmp["cubePalletsForUnplaced"]) + " pallets")
    out.append("Truck: " + fmt(truck["positionsPerTruck"]) + " positions each, " + fmt(truck["pallets"]) + " pallets, "
               + fmt(truck["trucks"]) + " truck(s), gross " + fmt(truck["grossKg"]) + " kg")
    if truck_height_cm is not None:
        out.append("Truck stacking (inner height " + fmt(truck_height_cm) + " cm): columns " + fmt(truck["columns"])
                   + ", stackedPairs " + fmt(truck["stackedPairs"]))
    if "--suggest-fill" in flags:
        out.append("Suggested fill factor (placed case volume / pallet volume): " + fmt(report["suggestFill"])
                   + " (the cube-only default is " + fmt(d["fill"]) + ")")
    ax = report["axle"]
    if "--axle" in flags and ax:
        out.append("Axle load (simple split, heaviest truck): steer " + fmt(ax["steerKg"]) + " kg, drive " + fmt(ax["driveKg"])
                   + " kg, " + ("ok" if ax["ok"] else "over a limit"))
        out.extend("Warning: " + w["message"] for w in ax["warnings"])
    for w in cube_all["warnings"] + [x for x in stack["warnings"] if x["type"] != "invalid"]:
        out.append("Warning: " + w["message"])
    out.append("")
    out.append("First pallet layers (bottom to top):")
    for l in (stack["pallets"][0]["layers"] if stack["pallets"] else []):
        shape = "pinwheel" if l.get("pattern") == "pinwheel" else fmt(l["alongL"]) + " x " + fmt(l["alongW"]) + " grid"
        out.append("  " + l["item"] + " x" + fmt(l["cases"]) + " (" + shape + ", " + fmt(l["heightCm"]) + " cm)")
    return "\n".join(out) + "\n"


def run(argv):
    """Run the command. Return (exit code, stdout text, stderr text)."""
    if argv and argv[0] in ("-h", "--help"):
        return 0, USAGE, ""
    try:
        opts = parse_args(argv)
        flags = opts["flags"]
        height = None if opts["truck_height"] is None else to_number(opts["truck_height"])
        path = Path(opts["input"]) if opts["input"] else SAMPLE
        with open(path, encoding="utf-8", newline="") as f:
            lines = E.lines_from_csv(f.read())
        orientation = "any" if "--any" in flags else "upright"
        consolidate = "--consolidate" in flags
        report = build_report(lines, consolidate, orientation, "--mix" in flags, "--refine" in flags,
                              "--pinwheel" in flags, height)
        return 0, render(report, flags, orientation, consolidate, height), ""
    except UsageError as e:
        return 2, "", "error: " + str(e) + "\n" + USAGE
    except (OSError, UnicodeDecodeError) as e:
        return 2, "", "error: cannot read the input file: " + str(e) + "\n"
    except RangeError as e:
        return 2, "", "error: " + str(e) + "\n"


def main(argv):
    code, out, err = run(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(newline="\n")
    sys.stdout.write(out)
    sys.stderr.write(err)
    return code
