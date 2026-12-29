"""Tests."""

import unittest
from copy import deepcopy

from research.split60 import partition


def e(a, o, n):
    return {
        "authority": a,
        "origin": o,
        "stock": [n] * 8,
        "cash": [[n] * 18] * 2,
        "initial": [n] * 15,
        "net": [n] * 11,
        "traditions": n,
        "conversion": [n] * 8,
        "bonus": n,
        "vacancies": [n] * 8,
        "shipyards": n,
        "ship_wait": n,
        "site_wait": n,
        "starbases": n,
        "base_limit": n,
    }


class T(unittest.TestCase):
    def data(self):
        return {
            "main": {"empires": [e("a", "x", 1), e("a", "x", 2), e("b", "y", 3), e("c", "z", 4)]},
            "second": {"empires": [e("a", "x", 10)]},
            "later": object(),
            "last": object(),
        }

    def test_order_and_groups(self):
        d = self.data()
        x = partition(d)
        d["main"]["empires"].reverse()
        d["main"]["empires"] = [dict(reversed(list(z.items()))) for z in d["main"]["empires"]]
        self.assertEqual(partition(d), x)
        self.assertTrue(x["train"])
        self.assertTrue(x["validation"])

    def test_continuation_and_copy(self):
        d = self.data()
        d["later"] = object()
        d["last"] = [object()]
        x = partition(d)
        x["train"][0]["stock"][0] = 9
        self.assertNotEqual(d["main"]["empires"][0]["stock"][0], 9)

    def test_duplicates(self):
        d = self.data()
        d["second"]["empires"] = [dict(reversed(list(d["main"]["empires"][0].items())))]
        with self.assertRaises(ValueError):
            partition(d)
        d = self.data()
        d["main"]["empires"].append(deepcopy(d["main"]["empires"][0]))
        with self.assertRaises(ValueError):
            partition(d)

    def test_bad_data(self):
        for f in (
            lambda d: (d["main"].update(source="s"), d["second"].update(source="s")),
            lambda d: d["main"]["empires"][0].update(extra=1),
            lambda d: d["main"]["empires"][0].update(stock=float("nan")),
            lambda d: d["second"].update(empires="bad"),
        ):
            d = self.data()
            f(d)
            with self.assertRaises(ValueError):
                partition(d)


if __name__ == "__main__":
    unittest.main()
