import unittest
import numpy as np
from . import rank17,fit17,tech17,techpath17,portable17


class ResearchComparison(unittest.TestCase):
    def test_no_reward_features_or_baseline_change(self):
        plain=fit17.sample(tech17,np,256,18)
        timing=fit17.sample(techpath17,np,256,18)
        np.testing.assert_array_equal(plain[1],timing[1])
        np.testing.assert_array_equal(plain[2],timing[2])
        samples=rank17.training_pairs(np,plain,19)
        modified=rank17.training_pairs(np,(plain[0],plain[1]+12345,plain[2]),19)
        self.assertTrue(np.isfinite(samples[1]).all())
        np.testing.assert_array_equal(samples[0],modified[0])

    def test_cannot_pick_illegal_and_portable_agrees(self):
        sample=fit17.sample(tech17,np,128,103)
        x,y,_=sample
        model=fit17.fit(np,rank17.training_pairs(np,sample,104),seed=105,epochs=3,batch=64)
        legal=np.isfinite(y)
        choices=rank17.choose(np,model,x,legal)
        self.assertTrue(legal[np.arange(len(x)),choices].all())
        p={k:v.T.tolist() for k,v in model.items()}
        inputs=techpath17.encode(np,x).reshape(len(x),6,7)
        for i in range(24):
            cards={j:features.tolist() for j,features in enumerate(inputs[i]) if legal[i,j]}
            self.assertEqual(choices[i],portable17.choose(p,cards))
        legal[:]=False
        self.assertRaises(ValueError,rank17.choose,np,model,x,legal)
        legal[:,4]=True
        self.assertTrue((rank17.choose(np,model,x,legal)==4).all())
