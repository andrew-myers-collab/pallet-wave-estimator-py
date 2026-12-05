import unittest

from pallet_wave_estimator import estimator as E
from pallet_wave_estimator import stacking as S
from pallet_wave_estimator.jsnum import RangeError

LIM = {"palletLengthCm": 120, "palletWidthCm": 100, "maxHeightCm": 150, "maxWeightKg": 1000, "orientation": "upright"}
PIN = {"patterns": ["grid", "pinwheel"]}


def line(o, q, l, w, h, kg, item="DEMO-1"):
    return {"order": o, "item": item, "qty": q, "length": l, "width": w, "height": h, "weight": kg}


class PlanTests(unittest.TestCase):
    def test_grid_fit_picks_the_better_rotation(self):
        self.assertEqual(S.grid_fit(120, 100, 40, 30)["perLayer"], 9)
        g = S.grid_fit(120, 100, 50, 30)
        self.assertEqual(g["perLayer"], 8)
        self.assertEqual(g["caseL"], 30)

    def test_plan_case_upright(self):
        p = S.plan_case(40, 30, 25, 5, LIM)
        self.assertEqual((p["perLayer"], p["layersByHeight"], p["maxCases"]), (9, 6, 54))

    def test_weight_cap_limits_cases(self):
        p = S.plan_case(40, 30, 25, 200, LIM)
        self.assertEqual((p["maxCases"], p["perLayer"]), (5, 5))

    def test_orientation_any_uses_another_face(self):
        low = dict(LIM, maxHeightCm=100)
        self.assertIsNone(S.plan_case(20, 20, 110, 1, low))
        side = S.plan_case(20, 20, 110, 1, dict(low, orientation="any"))
        self.assertGreater(side["maxCases"], 0)
        self.assertEqual(side["verticalCm"], 20)

    def test_case_too_wide_gives_none(self):
        self.assertIsNone(S.plan_case(130, 110, 90, 60, LIM))


class EstimateTests(unittest.TestCase):
    def test_one_full_pallet_then_two(self):
        r1 = S.estimate([line("A", 54, 40, 30, 25, 5)], LIM)
        self.assertEqual(r1["totals"]["pallets"], 1)
        self.assertEqual(len(r1["pallets"][0]["layers"]), 6)
        self.assertEqual(r1["pallets"][0]["heightCm"], 150)
        r2 = S.estimate([line("A", 55, 40, 30, 25, 5)], LIM)
        self.assertEqual(r2["totals"]["pallets"], 2)
        self.assertEqual(r2["totals"]["placedCases"], 55)

    def test_every_case_is_accounted_for_and_limits_hold(self):
        lines = [line("A", 120, 40, 30, 25, 6.5, "X"), line("A", 60, 30, 20, 20, 3.2, "Y"), line("B", 400, 25, 20, 15, 2.1, "Z")]
        r = S.estimate(lines, LIM)
        self.assertEqual(r["totals"]["cases"], 580)
        self.assertEqual(r["totals"]["placedCases"] + r["totals"]["unplacedCases"], 580)
        for p in r["pallets"]:
            self.assertLessEqual(p["heightCm"], 150)
            self.assertLessEqual(p["weightKg"], 1000)

    def test_unplaceable_line_warns_and_is_not_placed(self):
        r = S.estimate([line("A", 3, 130, 110, 90, 60, "BIG")], LIM)
        self.assertEqual(r["totals"]["unplacedCases"], 3)
        self.assertEqual(r["unplacedLines"], [1])
        self.assertEqual(r["warnings"][0]["message"], "A / BIG: one case does not fit the pallet footprint, the stack height, or the weight limit. It is not placed.")

    def test_consolidation_lets_orders_share_a_pallet(self):
        lines = [line("A", 3, 40, 30, 25, 5), line("B", 3, 40, 30, 25, 5)]
        self.assertEqual(S.estimate(lines, LIM)["totals"]["pallets"], 2)
        shared = S.estimate(lines, LIM, {"consolidate": True})
        self.assertEqual(shared["totals"]["pallets"], 1)
        self.assertEqual(shared["pallets"][0]["orders"], ["A", "B"])

    def test_bad_limits_and_options_raise(self):
        with self.assertRaises(RangeError):
            S.estimate([], dict(LIM, maxHeightCm=0))
        with self.assertRaises(RangeError):
            S.estimate([], dict(LIM, orientation="side"))
        with self.assertRaises(RangeError):
            S.estimate([], LIM, {"patterns": ["spiral"]})

    def test_compare_uses_the_pooled_bound_when_consolidated(self):
        lines = [line("A", 1, 50, 50, 50, 1), line("B", 1, 50, 50, 50, 1)]
        cube_opts = {"usableVolumeCm3": 1530000, "maxWeightKg": 1000}
        stack = S.estimate(lines, LIM, {"consolidate": True})
        cmp = S.compare(E.estimate(S.placed_lines(lines, stack), cube_opts), stack)
        self.assertEqual((cmp["cubePallets"], cmp["layerPallets"], cmp["difference"]), (1, 1, 0))


