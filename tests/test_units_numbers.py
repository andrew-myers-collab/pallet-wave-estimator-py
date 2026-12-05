import math
import unittest

from pallet_wave_estimator import units as U
from pallet_wave_estimator.jsnum import RangeError, fmt, jsround, to_number, total


class UnitTests(unittest.TestCase):
    def test_known_conversions(self):
        self.assertAlmostEqual(U.to_metric(10, "length", "imperial"), 25.4)
        self.assertAlmostEqual(U.to_metric(1, "weight", "imperial"), 0.45359237)
        self.assertAlmostEqual(U.to_metric(1, "volume", "imperial"), 28316.846592)
        self.assertAlmostEqual(U.from_metric(254, "length", "imperial"), 100)
        self.assertEqual(U.to_metric(7, "length", "metric"), 7)

    def test_unknown_system_raises(self):
        with self.assertRaises(RangeError):
            U.to_metric(1, "length", "furlong")

    def test_convert_text(self):
        self.assertEqual(U.convert_text("", "length", "metric", "imperial"), "")
        self.assertEqual(U.convert_text("abc", "length", "metric", "imperial"), "abc")
        self.assertEqual(U.convert_text("2.54", "length", "metric", "imperial"), "1")
        self.assertEqual(U.convert_text("45", "weight", "metric", "metric"), "45")

    def test_default_settings_give_the_default_volume(self):
        d = U.settings_to_metric(U.default_settings("metric"), "metric")
        self.assertEqual(d["vol"], 1530000)
        self.assertEqual((d["palletL"], d["wt"], d["truckL"]), (120, 1000, 1615))
        self.assertTrue(math.isnan(d["truckH"]))

    def test_lines_to_metric(self):
        out = U.lines_to_metric([{"order": "A", "length": "10", "width": "", "height": "abc", "weight": "1"}], "imperial")
        self.assertEqual(out[0]["length"], "25.4")
        self.assertEqual((out[0]["width"], out[0]["height"], out[0]["order"]), ("", "abc", "A"))


class NumberTests(unittest.TestCase):
    def test_round_half_up_not_half_even(self):
        self.assertEqual(jsround(2.5, 0), 3)
        self.assertEqual(jsround(0.125, 2), 0.13)
        self.assertEqual(jsround(-2.5, 0), -2)

    def test_fmt_matches_the_original(self):
        self.assertEqual([fmt(5.0), fmt(0.85), fmt(None), fmt(True), fmt(-0.0)], ["5", "0.85", "null", "true", "0"])

    def test_to_number(self):
        self.assertEqual(to_number(" 12 "), 12)
        self.assertEqual(to_number("1e2"), 100)
        self.assertEqual(to_number(""), 0)
        for bad in ("abc", "1_0", "nan", "inf", None, "1,5"):
            self.assertTrue(math.isnan(to_number(bad)), repr(bad))
        self.assertEqual(to_number("Infinity"), math.inf)

    def test_total_adds_in_order(self):
        # sum() of floats is compensated in new Python versions. total() is plain addition.
        values = [0.1] * 10
        plain = 0
        for v in values:
            plain += v
        self.assertEqual(total(values), plain)


if __name__ == "__main__":
    unittest.main()
