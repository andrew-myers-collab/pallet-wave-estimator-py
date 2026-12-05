import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pallet_wave_estimator import cli

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = str(ROOT / "samples" / "sample-wave.csv")


class CliTests(unittest.TestCase):
    def write(self, text, name="in.csv"):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / name
        p.write_text(text, encoding="utf-8", newline="")
        return str(p)

    def test_demo_default_exits_0_with_the_summary_lines(self):
        code, out, err = cli.run(["demo"])
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Like for like (placed cases): cube-only 15 pallets, layer model 16 pallets (+1, 6.7%)", out)
        self.assertIn("Truck: 32 positions each, 16 pallets, 1 truck(s), gross 5802 kg\n", out)

    def test_demo_without_flags_has_no_extra_lines(self):
        out = cli.run(["demo"])[1]
        for text in ("columns", "stackedPairs", "Axle", "Suggested fill"):
            self.assertNotIn(text, out)

    def test_csv_option_prints_only_the_csv(self):
        out = cli.run(["demo", "--csv"])[1]
        self.assertEqual(out, (ROOT / "samples" / "sample-results.csv").read_text(encoding="utf-8").replace("\r\n", "\n"))

    def test_no_command_is_a_usage_error(self):
        self.assertEqual(cli.run([])[0], 2)
        self.assertEqual(cli.run(["report"])[0], 2)

    def test_wrong_option_is_a_usage_error(self):
        code, out, err = cli.run(["demo", "--bogus"])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("unknown option: --bogus", err)

    def test_option_without_value(self):
        self.assertEqual(cli.run(["demo", "--truck-height"])[0], 2)
        self.assertEqual(cli.run(["demo", "--input"])[0], 2)

    def test_bad_truck_height_value(self):
        for bad in ("abc", "0", "-5"):
            code, out, err = cli.run(["demo", "--truck-height", bad])
            self.assertEqual(code, 2, bad)
            self.assertIn("Truck height must be greater than 0.", err)

    def test_missing_file(self):
        code, out, err = cli.run(["demo", "--input", str(ROOT / "samples" / "missing.csv")])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("cannot read the input file", err)

    def test_empty_file_gives_an_empty_report_and_exit_0(self):
        code, out, err = cli.run(["demo", "--input", self.write("")])
        self.assertEqual(code, 0)
        self.assertIn("Truck: 32 positions each, 0 pallets, 0 truck(s), gross 0 kg", out)

    def test_bad_values_are_skipped_with_a_warning(self):
        path = self.write("order,item,qty,l,w,h,kg\nA,X,abc,1,1,1,1\nA,Y,2,10,10,10,1\n")
        code, out, err = cli.run(["demo", "--input", path])
        self.assertEqual(code, 0)
        self.assertIn("Warning: Line 1 skipped: needs order, quantity > 0, positive dimensions, weight >= 0.", out)

    def test_file_that_is_not_text_gives_exit_2(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name) / "bin.csv"
        p.write_bytes(b"\xff\xfe\x00\x80")
        self.assertEqual(cli.run(["demo", "--input", str(p)])[0], 2)

    def test_help_exits_0(self):
        self.assertEqual(cli.run(["--help"])[0], 0)

    def test_module_entry_point_runs_the_demo(self):
        r = subprocess.run([sys.executable, "-m", "pallet_wave_estimator", "demo"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Orientation: upright, consolidation: off", r.stdout)

    def test_module_entry_point_usage_error_exit_code(self):
        r = subprocess.run([sys.executable, "-m", "pallet_wave_estimator"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