class PinwheelTests(unittest.TestCase):
    def test_pinwheel_holds_ten_where_the_grid_holds_nine(self):
        self.assertEqual(S.pinwheel_count(120, 100, 40, 30), 10)
        g, p = S.plan_case(40, 30, 25, 1, LIM), S.plan_case(40, 30, 25, 1, LIM, PIN)
        self.assertEqual((g["perLayer"], p["perLayer"], p["pattern"]), (9, 10, "pinwheel"))

    def test_square_case_gains_nothing(self):
        for side in (20, 25, 30, 35, 40):
            self.assertEqual(S.pinwheel_count(120, 100, side, side), S.grid_fit(120, 100, side, side)["perLayer"])

    def test_pinwheel_is_off_by_default(self):
        lines = [line("A", 100, 40, 30, 25, 2)]
        off = S.estimate(lines, LIM)
        self.assertEqual(off["pallets"], S.estimate(lines, LIM, {"patterns": ["grid"]})["pallets"])
        self.assertTrue(all("pattern" not in l for p in off["pallets"] for l in p["layers"]))


class PackingTests(unittest.TestCase):
    @staticmethod
    def layer(h, kg):
        return {"order": "A", "item": "I" + str(h), "cases": 1, "heightCm": h, "weightKg": kg}

    def planted(self):
        return [self.layer(40, 8), self.layer(30, 4), self.layer(50, 9), self.layer(60, 2), self.layer(20, 4)]

    def test_best_fit_wins_the_planted_case(self):
        p = self.planted()
        self.assertEqual(len(S.pack_layers(p, 100, 1000)), 3)
        self.assertEqual(len(S.pack_layers(p, 100, 1000, "best")), 2)
        self.assertEqual(len(S.pack_refined(p, 100, 1000)), 2)

    def test_a_tie_keeps_first_fit(self):
        two = [self.layer(60, 5), self.layer(30, 9), self.layer(40, 1)]
        self.assertEqual(S.pack_refined(two, 100, 1000), S.pack_layers(two, 100, 1000))

    def test_heavy_layers_sit_low(self):
        for pallet in S.pack_layers(self.planted(), 100, 1000, "best"):
            weights = [l["weightKg"] for l in pallet]
            self.assertEqual(weights, sorted(weights, reverse=True))


class MixTests(unittest.TestCase):
    LIMITS = {"palletLengthCm": 120, "palletWidthCm": 100, "maxHeightCm": 150, "maxWeightKg": 1000}

    @staticmethod
    def mline(item, qty, h, wt=10):
        return {"order": "O1", "item": item, "qty": str(qty), "length": "40", "width": "30", "height": str(h), "weight": str(wt)}

    def test_mix_is_off_by_default(self):
        r = S.estimate([self.mline("A", 3, 25), self.mline("B", 4, 25.5)], self.LIMITS)
        self.assertEqual(len(r["pallets"][0]["layers"]), 2)
        self.assertFalse(any(w["type"] == "mixed" for w in r["warnings"]))

    def test_two_leftovers_merge(self):
        r = S.estimate([self.mline("A", 3, 25), self.mline("B", 4, 25.5)], self.LIMITS, {"mixLayers": True})
        layers = r["pallets"][0]["layers"]
        self.assertEqual((len(r["pallets"]), len(layers), layers[0]["cases"], layers[0]["heightCm"]), (1, 1, 7, 25.5))
        self.assertEqual([x["item"] for x in layers[0]["items"]], ["A", "B"])
        self.assertEqual([w["type"] for w in r["warnings"]], ["mixed"])

    def test_two_cm_difference_does_not_merge(self):
        r = S.estimate([self.mline("A", 3, 25), self.mline("B", 4, 27)], self.LIMITS, {"mixLayers": True})
        self.assertEqual(len(r["pallets"][0]["layers"]), 2)

    def test_cell_count_limit(self):
        r = S.estimate([self.mline("A", 5, 25), self.mline("B", 6, 25)], self.LIMITS, {"mixLayers": True})
        self.assertEqual(len(r["pallets"][0]["layers"]), 2)


if __name__ == "__main__":
    unittest.main()
