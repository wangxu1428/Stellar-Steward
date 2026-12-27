"""Hand-timed supply cases, independent daily simulation and CPU batch checks."""
from dataclasses import replace
import json
import random
import unittest

import numpy as np

if __package__:
    from .pressure14 import Scenario, ZERO, _pack, _scalar, _simulate, evaluate, run
else:
    from pressure14 import Scenario, ZERO, _pack, _scalar, _simulate, evaluate, run


def wallet(*, energy=0, food=0, alloys=0, crystals=0):
    return (0, energy*1000, food*1000, alloys*1000, crystals*1000, 0)


BASE = Scenario(ships=3, slots=2, build_days=4, outbound_days=7, reinforcement_days=5,
                stock=wallet(alloys=30), income=ZERO, cost=wallet(alloys=10),
                work_ship_days=1000, losses=((1, 3),), horizon_days=30)


class PressureTests(unittest.TestCase):
    def test_parallel_lanes_free_before_arrivals(self):
        # Contact day 7. Lose three at 8. Two launch at 12; the third
        # starts at 12 and launches at 16. Returns occur on days 17 and 21.
        x = evaluate(BASE)
        self.assertEqual((x["contact_day"], x["first_loss_day"], x["first_order_day"]), (7, 8, 8))
        self.assertEqual((x["first_launch_day"], x["first_return_day"], x["first_restored_day"]),
                         (12, 17, 21))
        self.assertEqual((x["active_days"], x["continuous_contact_days"], x["front_gap_days"]),
                         (14, 1, 9))
        self.assertEqual(x["work_processed"], 3*1 + 2*4 + 3*9)
        self.assertEqual(x["work_left"], 962)
        self.assertEqual((x["lane_wait_days"], x["stock_wait_days"]), (4, 0))
        self.assertEqual((x["destroyed"], x["started"], x["returned"], x["front"]), (3, 3, 3, 3))
        self.assertEqual(x["stock"], list(ZERO))

    def test_wait_for_request_queue_and_next_payday(self):
        row = replace(BASE, ships=2, build_days=5, outbound_days=3, reinforcement_days=2,
                      losses=((0, 2),), request_delay_days=5, queue_days=10,
                      stock=wallet(alloys=10), income=wallet(alloys=10), horizon_days=45)
        x = evaluate(row)
        # Released on day 8; first start 10, second can only start 30.
        self.assertEqual((x["first_lane_wait_day"], x["lane_wait_days"]), (8, 2))
        self.assertEqual((x["first_stock_wait_day"], x["stock_wait_days"]), (10, 20))
        self.assertEqual((x["first_launch_day"], x["first_return_day"], x["first_restored_day"]),
                         (15, 17, 37))
        self.assertEqual((x["front_gap_days"], x["active_days"], x["work_processed"]), (14, 28, 36))
        self.assertEqual(x["stock"], list(ZERO))

    def test_strategic_resource_stalls_whole_orders(self):
        row = replace(BASE, ships=2, build_days=10, outbound_days=0, reinforcement_days=10,
                      losses=((0, 2),), cost=wallet(alloys=30, food=20, crystals=1),
                      stock=wallet(alloys=100, food=50), income=wallet(crystals=1), horizon_days=45)
        x = evaluate(row)
        self.assertEqual((x["first_order_day"], x["first_launch_day"], x["first_return_day"]),
                         (30, 40, -1))
        self.assertEqual((x["unfunded_or_waiting"], x["building"], x["in_transit"]), (1, 0, 1))
        self.assertEqual((x["front"], x["work_processed"], x["unreplaced"]), (0, 0, 2))
        self.assertEqual(x["stock"], list(wallet(alloys=70, food=30)))

    def test_insolvency_stops_at_first_negative_boundary(self):
        row = replace(BASE, ships=2, outbound_days=20, losses=(), horizon_days=120,
                      stock=wallet(energy=7), income=wallet(energy=-3))
        x = evaluate(row)
        self.assertEqual((x["observed_until"], x["cash_failure_day"]), (90, 90))
        self.assertEqual(x["stock"], list(wallet(energy=-2)))
        self.assertEqual((x["active_days"], x["work_processed"]), (70, 140))
        self.assertEqual(evaluate(replace(row, outbound_days=100))["contact_day"], -1)

    def test_offset_waves_and_finite_work(self):
        row = replace(BASE, ships=2, slots=0, outbound_days=15, horizon_days=60, work_ship_days=5,
                      losses=((10, 2), (30, 1)), waves=((30, 7),))
        x = evaluate(row)
        # First five ship-days take three days. No work at offset 10, so
        # no losses then. The second assignment takes seven days on one ship.
        self.assertEqual((x["active_days"], x["continuous_contact_days"]), (10, 3))
        self.assertEqual((x["work_added"], x["work_processed"], x["work_left"]), (12, 12, 0))
        self.assertEqual((x["first_loss_day"], x["destroyed"], x["lane_wait_days"]), (45, 1, 15))
        self.assertEqual((x["started"], x["returned"], x["first_launch_day"]), (0, 0, -1))

    def test_clipped_losses_and_horizon(self):
        x = evaluate(replace(BASE, losses=((1, 1), (1, 7), (23, 3)), reinforcement_days=0,
                             horizon_days=16))
        self.assertEqual((x["destroyed"], x["returned"], x["first_restored_day"]), (3, 3, 16))
        x = evaluate(replace(BASE, outbound_days=31))
        self.assertEqual((x["contact_day"], x["front"], x["destroyed"], x["started"]), (-1, 0, 0, 0))
        self.assertEqual(x["work_left"], 1000)

    def test_day_grid_against_scalar(self):
        rng = random.Random(14)
        rows = [replace(BASE, slots=rng.randrange(5), ships=rng.randint(1, 20), horizon_days=123,
                        build_days=rng.randint(1, 40), outbound_days=rng.randrange(60),
                        reinforcement_days=rng.randrange(31), request_delay_days=rng.randrange(16),
                        queue_days=rng.randrange(31), income=wallet(alloys=rng.randrange(-5, 20)),
                        work_ship_days=rng.randrange(500), losses=((0, 3), (17, 6), (40, 11)),
                        waves=((40, 60), (60, 100))) for _ in range(50)]
        np.testing.assert_array_equal(_simulate(_pack(rows)), [_scalar(r) for r in rows])

    def test_input_and_json(self):
        for changes in (dict(slots=-1), dict(build_days=0), dict(reinforcement_days=-1),
                        dict(income=(0,)), dict(cost=wallet(alloys=-1)), dict(losses=((0, -1),)),
                        dict(work_ship_days=-1), dict(waves=((-1, 5),))):
            with self.assertRaises(ValueError):
                replace(BASE, **changes)
        result = run(130)
        self.assertEqual((result["device"], result["count"], result["errors"]), ("CPU", 130, 0))
        self.assertEqual(result["reference_rows"], 32)
        self.assertEqual(result["compared_fields"], 0)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False))["seed"], result["seed"])


if __name__ == "__main__":
    unittest.main()
