import unittest
import torch
from .match56 import amounts,S


class RewardTests(unittest.TestCase):
    def test_candidates(self):
        self.assertEqual(amounts(torch.tensor([500*S])).tolist(),
                         [[1000*S,2000*S,5000*S,10000*S]])
        self.assertEqual(amounts(torch.tensor(0)).tolist(),[100*S,150*S,250*S,350*S])

    def test_rounding_and_timing(self):
        # Adjacent observed incomes for the same empire produce different branches.
        x=amounts(torch.tensor([16434513,16846691]))
        self.assertEqual(int(x[0,2]),2958*S)
        self.assertFalse((x[1]==2958*S).any())
        self.assertEqual(int(amounts(torch.tensor(12862887))[1]),1544*S)

    def test_vectorized_channels(self):
        x=torch.arange(48,dtype=torch.int64).reshape(2,3,4,2)*S
        y=amounts(x)
        self.assertEqual(tuple(y.shape),(2,3,4,2,4))
        self.assertTrue(torch.equal(y,amounts(x.cuda()).cpu()) if torch.cuda.is_available() else
                        torch.equal(y,torch.stack([amounts(t) for t in x])))
