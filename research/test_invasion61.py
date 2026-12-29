import ast
import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).with_name("invasion61.py")


class Invasion61Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ast.parse(SOURCE.read_text(encoding="utf-8"))
        try:
            import torch
        except ImportError:
            cls.t = None
            return
        cls.t = torch
        spec = importlib.util.spec_from_file_location("research.invasion61", SOURCE)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def test_alliance_success(self):
        if self.t is None:
            self.skipTest("torch unavailable; AST checked")
        t = self.t
        o = self.mod.invade(
            t.tensor([150]),
            t.tensor([[1, 1, 0]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([[2, 1, 1]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([1]),
            t.tensor([20]),
        )
        self.assertEqual(o[0].tolist(), [0])
        self.assertEqual(o[2].tolist(), [[0, 0, 0]])
        self.assertEqual(o[3].sum(1).tolist(), [150])

    def test_dead_target_and_empire(self):
        if self.t is None:
            self.skipTest("torch unavailable; AST checked")
        t = self.t
        o = self.mod.invade(
            t.tensor([250]),
            t.tensor([[100, 1, 1]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([[0, 1, 1]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([0]),
            t.tensor([10]),
        )
        self.assertEqual(o[2].tolist(), [[0, 1, 0]])
        self.assertEqual(o[1][0, 0].tolist(), 0)
        self.assertEqual(o[3][0, 0].tolist(), 0)

    def test_failure_last_system_and_growth(self):
        if self.t is None:
            self.skipTest("torch unavailable; AST checked")
        t = self.t
        o = self.mod.invade(
            t.tensor([250]),
            t.tensor([[1, 0, 0]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([[1, 0, 0]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([0]),
            t.tensor([20]),
        )
        self.assertEqual(o[0].tolist(), [170])
        self.assertEqual(o[2].tolist(), [[1, 0, 0]])
        self.assertEqual(o[1].tolist(), [[1, 0, 0]])

    def test_zero_hp_never_revives(self):
        if self.t is None:
            self.skipTest("torch unavailable; AST checked")
        t = self.t
        o = self.mod.invade(
            t.tensor([0]),
            t.tensor([[4, 0, 0]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([[1, 1, 1]]),
            t.tensor([[100, 100, 100]]),
            t.tensor([0]),
            t.tensor([50]),
        )
        self.assertEqual(o[0].tolist(), [0])
        self.assertEqual(o[1].tolist(), [[0, 0, 0]])
        self.assertEqual(o[2].tolist(), [[0, 0, 0]])


if __name__ == "__main__":
    unittest.main()
