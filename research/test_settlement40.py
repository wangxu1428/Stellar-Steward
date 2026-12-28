import unittest
import numpy as np
from . import dynamic28 as sim

FIT=dict(offers={"0":1,"3":1,"31":2},changes=4,war_span=[35],
         gross_use=45,alloy=28,science=126)


class Settlement(unittest.TestCase):
    def test_six_month_windows(self):
        s,t,ts=sim.prepare(dict(FIT,gap=6),1,40001)
        t=t._replace(menus=t.menus*0,onset=t.onset*0+999)
        end=sim.play((s,t,ts),lambda v: np.ones(1,dtype=int))[0]
        self.assertEqual(int((end.alloy-s.alloy-240*s.forge)[0]),13338)

    def test_monthly_schedules(self):
        for gap in (1,5,6,11,12,13,21,22,60):
            s,t,ts=sim.prepare(dict(FIT,gap=gap),64,40000+gap,True)
            a,r,short=s.alloy,s.research,s.short
            forge,lab=s.forge,s.lab
            due={}
            for i,m in enumerate(ts):
                v=sim.see(s,t,i,m)
                order=(np.arange(64)+i)%4
                cards=sim.pick(v,order)
                due[m+12]=order%2
                stop=(ts+(240,))[i+1]
                s=sim.advance(v,order,stop-m,t)
                for k in range(m,stop):
                    war=(t.onset<=k)&(k<t.onset+t.duration)
                    a=a+forge-war*t.demand
                    short=short+np.maximum(-a,0)
                    a=np.maximum(0,a)
                    r=r+lab
                    if k+1 in due:
                        forge=forge+3*due[k+1]
                        lab=lab+4*(1-due[k+1])
                forge=forge+2*(cards==4)+(cards==8)+4*(cards==16)
                lab=lab+5*(cards==1)+7*(cards==2)
                for got,want in zip((s.alloy,s.research,s.short,s.forge,s.lab),
                                    (a,r,short,forge,lab),strict=True):
                    np.testing.assert_array_equal(got,want)
