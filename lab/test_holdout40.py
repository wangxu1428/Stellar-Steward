import unittest
from .holdout40 import predict, evaluate


class Holdout(unittest.TestCase):
    def test_excludes_reuse_and_other_versions(self):
        spec=dict(build="v",seed="s",gap=22,order="FL")
        source=dict(sha=["a","b"],other="LF",spec=spec,net_during=[22]*6)
        plan=predict(source,63)
        self.assertEqual(plan["scaled"],[63]*6)
        test=dict(source,sha=["c","d"],spec=dict(spec,gap=63),
                  employment={"11":[[150,60],[150,60]],"12":[[250,60],[150,160]],
                              "75":[[250,160],[250,160]]},
                  net_during=[60]*6,alloy_stock_delta=60.5,initial_stock_delta=.5)
        self.assertEqual(evaluate(plan,test)["stock_minus_flow"],0)
        for bad in (dict(test,sha=["a","c"]),dict(test,spec=dict(test["spec"],build="other")),
                    dict(test,other="control"),dict(test,employment={"11":[[150,60],[150,59]]})):
            with self.assertRaises(ValueError):
                evaluate(plan,bad)
        with self.assertRaises(ValueError):
            predict(source,22)
