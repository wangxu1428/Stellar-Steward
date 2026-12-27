"""CPU-only checks. Run python -B research/test_ledger14.py or unittest."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

if __package__:
    from . import ledger14 as ledger
else:
    import ledger14 as ledger


def prefix_oracle(row):
    """Separate formula to catch errors in the incremental CPU reference.

    Enumerate dates, derive purchases by exact ceiling, then reconstruct the
    clipped path including trade. No calls to ledger's solver or CUDA code.
    """
    m1, start, finish_a, finish_b, mask = row[-5:]
    alloy, food, crystal = row[42:45]
    loss = (0, 0, food, alloy, crystal, 0)
    months = range(25)
    path = [[row[r] + t*row[r+6] - row[r+12] -
             (row[r+18] if t >= m1 else 0) -
             (row[r+24] if t >= start else 0) +
             max(0, t-finish_a)*row[r+30] + max(0, t-finish_b)*row[r+36] -
             (t//3)*loss[r] for r in range(6)] for t in months]
    q = [max(0, max(-(path[t][r] // (1000*t)) for t in range(1, 25)))
         for r in range(5)]
    bought = [min(q[r], row[45+r]) if mask & 2**r else 0 for r in range(5)]
    trade = sum(a*b for a, b in zip(bought, row[50:55]))
    flow = [v * 1000 for v in bought] + [-trade]
    final = [[v + t*flow[r] for r, v in enumerate(p)] for t, p in enumerate(path)]
    failures = [(t, r, -v) for t, state in enumerate(final)
                for r, v in enumerate(state) if v < 0]
    blocked = [f for f in failures if f[0] > 0 and f[1] < 5]
    pre = [(t, trade-p[5]) for t, p in enumerate(final[:-1]) if p[5] < trade]
    flag = int(min(final[0]) < 0)
    if any(not mask & 2**r for t, r, _ in blocked):
        flag += 2
    if any(mask & 2**r for t, r, _ in blocked):
        flag += 4
    if any(p[5] < 0 for p in final[1:]):
        flag += 8
    if pre:
        flag += 16
    empty = (-1, -1, 0)
    return (tuple(q + bought + final[-1] + [trade, flag]) +
            (failures[0] if failures else empty) +
            (pre[0] if pre else (-1, 0)) +
            (blocked[0] if blocked else empty))


class TestLedger(unittest.TestCase):
    def test_closed_form_against_binary_replay(self):
        for j, row in enumerate(ledger.scenarios(1024, seed=1243)):
            self.assertEqual(len(row), ledger.WIDTH)
            observed = ledger._reference(row)
            self.assertEqual(len(observed), ledger.OUT)
            self.assertEqual(prefix_oracle(row), observed, f"case {j}")

    def test_initial_charge_is_final(self):
        x = dict(ledger.traps())
        y = ledger.evaluate(x["future_cannot_pay"])
        self.assertEqual(y["reasons"], ["upfront"])
        self.assertEqual(y["first_short"], dict(month=0, resource="M", missing=1))
        self.assertEqual(y["required"]["M"], 0)
        self.assertEqual(ledger.evaluate(x["same_day_costs"])["first_short"],
                         y["first_short"])

    def test_earliest_even_when_last_balance_recovers(self):
        y = ledger.evaluate(dict(ledger.traps())["late_output"])
        self.assertEqual(y["required"]["A"], 2)
        self.assertEqual(y["end"]["A"], 21*9000 + 24*2000 - 8*3001)
        self.assertTrue(y["feasible"])

    def test_month_24_has_no_next_reserve(self):
        x = dict(ledger.traps())
        y = ledger.evaluate(x["last_month"])
        self.assertIsNone(y["first"])
        self.assertIsNone(y["first_reserve"])
        self.assertEqual(y["end"]["T"], 0)
        self.assertEqual(y["monthly_trade"], 1000)
        over = ledger.evaluate(x["over_by_one"])
        self.assertEqual(over["reasons"], ["order_cap"])
        self.assertEqual(over["required"]["A"], 2)
        self.assertEqual(over["orders"]["A"], 1)
        self.assertEqual(over["first_cut"], dict(month=24, resource="A", missing=1))

    def test_prepaid_even_if_income_recovers(self):
        y = ledger.evaluate(dict(ledger.traps())["cash_before_receipt"])
        self.assertEqual(y["first_reserve"], dict(month=0, resource="T", missing=1000))
        self.assertEqual(y["first"], 0)
        self.assertIsNone(y["first_short"])
        self.assertEqual(y["reasons"], ["trade_reserve"])

    def test_late_prepayment_after_trade_bills(self):
        y = ledger.evaluate(ledger.scenario(stock=(0, 0, 0, 0, 0, 1000),
                              income=(0, 0, 0, -1, 0, 1000), start=23,
                              reinforcement=(0, 0, 0, 0, 0, 1)))
        self.assertEqual(y["first_reserve"], dict(month=23, resource="T", missing=1))
        self.assertIsNone(y["first_short"])
        self.assertEqual(y["end"]["T"], 999)

    def test_quarterly_order_and_market_permissions(self):
        y = ledger.evaluate(ledger.scenario(loss=(6001, 3001, 1),
                            tradable=15, cap=(0, 0, 1, 3, 0),
                            stock=(0, 0, 0, 0, 0, 500000),
                            price=(1, 1, 225, 3005, 824)))
        self.assertEqual(y["required"], dict(M=0, E=0, F=2, A=3, C=1))
        self.assertEqual(y["orders"], dict(M=0, E=0, F=1, A=3, C=0))
        self.assertEqual(y["monthly_trade"], 225 + 3*3005)
        self.assertEqual(y["end"]["C"], -8)
        self.assertEqual(y["reasons"], ["untradable", "order_cap"])
        self.assertEqual(y["first_cut"], dict(month=3, resource="F", missing=1))
        self.assertEqual(y["first_short"], y["first_cut"])

    def test_two_delayed_projects_and_same_month_costs(self):
        y = ledger.evaluate(ledger.scenario(
            stock=(0, 0, 0, 0, 0, 100000), m1=4, start=4,
            build1=(12001, 0, 0, 0, 0, 0), reinforcement=(3999, 0, 0, 0, 0, 0),
            done0=0, done1=4, delta0=(1000, 0, 0, 0, 0, 0),
            delta1=(1000, -1200, 0, 0, 0, 500)))
        self.assertEqual(y["required"], dict(M=3, E=1, F=0, A=0, C=0))
        self.assertEqual(y["end"]["M"], 24000 + 20000 + 72000 - 16000)
        self.assertEqual(y["end"]["E"], 0)
        self.assertEqual(y["end"]["T"], 14000)

    def test_no_orders_even_if_market_closed(self):
        y = ledger.evaluate(ledger.scenario(tradable=0, done0=24, done1=30,
                            delta0=(-1, 0, 0, 0, 0, 0), delta1=(0, 0, -1, 0, 0, 0)))
        self.assertTrue(y["feasible"])
        self.assertEqual(y["monthly_trade"], 0)

    def test_large_integers(self):
        y = ledger.evaluate(dict(ledger.traps())["int64"])
        self.assertEqual(y["end"]["T"], -120000000000000000)
        self.assertEqual(y["first_short"]["month"], 1)
        self.assertEqual(y["first_reserve"]["month"], 0)
        self.assertEqual(y["reasons"], ["trade_negative", "trade_reserve"])

    def test_reject_invalid_contract(self):
        for args in (dict(stock=(0,)), dict(income=(0.2,)*6),
                     dict(tradable=32), dict(m1=6, done1=5), dict(start=25),
                     dict(cap=(1000001,)*5), dict(price=(0,)*5),
                     dict(build0=(-1,)*6), dict(loss=(0, 0, -1))):
            with self.assertRaises(ValueError):
                ledger.scenario(**args)
        with self.assertRaises(ValueError):
            ledger.run(0)

    def test_exec_standalone_json(self):
        source = Path(ledger.__file__).read_text(encoding="utf-8")
        buf = StringIO()
        with patch.object(sys, "argv", ["ledger14.py", "--count", "9"]), redirect_stdout(buf):
            exec(compile(source, "ledger14.py", "exec"), {"__name__": "__main__"})
        self.assertEqual(len(buf.getvalue().splitlines()), 1)
        result = json.loads(buf.getvalue())
        self.assertEqual(result["count"], 9)
        self.assertEqual(result["mode"], "reference_only")
        self.assertIsNone(result["errors"])
        self.assertEqual(result["compared_fields"], 0)


if __name__ == "__main__":
    unittest.main()
