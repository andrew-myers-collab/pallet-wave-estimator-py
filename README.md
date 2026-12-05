# Pallet Wave Estimator (Python)

[![ci](https://github.com/andrew-myers-collab/pallet-wave-estimator-py/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/pallet-wave-estimator-py/actions/workflows/ci.yml)

A warehouse planner needs a fast estimate of how many pallets a wave of orders will fill, before picking starts. This tool reads order lines (order, item, quantity, case size, case weight) and uses the pallet limits to give pallets per order from two models: a cube-only estimate and a layer-based stacking model. It also estimates the truck load and warns about cases that cannot fit. It is a Python port (standard library only) of `pallet-wave-estimator`, which is written in JavaScript. The rules, formulas, rounding, and report text are the same, so you can compare the two.

## Quick start

```
python -m pallet_wave_estimator demo
python -m unittest discover -s tests -t .
```

Python 3.12 or later (the versions that the CI workflow runs). No install step, no network. Options of `demo` (all optional):
`--consolidate`, `--any`, `--mix`, `--truck-height CM`, `--axle`, `--pinwheel`, `--refine`, `--suggest-fill`, `--csv`, and `--input FILE` (read your own order lines; see below).
The demo exits 0 when it prints a report and 2 on a usage or input error.

## Sample output

`python -m pallet_wave_estimator demo` with the default limits: pallet 120 x 100 cm, stack 150 cm, 1,000 kg, fill factor 0.85. Input: `samples/sample-wave.csv`.

```
Orientation: upright, consolidation: off
Order       Cases  Cube  Layer  Unplaced
DEMO-1001     180     3      3         0
DEMO-1002     400     2      2         0
DEMO-1003      40     7      8         0
DEMO-1004      50     2      2         0
DEMO-1005     208     1      1         8
Usable volume 1530000 cm3 (footprint x height x fill 0.85)
Like for like (placed cases): cube-only 15 pallets, layer model 16 pallets (+1, 6.7%)
Not placed by the layer model: 8 cases in 1 line(s); the cube-only total counts them as 7 pallets
Truck: 32 positions each, 16 pallets, 1 truck(s), gross 5802 kg
Warning: DEMO-1005 / DEMO-SKU-G: one case does not fit the pallet footprint, the stack height, or the weight limit. It is not placed.
```

The demo then lists the layers of the first pallet. `--suggest-fill` adds one line after the truck line, `--truck-height 250` adds `Truck stacking (inner height 250 cm): columns 13, stackedPairs 3`, and `--csv` prints only the results CSV (`samples/sample-results.csv`).

## Input file

`--input FILE` reads a CSV with the columns `order,item,qty,length_cm,width_cm,height_cm,weight_kg`. The header row is optional. Quoted fields work. A line with a missing order, a quantity of 0 or less, a size of 0 or less, or a bad number is skipped and reported as a warning.

## Design notes

- Package `pallet_wave_estimator`: `estimator.py` (cube-only estimate, CSV), `stacking.py` (layer model, packing, pinwheel), `truck.py` (truck load, axle check), `units.py` (unit conversion), `jsnum.py` (number rules), `cli.py` (the `demo` command).
- Reports are plain dicts with the same field names as the original, so tests can compare them with the JSON golden files.
- Cube-only: pallets per order = max(ceil(volume / usable volume), ceil(weight / max weight)), at least 1. The pooled figure is a lower bound if all orders could share pallets.
- Layer model: one item per layer, best of two grid rotations, layers = floor(stack height / case height), weight cap per pallet. Whole pallets first, then leftover layers first-fit with the heaviest layer first. Options: consolidation, orientation `any`, mixed layers, two-block pinwheel, best-fit refinement.
- Number rules: the original rounds halves up and prints whole numbers without a decimal point. Python does neither by default, so `jsnum.py` holds `jsround` and `fmt`. `sum()` is not used for floats because Python 3.12 and later add floats with compensation, which can differ from the original in the last digit.
- The golden tests compare the text output and the full result of the port with files made by the original (see `golden/README.md`).

## Differences from the original

- Left out: the browser page (`index.html`), the SVG pallet diagrams (`diagram.js`), the session save and restore (`session.js`), the print layout, and the exact unit round trip (`_exact` values). These need a browser or serve the page only.
- Kept in `units.py`: the factors, defaults, and metric conversion that the demo uses. Settings and line conversion between systems that the page used (`convertSettings`, `convertLines`) are not ported.
- Added: `python -m pallet_wave_estimator demo` as the command, and the option `--input FILE`. The original demo always reads its sample file.
- Exit codes: the original demo exits 0 when it runs. It stops with an error on bad input. The port exits 2 with a message on a usage error, an unknown option, a missing or unreadable file, or a bad `--truck-height`. It exits 0 for an empty file (an empty report), as the original does.
- The original ignores unknown options. The port rejects them (exit 2).
- Number text that Python and JavaScript read differently (for example hexadecimal such as `0x10`) is read as not a number in the port.
- No rule of the original that is in scope was left out.

## Limits

- The layer model uses one item per layer. It uses simple grids, or the two-block pinwheel when you turn it on (no other patterns, no overhang). With `--mix`, only two partial layers with equal case footprints merge. It is a planning estimate, not a pallet-building plan.
- Packing leftover layers is a first-fit heuristic. With `--refine` it also tries best-fit decreasing and keeps the better one. Neither is guaranteed to be the minimum.
- Truck stacking is off unless you give a truck height. It allows two levels, and one pallet base height and one stack weight limit for all pallets. The pairing is a greedy heuristic, not the optimum. The axle check is a simple split that assumes the load centre at the middle of the floor. It is not a legal check.
- The cube-only estimate does not model footprint, height, or orientation. Its default volume uses a fixed fill factor (0.85), which is a planning guess.
- The demo uses the fixed default pallet and truck limits (metric). The limits can be changed only through the Python functions, not through options.
- Tested with the same synthetic inputs as the original. Not tested on other Python versions locally (only the version on the build machine).

All data is synthetic.

## License

MIT. See [LICENSE](LICENSE).
