"""Numerical unit and metamorphic tests. No game files or saved positions needed."""
from copy import deepcopy
import unittest
import torch
from .industrial56 import inputs,init,accounts,clear,pay,progress,staff,simulate,split,S,verify,month
from .production56 import close,convert,fund,payroll,capacity_ratio
from .markets56 import quotes,settle
from .planning56 import admit,start_ships,start_surface,preview


def sample(hive=False):
    f=torch.zeros(2,18,11,dtype=torch.long)
    f[0,0,0]=60
    f[0,1,1]=45
    f[0,2,2]=50
    f[1,4,1]=12
    f[0,4,4]=14
    f[0,5,8:]=10
    f[1,5,1 if hive else 3]=8
    if not hive:
        f[1,3,1]=12
        f[0,3,3]=18
        f[1,10,3]=8
    f[1,10,2]=25
    f[0,8,6]=16
    f[0,14,5]=4
    f[0,14,7]=22
    f[1,11,4]=2
    f[1,15,6]=16
    f[0,15,6]=8
    f[0,15,0]=8
    f*=S
    people=[300,400,500,0 if hive else 250,300,450,150,0,2100,400]
    x=[850*S]*8
    if hive:
        x[3]=-1
    return dict(authority='test',origin='test',stock=x,cash=f.tolist(),net=(f[0]-f[1]).sum(0).tolist(),
                initial=[1,15,50,3,sum(people),*people],traditions=0,
                conversion=[S//2,0,0,0,0,0,S//2,0],bonus=0,vacancies=[0]*8,
                shipyards=1,ship_wait=0,site_wait=0,starbases=1,base_limit=3)


def initialize(hive=False,label='full'):
    b=inputs([sample(hive)])
    s,f=init(b,[label])
    return b,s,f


class ForecastTests(unittest.TestCase):
    def test_exact_opening_and_mask(self):
        for hive in (True,False):
            b,s,f=initialize(hive)
            net,detail,ratio=accounts(b,s,s.stock,f)
            self.assertTrue(torch.equal(net,b.net))
            self.assertTrue(torch.all(ratio==S))
            self.assertEqual(int(detail[0,2 if hive else 1]),8*S)
            self.assertEqual(int(detail[0,1 if hive else 2]),0)

    def test_fail_closed(self):
        for k in ('history','gain','controller','counterfactual'):
            with self.assertRaises(ValueError):
                inputs([dict(sample(),**{k:1})])
        for k in ('cash','net','initial','stock','bonus','vacancies'):
            p=sample()
            if k=='cash':
                p['cash'][0][4][4]+=1
            elif k=='bonus':
                p[k]=7
            else:
                p[k][0]=-7
            with self.assertRaises(ValueError):
                inputs([p])

    def test_material_conservation(self):
        b,s,f=initialize()
        flow=payroll(b,s,f)
        flow[:,0,1,1]=0
        s.stock[:,1]=0
        first=fund(flow,s.stock,3,5)
        self.assertEqual(int(first),0)
        self.assertEqual(int(flow[:,:,3:5].sum()),0)
        s.stock[:,3]=0
        second=fund(flow,s.stock,5,6)
        self.assertEqual(int(second),0)
        self.assertEqual(int(flow[:,0,5].sum()),0)

    def test_partial_common_input(self):
        b,s,f=initialize()
        flow=payroll(b,s,f)
        flow[:,0,1,1]=0
        s.stock[:,1]=12*S
        first=fund(flow,s.stock,3,5)
        self.assertEqual(int(first),S//2)
        self.assertEqual(int(flow[:,1,3:5,1].sum()),12*S)
        self.assertEqual(int(flow[:,0,3,3]),9*S)
        self.assertEqual(int(flow[:,0,4,4]),7*S)

    def test_policy_is_not_new_trade(self):
        b,s,f=initialize()
        flow=b.cash.clone()
        flow[:,0,8,6]+=20*S
        flow[:,1,16,6]+=4*S
        self.assertEqual(int(convert(flow,b,f)),36*S)
        self.assertEqual(int(flow[:,0,15,0]),16*S)
        self.assertEqual(int((flow[:,0,:,6]-flow[:,1,:,6]).sum()),16*S)
        convert(flow,b,f)
        self.assertEqual(int(flow[:,0,15,6]),16*S)

    def test_execute_once(self):
        b,s,f=initialize()
        s.stock[:,1]=0
        delta=clear(b,s,s.stock,f)
        self.assertEqual(int(delta[0,1]),100*S)
        self.assertEqual(int(delta[0,6]),-130*S)
        self.assertEqual(int(delta[0,0]),0)
        ask,bid=quotes(s.book)
        self.assertTrue(torch.all(ask>bid))
        self.assertLess(int(bid[0,1]),130*S)
        self.assertGreater(int(ask[0,1]),130*S)
        s.stock.zero_()
        self.assertEqual(int(clear(b,s,s.stock,f).abs().sum()),0)

    def test_unpayable_bundle(self):
        stock=torch.tensor([[100,200],[400,299]])
        bill=torch.tensor([[99,201],[100,298]])
        left,ok,paid=settle(stock,bill)
        self.assertEqual(ok.tolist(),[False,True])
        self.assertTrue(torch.equal(left+paid,stock))
        self.assertTrue(torch.equal(left[0],stock[0]))

    def test_close_reports_unpaid_and_cap(self):
        wallet=torch.tensor([[1,12,3]])
        flow=torch.tensor([[-7,1,7]])
        end,gap,spill=close(wallet,flow,torch.tensor([[20,10,11]]))
        self.assertEqual(end.tolist(),[[0,10,10]])
        self.assertEqual(gap.tolist(),[[6,0,0]])
        self.assertEqual(spill.tolist(),[[0,3,0]])
        self.assertTrue(torch.equal(wallet+flow+gap-spill,end))

    def test_busy_gate_and_shared_ship_lane(self):
        b,s,f=initialize()
        s.ship_gate.fill_(1)
        s.outposts.fill_(2)
        before=s.stock.clone()
        start_ships(b,s,f,s.stock)
        self.assertTrue(torch.equal(before,s.stock))
        s.ship_gate.zero_()
        start_ships(b,s,f,s.stock)
        self.assertEqual(int(s.colony_start),1)
        self.assertEqual(int(s.fleet_start+s.support_start),0)
        charged=s.stock.clone()
        self.assertEqual(int(before[0,3]-charged[0,3]),200*S)
        for i in range(11):
            progress(s)
            start_ships(b,s,f,s.stock)
        self.assertTrue(torch.equal(charged,s.stock))
        self.assertEqual(int(s.worlds),1)
        progress(s)
        self.assertEqual(int(s.in_transit),1)
        for _ in range(29):
            progress(s)
        self.assertEqual(int(s.worlds),1)
        self.assertEqual(int(s.developing),1)
        progress(s)
        self.assertEqual(int(s.worlds),2)
        self.assertEqual(int(s.ships),0)

    def test_fleet_upkeep_only_after_completion(self):
        b,s,f=initialize(False,'fixed_support')
        start_ships(b,s,f,s.stock)
        self.assertEqual(int(s.fleet_start),1)
        cost=s.stock.clone()
        progress(s)
        self.assertEqual(int(s.ships),0)
        self.assertEqual(int(accounts(b,s,s.stock,f)[1][0,9]),2*S)
        progress(s)
        self.assertEqual(int(s.ships),1)
        self.assertEqual(int(s.naval_gain),5)
        self.assertTrue(torch.equal(s.stock,cost))
        self.assertGreater(int(accounts(b,s,s.stock,f)[1][0,9]),2*S)

    def test_activation_after_full_duration(self):
        b,s,f=initialize()
        fee=start_surface(b,s,f,s.stock)
        length=int(s.site_clock.max())
        self.assertGreater(int(fee),0)
        for _ in range(length-1):
            progress(s)
            self.assertEqual(int(start_surface(b,s,f,s.stock)),0)
        self.assertTrue(torch.equal(s.slots,b.jobs[:,:8]))
        progress(s)
        self.assertGreater(int(s.slots.sum()),int(b.jobs[:,:8].sum()))
        self.assertEqual(int(s.finished),1)

    def test_fixed_stock_perturbation(self):
        people=[sample(),sample(True)]
        reverse=simulate(people[::-1],14,device='cpu')
        left=simulate(people,14,device='cpu')
        self.assertTrue(torch.equal(left,reverse.flip(2)))
        perturbed=deepcopy(people)
        perturbed[0]['stock'][1]=0
        out=simulate(perturbed,14,device='cpu')
        self.assertTrue(torch.equal(out[:,:,1],left[:,:,1]))
        self.assertFalse(torch.equal(out[:,:,0],left[:,:,0]))
        self.assertTrue((split(out)['stock'][:,:,1,3]==-1).all())

    def test_prefix_and_order(self):
        short=simulate([sample()],7,device='cpu')
        long=simulate([sample()],16,('fixed_market','full'),device='cpu')
        self.assertTrue(torch.equal(short,long[1:,:7]))
        self.assertEqual(int(split(long)['trade'][0].abs().sum()),0)

    def test_detect_lost_ship(self):
        b,s,f=initialize()
        s.fleet_start+=1
        self.assertTrue(verify(b,s).any())

    def test_no_credit_from_unfunded_research(self):
        b,s,f=initialize()
        # A processor and its downstream lab must not fund each other solely
        # from their outputs. Neither has any of the required goods at open.
        b.cash.zero_()
        b.cash[:,1,3,1]=10*S
        b.cash[:,0,3,3]=10*S
        b.cash[:,1,5,3]=10*S
        b.cash[:,0,5,1]=10*S
        b.cash[:,0,5,8]=100*S
        b.pressure.zero_()
        s.stock.zero_()
        net,fields,ratio=accounts(b,s,s.stock,f)
        self.assertEqual(int(net[0,8]),0)
        self.assertEqual(int(fields[0,6]),0)

    def test_nonstandard_material_cannot_be_free(self):
        b,s,f=initialize()
        b.cash.zero_()
        b.cash[:,1,3,0]=S
        b.cash[:,0,3,3]=5*S
        b.pressure.zero_()
        s.stock.zero_()
        net,fields,ratio=accounts(b,s,s.stock,f)
        self.assertEqual(int(net[0,3]),0)

    def test_unserved_obligations_persist_in_record(self):
        b,s,f=initialize(False,'fixed_market')
        b.cash[:,1,14,0]=600*S
        for _ in range(3):
            month(b,s,f)
        self.assertGreater(int(s.unpaid[0,0]),0)
        self.assertGreater(int(s.consecutive[0,0]),1)

    def test_market_delays_but_does_not_hide_exhaustion(self):
        b,s,f=initialize()
        b.cash[:,1,14,0]=600*S
        energy_imports=0
        for _ in range(3):
            record,errors=month(b,s,f)
            self.assertFalse(errors.any())
            energy_imports+=int(split(record)['trade'][0,0])
        self.assertGreater(energy_imports,0)
        self.assertEqual(int(s.unpaid[0,0]),0)
        for _ in range(2):
            month(b,s,f)
        self.assertGreater(int(s.unpaid[0,0]),0)
        self.assertEqual(int(s.consecutive[0,0]),2)

    def test_frozen_quote_stays_fixed(self):
        b,s,f=initialize(False,'fixed_market')
        s.book.fill_(20000)
        before=s.book.clone()
        delta=clear(b,s,s.stock,f)
        self.assertTrue(torch.equal(s.book,before))
        self.assertEqual(int(delta.abs().sum()),0)

    def test_first_month_market_sees_current_orders(self):
        b,s,f=initialize()
        s.net.zero_()
        s.stock[:,1]=300*S
        s.stock[:,6]=800*S
        record,_=month(b,s,f)
        self.assertGreater(int(split(record)['trade'][0,1]),0)

    def test_only_open_yards_request_metal(self):
        b,s,f=initialize()
        s.outposts.fill_(2)
        s.ship_clock[0,0]=5
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),0)
        s.ship_clock.zero_()
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),200*S)
        start_ships(b,s,f,s.stock)
        self.assertEqual(int(s.colony_start),1)
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),0)

    def test_support_and_capacity_request(self):
        b,s,f=initialize()
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),100*S)
        f.support.fill_(True)
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),115*S)
        s.naval_gain.fill_(999)
        preview(b,s,f)
        self.assertEqual(int(s.ship_need),0)

    def test_liquidation_needs_real_emergency(self):
        b,s,f=initialize()
        s.stock[0,1]=0
        s.stock[0,6]=0
        delta=clear(b,s,s.stock,f)
        self.assertEqual(int(delta.abs().sum()),0)
        s.stock[0,0]=b.limit[0,0]
        self.assertLess(int(clear(b,s,s.stock,f)[0,0]),0)

    def test_multi_row_no_cross_financing(self):
        b=inputs([sample(),sample(),sample(True)])
        s,f=init(b,['full']*3)
        s.stock[:,1]=0
        s.stock[:,6]=torch.tensor([3000,0,850])*S
        delta=clear(b,s,s.stock,f)
        self.assertEqual(delta[:,1].tolist(),[1000*S,0,100*S])
        self.assertEqual(int(delta[1].abs().sum()),0)
        self.assertTrue(((s.stock+delta)>=0).all())
