"""Unknown cells may never turn into wins or losses on a held-out opening."""
import unittest
import numpy as np
from .score56 import check_labels,resource_metrics
from .test_industrial56 import sample


class Scope(unittest.TestCase):
    def setUp(self):
        self.people=[sample(),sample(True)]
        self.real=np.zeros((2,3,2,18),dtype=np.int64)
        self.real[:,:,1,3]=-1
        self.sectors=np.zeros((2,3,2,32),dtype=np.int64)

    def test_signed_and_missing(self):
        self.sectors[0,1,1,4:15]=-1
        self.sectors[0,1,1,15]=-1
        check_labels(self.people,self.real,self.sectors)
        self.real[0,-1,0]=-1
        check_labels(self.people,self.real,None)
        obs=self.real[...,:8]
        metrics=resource_metrics(np.zeros((3,2,8),dtype=np.int64),obs)
        self.assertEqual(metrics['n'],2*3*15-8)
        self.assertEqual(metrics['mae'],0)

    def test_partial_disappearance(self):
        for i,value in [(0,-1),(2,-1),(3,-2),(17,-1)]:
            altered=self.real.copy()
            altered[0,0,0,i]=value
            with self.assertRaises(ValueError):
                check_labels(self.people,altered,None)

    def test_hive_invented_consumption(self):
        self.real[0,1,1,11]=1
        with self.assertRaises(ValueError):
            check_labels(self.people,self.real,None)

    def test_partial_payroll_is_not_complete(self):
        self.sectors[0,0,1,11]=-1
        with self.assertRaises(ValueError):
            check_labels(self.people,self.real,self.sectors)
