"""Tests for exchange61."""

import ast
import unittest
from pathlib import Path

try:
    import torch
except ImportError:
    torch = None
if torch is not None:
    from research.exchange61 import clear


class ExchangeTests(unittest.TestCase):
    @unittest.skipIf(torch is None, "torch unavailable; AST only")
    def test_pro_rata(self):
        c = torch.tensor([[0, 0, 40, 40, 0]], dtype=torch.int64)
        s = torch.tensor([[3, 3, 0, 0, 0]], dtype=torch.int64)
        b = torch.tensor([[0, 0, 2, 2, 0]], dtype=torch.int64)
        a = torch.tensor([[3, 3, 0, 0, 0]], dtype=torch.int64)
        cn, sn, pn, v, f = clear(
            c,
            s,
            b,
            a,
            torch.full_like(c, 100),
            torch.full_like(c, 10),
            torch.tensor([10]),
            10,
        )
        # Supply six exceeds demand four, so the next clearing price falls one tick.
        self.assertEqual((v.tolist(), pn.tolist(), f.tolist()), ([4], [9], [4]))
        self.assertEqual(sn.tolist(), [[1, 1, 2, 2, 0]])
        self.assertEqual(int(sn.sum()), int(s.sum()))
        self.assertEqual(int((c - cn).sum()), 4)

    @unittest.skipIf(torch is None, "torch unavailable; AST only")
    def test_no_counterparty(self):
        c = torch.full((1, 3), 20, dtype=torch.int64)
        s = torch.zeros_like(c)
        b = torch.ones_like(c)
        a = torch.zeros_like(c)
        cap = torch.full_like(c, 8)
        p = torch.tensor([7])
        cn, sn, pn, v, f = clear(c, s, b, a, cap, cap, p, 0)
        self.assertEqual((v.tolist(), f.tolist()), ([0], [0]))
        self.assertTrue(torch.equal(c, cn))
        self.assertTrue(torch.equal(s, sn))
        self.assertTrue(torch.equal(p, pn))

    @unittest.skipIf(torch is None, "torch unavailable; AST only")
    def test_limits_and_bad_inputs(self):
        c = torch.tensor([[10, 10, 0]])
        s = torch.tensor([[2, 0, 2]])
        b = torch.tensor([[9, 2, 0]])
        a = torch.tensor([[9, 0, 2]])
        cc = torch.tensor([[10, 10, 10]])
        cs = torch.tensor([[3, 1, 2]])
        p = torch.tensor([5])
        args = (c, s, b, a, cc, cs, p, 0)
        cn, sn, _, v, _ = clear(*args)
        self.assertEqual(v.tolist(), [2])
        self.assertEqual(sn.tolist(), [[3, 1, 0]])
        with self.assertRaises(ValueError):
            clear(*(x[:, :2] for x in args[:6]), p, 0)
        with self.assertRaises(TypeError):
            clear(*args[:6], torch.tensor([5.0]), 0)
        with self.assertRaises(ValueError):
            clear(*args[:7], 51)

    def test_ast(self):
        tr = ast.parse(Path("research/exchange61.py").read_text(encoding="utf-8"))
        self.assertIn(
            "clear", [n.name for n in tr.body if isinstance(n, ast.FunctionDef)]
        )
        at = [n.attr for n in ast.walk(tr) if isinstance(n, ast.Attribute)]
        self.assertNotIn("item", at)
        self.assertNotIn("sync", at)
        self.assertFalse(any(isinstance(n, (ast.For, ast.While)) for n in ast.walk(tr)))


if __name__ == "__main__":
    unittest.main()
