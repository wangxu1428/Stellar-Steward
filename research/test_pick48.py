from types import SimpleNamespace
import unittest
import numpy as np
from . import dynamic28 as d
from .bench48 import reference_pick, run


class TestPick(unittest.TestCase):
    def test_exhaustive_and_broadcast(self):
        for dtype in [np.int8, np.int32, np.int64, np.uint32, np.uint64]:
            for upper in (0, 32, 64):
                menus = (np.arange(32) | upper).astype(dtype).reshape(32, 1)
                view = SimpleNamespace(cards=menus)
                orders = np.arange(4, dtype=dtype).reshape(1, 4)
                try:
                    expected = reference_pick(view, orders)
                except TypeError:
                    # The previous kernel rejects mixed uint64 and signed masks.
                    with self.assertRaises(TypeError):
                        d.pick(view, orders)
                else:
                    np.testing.assert_array_equal(d.pick(view, orders), expected, strict=True)

    def test_empty_negative_and_sparse(self):
        for menus in (np.array([], dtype=np.int64), np.arange(-128, 127, 3)):
            orders = np.arange(len(menus)) % 4
            view = SimpleNamespace(cards=menus)
            np.testing.assert_array_equal(d.pick(view, orders), reference_pick(view, orders),
                                          strict=True)
        self.assertFalse(d._PICK_TABLE.flags.writeable)

    def test_partial_construction_and_labels(self):
        fit = dict(offers={'0':1, '7':1, '31':1}, changes=3, war_span=[35],
                   gross_use=45, gap=11, alloy=28, science=126)
        result = run(fit, 8, 29, True, 1)
        self.assertEqual(result['windows'], 22)
