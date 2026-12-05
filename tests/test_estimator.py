import unittest

from pallet_wave_estimator import estimator as E
from pallet_wave_estimator.jsnum import RangeError

OPTS = {"usableVolumeCm3": 1000000, "maxWeightKg": 1000}


def line(o, q, l, w, h, kg, item="DEMO-1"):
    return {"order": o, "item": item, "qty": q, "length": l, "width": w, "height": h, "weight": kg}


class CubeEstimateTests(unittest.TestCase):
    def test_volume_limited_order(self):
        r = E.estimate([line("A", 100, 30, 40, 25, 5)], OPTS)
        self.assertEqual(r["orders"][0]["pallets"], 3)
        self.assertEqual(r["orders"][0]["limit"], "volume")
        self.assertEqual(r["orders"][0]["volumeFillPct"], 100)

    def test_weight_limited_order(self):
        r = E.estimate([line("A", 300, 10, 10, 10, 10)], OPTS)
        self.assertEqual(r["orders"][0]["pallets"], 3)
        self.assertEqual(r["orders"][0]["limit"], "weight")
        self.assertEqual(r["orders"][0]["weightFillPct"], 100)

    def test_exact_fit_does_not_add_a_pallet(self):
        r = E.estimate([line("A", 10, 100, 100, 10, 1)], OPTS)
        self.assertEqual(r["orders"][0]["pallets"], 1)

    def test_orders_do_not_share_pallets_pooled_bound_is_lower(self):
        r = E.estimate([line("A", 1, 50, 50, 50, 1), line("B", 1, 50, 50, 50, 1)], OPTS)
        self.assertEqual(r["totals"]["pallets"], 2)
        self.assertEqual(r["totals"]["pooledPallets"], 1)
        self.assertEqual(r["totals"]["orders"], 2)

    def test_lines_of_one_order_are_combined(self):
        r = E.estimate([line("A", 5, 10, 10, 10, 1), line("A", 5, 10, 10, 10, 1)], OPTS)
        self.assertEqual(len(r["orders"]), 1)
        self.assertEqual(r["orders"][0]["cases"], 10)
        self.assertEqual(r["orders"][0]["lines"], 2)

    def test_invalid_lines_are_skipped_with_a_warning(self):
        bad = [line("", 1, 1, 1, 1, 1), line("A", 0, 1, 1, 1, 1), line("A", "x", 1, 1, 1, 1), line("A", 1, 1, 1, 1, -1)]
        r = E.estimate(bad + [line("A", 1, 10, 10, 10, 1)], OPTS)
        self.assertEqual(r["totals"]["skippedLines"], 4)
        self.assertEqual([w["line"] for w in r["warnings"]], [1, 2, 3, 4])
        self.assertEqual(r["warnings"][0]["message"], "Line 1 skipped: needs order, quantity > 0, positive dimensions, weight >= 0.")

    def test_oversize_warnings(self):
        r = E.estimate([line("A", 1, 200, 100, 100, 1200, "BIG")], OPTS)
        self.assertEqual([w["type"] for w in r["warnings"]], ["oversize-volume", "oversize-weight"])
        self.assertEqual(r["warnings"][0]["message"], "A / BIG: one case (2000000 cm3) is larger than the usable pallet volume.")
        self.assertEqual(r["warnings"][1]["message"], "A / BIG: one case (1200 kg) is heavier than the pallet maximum.")

    def test_bad_limits_raise(self):
        with self.assertRaises(RangeError):
            E.estimate([], {"usableVolumeCm3": 0, "maxWeightKg": 1})
        with self.assertRaises(RangeError):
            E.estimate([], {"usableVolumeCm3": 1, "maxWeightKg": "abc"})

    def test_no_lines_give_empty_totals(self):
        r = E.estimate([], OPTS)
        self.assertEqual(r["totals"]["pallets"], 0)
        self.assertEqual(r["totals"]["pooledPallets"], 0)
        self.assertEqual(r["totals"]["volumeFillPct"], 0)


class CsvTests(unittest.TestCase):
    def test_header_is_optional(self):
        with_header = E.lines_from_csv("order,item,qty,l,w,h,kg\nA,X,2,1,2,3,4\n")
        without = E.lines_from_csv("A,X,2,1,2,3,4\n")
        self.assertEqual(with_header, without)
        self.assertEqual(without[0], {"order": "A", "item": "X", "qty": "2", "length": "1", "width": "2", "height": "3", "weight": "4"})

    def test_quotes_crlf_bom_and_blank_rows(self):
        text = '﻿A,"X, big",2,1,2,3,4\r\n\r\n,,,,,,\r\nB,"say ""hi""",1,1,1,1,1'
        rows = E.lines_from_csv(text)
        self.assertEqual([r["item"] for r in rows], ["X, big", 'say "hi"'])

    def test_lines_to_csv_quotes_fields(self):
        text = E.lines_to_csv([line("A", 1, 2, 3, 4, 5, "X, y")])
        self.assertEqual(text, 'order,item,qty,length_cm,width_cm,height_cm,weight_kg\nA,"X, y",1,2,3,4,5\n')

    def test_results_csv_columns_and_missing_cube_order(self):
        stack = {"orders": [{"order": "A", "cases": 3, "pallets": 2, "unplacedCases": 1}, {"order": "B", "cases": 1, "pallets": 1, "unplacedCases": 1}]}
        cube = {"orders": [{"order": "A", "pallets": 4}]}
        self.assertEqual(E.results_to_csv(cube, stack), "order,cases,cube_pallets,layer_pallets,unplaced\nA,3,4,2,1\nB,1,0,1,1\n")

    def test_suggest_fill(self):
        self.assertIsNone(E.suggest_fill({"pallets": [], "limits": {}}))
        stack = {"pallets": [{"layers": [{"volumeCm3": 600000}]}], "limits": {"palletLengthCm": 100, "palletWidthCm": 100, "maxHeightCm": 100}}
        self.assertEqual(E.suggest_fill(stack), 0.6)


if __name__ == "__main__":
    unittest.main()
