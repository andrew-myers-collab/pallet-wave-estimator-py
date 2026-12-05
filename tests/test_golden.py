"""Golden tests. The expected files come from the original on synthetic input."""
import json
import unittest
from pathlib import Path

from pallet_wave_estimator import cli
from pallet_wave_estimator import estimator as E

GOLDEN = Path(__file__).resolve().parent.parent / "golden"
CASES = json.loads((GOLDEN / "cases.json").read_text(encoding="utf-8"))


def read(path):
    return path.read_text(encoding="utf-8")


def height_of(args):
    return float(args[args.index("--truck-height") + 1]) if "--truck-height" in args else None


class GoldenTests(unittest.TestCase):
    pass


def make_text_test(case):
    def test(self):
        code, out, err = cli.run(["demo", "--input", str(GOLDEN / "inputs" / case["input"])] + case["args"])
        self.assertEqual(err, "")
        self.assertEqual(code, case["exit_code"])
        self.assertEqual(out, read(GOLDEN / "expected" / (case["name"] + ".txt")))
    return test


def make_json_test(case):
    def test(self):
        args = case["args"]
        lines = E.lines_from_csv(read(GOLDEN / "inputs" / case["input"]))
        report = cli.build_report(lines, "--consolidate" in args, "any" if "--any" in args else "upright",
                                  "--mix" in args, "--refine" in args, "--pinwheel" in args, height_of(args))
        del report["settings"]
        got = json.loads(json.dumps(report))
        want = json.loads(read(GOLDEN / "expected" / (case["name"] + ".json")))
        self.assertEqual(got, want)
    return test


for _case in CASES:
    _id = _case["name"].replace("-", "_")
    setattr(GoldenTests, "test_text_" + _id, make_text_test(_case))
    setattr(GoldenTests, "test_json_" + _id, make_json_test(_case))


class GoldenFilesTests(unittest.TestCase):
    def test_enough_cases_and_files_exist(self):
        self.assertGreaterEqual(len(CASES), 3)
        for c in CASES:
            self.assertTrue((GOLDEN / "inputs" / c["input"]).is_file(), c["name"])
            self.assertTrue((GOLDEN / "expected" / (c["name"] + ".txt")).is_file(), c["name"])
            self.assertTrue((GOLDEN / "expected" / (c["name"] + ".json")).is_file(), c["name"])

    def test_sample_results_csv_matches_the_committed_sample(self):
        lines = E.lines_from_csv(read(GOLDEN.parent / "samples" / "sample-wave.csv"))
        csv_text = cli.build_report(lines)["csv"]
        self.assertEqual(csv_text, read(GOLDEN.parent / "samples" / "sample-results.csv").replace("\r\n", "\n"))


if __name__ == "__main__":
    unittest.main()
