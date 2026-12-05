# Golden files

Each case has an input in `inputs/`, the text output of the original demo in `expected/<case>.txt`, and the
full result of the original modules in `expected/<case>.json`. `cases.json` lists the cases, the options, and the exit code.

I made the files with the original `pallet-wave-estimator` (Node.js), unchanged, on synthetic data. The original
demo reads one fixed input file, so I ran it once per case with that case in place of the sample file. The JSON files
hold the cube-only result, the cube-only result for the placed cases, the layer-model result, the comparison, the
truck result, the suggested fill, the axle check (always computed here), and the results CSV.

The tests compare the port with these files. Text output is equal. JSON numbers are equal after the same rounding.

Cases: `sample-*` (the original sample with each option), `clean-default` (no warnings), `defects-*` (invalid lines,
oversize cases, a case that does not fit), `edge-empty` (header only), `edge-exact` (no header, CRLF, byte order mark,
quoted field, exact fit), and one input each for mixed layers, pinwheel, refine, and an overloaded axle.
All inputs are synthetic.
