"""No model weights or GPU required for the settlement regressions."""
import unittest

import numpy as np
from . import rule27, sandbox25, text27 as ref


class ToolSettlement(unittest.TestCase):
    def test_frozen_retry(self):
        x=[1707,593,198,19,2,51,21,14,8,60,214,131,69,5,17957,1136]
        a,b=rule27.play(x)['attempts']
        self.assertEqual((a['alloys'],a['verified']),(934,False))
        self.assertEqual((b['alloys'],b['science'],b['verified']),(1507,18111,True))
        x[-1]=900
        self.assertEqual(len(rule27.play(x)['attempts']),1)
        x[-2]=19000
        self.assertEqual(rule27.play(x)['attempts'][1]['operator'],'research')
        x[5]=256
        with self.assertRaises(ValueError):
            rule27.play(x)

    def test_frozen_state_each_action(self):
        rows=[(ref.state(i),a) for i in (0,11,305,4095,4096,5103,6143,6144,7777,8191)
              for a in range(len(ref.ACTIONS))]
        states=np.array([x[:14] for x,_ in rows],dtype=np.int32).T
        plans=np.array([ref.ACTIONS[i] for _,i in rows],dtype=np.int32)
        y=sandbox25.simulate(states,plans=plans)
        for k,(x,i) in enumerate(rows):
            self.assertEqual(ref.execute(x,i),(y[3,k],y[18,k],y[12,k],400*y[13,k]+150*y[14,k]))

    def test_bad_action(self):
        for value in (-1,8,None,True,1.0,'A'):
            with self.assertRaises(ValueError):
                ref.execute(ref.state(0),value)

    def test_split(self):
        self.assertEqual(len(set(ref.state(i) for i in range(8192))),8192)
        self.assertLessEqual(ref.state(6143)[10],225)
        self.assertGreaterEqual(ref.state(6144)[10],230)
        self.assertLessEqual(ref.state(6144)[11],95)

    def test_labels_are_verified(self):
        for i in (714,999,7151,8050):
            x=ref.state(i)
            mask=ref.label(i)
            for a in range(len(ref.ACTIONS)):
                alloy,research,short,_=ref.execute(x,a)
                self.assertEqual(bool(mask & (1<<a)),not short and research>=x[-2] and alloy>=x[-1])
