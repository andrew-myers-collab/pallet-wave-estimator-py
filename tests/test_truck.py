import unittest

from pallet_wave_estimator import truck as T
from pallet_wave_estimator.jsnum import RangeError

TRUCK = {"lengthCm": 1600, "widthCm": 250, "payloadKg": 20000}
SMALL = {"lengthCm": 240, "widthCm": 120, "payloadKg": 10000}
FP = {"lengthCm": 120, "widthCm": 100}
ON = {"truckHeightCm": 250}


def pal(n, kg):
    return [{"weightKg": kg} for _ in range(n)]


def mk(height, weights):
    return [{"heightCm": height, "weightKg": w} for w in weights]


class FloorTests(unittest.TestCase):
    def test_floor_positions_pick_the_better_turn(self):
        f = T.floor_positions(1600, 250, 120, 100)
        self.assertEqual((f["positions"], f["turned"]), (32, True))
        self.assertEqual(T.floor_positions(1000, 100, 100, 100)["positions"], 10)

    def test_one_truck(self):
        r = T.estimate(pal(20, 500), TRUCK, FP, 20)
        self.assertEqual((r["trucks"], r["cargoKg"], r["tareKg"], r["grossKg"]), (1, 10000, 400, 10400))
        self.assertEqual(r["perTruck"][0]["pallets"], 20)

    def test_positions_limit(self):
        r = T.estimate(pal(40, 100), TRUCK, FP, 0)
        self.assertEqual((r["trucks"], r["limit"], r["lowerBound"]), (2, "positions", 2))
        self.assertEqual(sum(t["pallets"] for t in r["perTruck"]), 40)

    def test_weight_limit(self):
        r = T.estimate(pal(30, 900), TRUCK, FP, 0)
        self.assertEqual((r["trucks"], r["limit"]), (2, "weight"))
        self.assertTrue(all(t["weightKg"] <= 20000 for t in r["perTruck"]))

    def test_overweight_pallet_warns(self):
        r = T.estimate(pal(1, 25000), TRUCK, FP, 0)
        self.assertEqual((r["trucks"], r["warnings"][0]["type"]), (1, "overweight"))
        self.assertEqual(r["warnings"][0]["message"], "One pallet (25000 kg with tare) is heavier than the truck payload. It gets its own truck.")

    def test_pallet_larger_than_the_floor(self):
        r = T.estimate(pal(3, 10), {"lengthCm": 100, "widthCm": 100, "payloadKg": 1000}, FP, 0)
        self.assertEqual((r["positionsPerTruck"], r["trucks"], r["warnings"][0]["type"]), (0, 0, "no-fit"))

    def test_no_pallets_and_bad_inputs(self):
        r = T.estimate([], TRUCK, FP, 20)
        self.assertEqual((r["trucks"], r["lowerBound"]), (0, 0))
        with self.assertRaises(RangeError):
            T.estimate([], dict(TRUCK, lengthCm=0), FP, 0)
        with self.assertRaises(RangeError):
            T.estimate([], TRUCK, FP, -1)


class StackTests(unittest.TestCase):
    def test_four_pallets_form_two_pairs(self):
        p = mk(100, [400, 300, 200, 100])
        r = T.estimate(p, SMALL, FP, 20, ON)
        self.assertEqual((r["columns"], r["stackedPairs"], r["trucks"], r["grossKg"]), (2, 2, 1, 1080))
        self.assertEqual(r["perTruck"][0]["positionFillPct"], 100)
        self.assertEqual(T.estimate(p, SMALL, FP, 20)["trucks"], 2)

    def test_tall_pallets_stay_on_the_floor(self):
        r = T.estimate(mk(140, [100, 100, 100]), SMALL, FP, 20, ON)
        self.assertEqual((r["columns"], r["stackedPairs"], r["trucks"]), (3, 0, 2))

    def test_upper_pallet_weight_limit(self):
        r = T.estimate(mk(100, [700, 400, 100]), SMALL, FP, 20, ON)
        self.assertEqual((r["columns"], r["stackedPairs"], r["trucks"]), (2, 1, 1))
        self.assertEqual(T.estimate(mk(100, [600, 700]), SMALL, FP, 20, ON)["stackedPairs"], 0)

    def test_payload_limit_applies_to_each_column_and_truck(self):
        r = T.estimate(mk(100, [400, 300, 200, 100]), dict(SMALL, payloadKg=700), FP, 20, ON)
        self.assertEqual((r["columns"], r["stackedPairs"], r["trucks"]), (2, 2, 2))
        self.assertEqual([t["weightKg"] for t in r["perTruck"]], [640, 440])

    def test_stacking_off_without_a_height(self):
        r = T.estimate(mk(100, [500] * 20), TRUCK, FP, 20, {})
        self.assertNotIn("columns", r)

    def test_bad_stacking_inputs_raise(self):
        p = mk(100, [100])
        for bad in (0, -5, "abc", float("nan")):
            with self.assertRaises(RangeError, msg=str(bad)) as ctx:
                T.estimate(p, SMALL, FP, 0, {"truckHeightCm": bad})
            self.assertEqual(str(ctx.exception), "Truck height must be greater than 0.")
        with self.assertRaises(RangeError):
            T.estimate(p, SMALL, FP, 0, {"truckHeightCm": 250, "palletBaseCm": -1})
        with self.assertRaises(RangeError):
            T.estimate(p, SMALL, FP, 0, {"truckHeightCm": 250, "maxStackKg": 0})
        T.estimate(p, SMALL, FP, 0, {"truckHeightCm": 250, "palletBaseCm": 0})


class AxleTests(unittest.TestCase):
    SPEC = {"tractorTareKg": 7000, "steerMaxKg": 7000, "driveMaxKg": 11500, "ratioSteer": 0.3}

    @staticmethod
    def result(*weights):
        return {"perTruck": [{"truck": i + 1, "weightKg": w} for i, w in enumerate(weights)]}

    def test_split_adds_up(self):
        r = T.axle_check(self.result(5000, 8000), self.SPEC)
        self.assertEqual((r["grossKg"], r["truck"], r["steerKg"], r["driveKg"], r["ok"]), (15000, 2, 4500, 10500, True))
        self.assertEqual(r["warnings"], [])

    def test_steer_axle_over(self):
        r = T.axle_check(self.result(8000), dict(self.SPEC, ratioSteer=0.6))
        self.assertEqual((r["ok"], [w["type"] for w in r["warnings"]]), (False, ["steer-axle"]))

    def test_drive_axle_over(self):
        r = T.axle_check(self.result(9000), dict(self.SPEC, driveMaxKg=10000))
        self.assertEqual([w["type"] for w in r["warnings"]], ["drive-axle"])

    def test_no_spec_and_bad_spec(self):
        self.assertIsNone(T.axle_check(self.result(100), None))
        self.assertIsNone(T.axle_check({"perTruck": []}, self.SPEC))
        with self.assertRaises(RangeError):
            T.axle_check(self.result(100), dict(self.SPEC, ratioSteer=1.5))
        with self.assertRaises(RangeError):
            T.axle_check(self.result(100), {"tractorTareKg": 1})


if __name__ == "__main__":
    unittest.main()
