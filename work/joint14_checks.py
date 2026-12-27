"""Counterexamples run on the generated country program and real fixture interpreter."""
from math import isclose
from modbuild import (FLOW14_RES, res, _la14_sequences, _la14_fields, LA14_OPEN_LABELS,
                      hz14_fixed, hz14_search, block)
from modsim import Run, parse

def verify_joint14():
    script=parse(block(hz14_fixed()+hz14_search()))
    executed=0
    common=dict(hzmarket=1,jed=0,jmega=0,jship=0,jmil=0,origin=9,yrunpriced=0,wara=0,warf=0,warc=0,
                yr1_ok=0,yr2_ok=0,yr1_start=0,yr2_start=0,yrduplicate=0,
                mvpair=0,mvmanual=0,mvknown=0,wlye=6,wlym=4,wlyf=6,py=3,pb=6)
    common.update({'laopen'+k:0 for k in LA14_OPEN_LABELS})
    common.update({'la'+str(i)+'_'+field:0 for i in _la14_sequences for field in _la14_fields})
    prices={r:1 for r in res}
    prices.update(alloys=4,rare_crystals=10,consumer_goods=2)
    def run(d=None,**kw):
        nonlocal executed
        values=common | kw
        state={'price_'+k:v for k,v in prices.items()}
        state.update(d or {})
        m={'sst_'+k:v for k,v in values.items()}
        m.update({'sst_plan_price_'+k:price for k,price in prices.items()})
        player=Run(**state)
        player.m=m.copy()
        player.execute(script)
        assert all(m[k]==player.m[k] for k in m)
        result={k[6:]:v for k,v in player.m.items() if k.startswith('sst_hz')}
        if result['ok']:
            assert result['pass']>=1 and result['why']==0
            assert all(result['min_'+k]>=-1e-6 for k in FLOW14_RES)
        else:
            assert result['pass']==0 and (result['why'] or result['block'])
        assert 0<=result['shipfit']<=result['pass']<=result['try']<=200
        executed+=1
        return result
    a=run()
    assert a['try']==a['pass']==1 and a['actions']==0
    assert run(origin=0)['block']==1
    assert run(yrunpriced=1)['try']==0
    # Only a single local 100-pop team is selected, even when eligible for
    # both roles. There is no second pool of costs or unemployment.
    a=run(dict(stock_minerals=144),laopena=1,laopenm=1)
    assert a['try']==3 and a['role']==1 and a['end_alloys']==72 and a['end_minerals']==0
    a=run(dict(stock_minerals=143),laopena=1,laopenm=1,hzmarket=0)
    assert a['role']==2 and a['end_minerals']==239 and a['end_alloys']==0
    a=run(dict(flow_minerals=4),laopena=1,hzmarket=0)
    assert a['pass']==1 and a['actions']==0
    # Lab, edicts and a megastructure never charge the old fleet choice again.
    fixed=dict(origin=1,wara=4,warf=3,warc=2,jed=1,paid=50,bill=2,overhead=1,
               jmega=1,mgalloys=40,mgfood=20,mgunity=2,mgreserve=10,
               jflalloys=9000,jflfood=8000,jflcrystals=7000)
    d=dict(stock_alloys=82,stock_unity=100,stock_trade=24,stock_food=44,stock_rare_crystals=16)
    x=run(d,**fixed)
    assert x['ok'] and all(x['end_'+k]==0 for k in ('alloys','unity','trade','food','rare_crystals'))
    assert run(d|{'stock_unity':99},**fixed)['month']==24
    assert run(d|{'stock_alloys':49},**fixed)['why']==1
    assert run(d|{'stock_rare_crystals':1},**fixed)['month']==3
    # Migration pays now, production starts at month one. Catalytic input
    # replaces minerals. Unknown eligibility does not get imputed.
    mv=dict(mvpair=1,mvmanual=1,mvknown=1,mve=14,mvu=2)
    d=dict(stock_energy=14,stock_unity=2,stock_food=144,is_catalytic_empire=True)
    x=run(d,**mv)
    assert x['build']==7 and x['end_food']==0 and x['end_energy']==x['end_unity']==0
    assert x['end_alloys']==72 and x['end_minerals']==0
    for f in ('mvknown','mvmanual','mvpair'):
        assert run(d,**(mv|{f:0}))['try']==1
    assert run(d|{'stock_energy':13},**mv)['build']==0
    # Build chain with two workers and a separate local vacancy. Mineral fees
    # paid now and once at completion of stage one. Each stage has its own
    # energy upkeep. Income starts the following month.
    chain=dict(la5_ok=1,la5_n1=2,la5_n2=2,la5_c1=20,la5_c2=13,la5_m1=2,la5_m2=5,la5_u1=1,la5_u2=2)
    d=dict(stock_minerals=33,stock_energy=60,flow_minerals=3)
    x=run(d,laopene=1,**chain)
    assert x['try']==4 and x['role']==4 and x['build']==5
    assert x['end_alloys']==19*6 and x['end_energy']==60+24*6-22-19*2
    assert x['end_minerals']==33+72-20-13+22*8-19*12
    assert run(d|{'stock_minerals':26},**chain)['build']==0
    assert run(d|{'stock_minerals':27},**chain)['build']==5
    # Test both immediate and last feasible sail date. In a cash squeeze a
    # productive chain can coexist with a funded late hull, not an early one.
    yard=dict(jmil=1,yr1_ok=1,yr1_id=3,yr1_arrive=120,yr1_start=4,yr1_n=2,yr1_over=1,yr1_a=80,yr1_f=0,yr1_c=0)
    x=run(dict(flow_alloys=20),**yard)
    assert x['yard']==1 and x['pay']==4 and x['arrival']==240 and x['end_alloys']==400
    assert x['count']==2 and x['over']==1 and x['try']==3 and x['shipfit']==1
    x=run(dict(stock_alloys=80),**yard)
    assert x['pay']==0 and x['yard']==1 and x['shipfit']==2
    assert run(dict(stock_alloys=79),hzmarket=0,**yard)['yard']==0
    x=run(dict(flow_alloys=19,stock_trade=96),**yard)
    assert x['pay']==4 and x['buy_alloys']==1 and x['bill']==4 and x['end_trade']==0
    assert run(dict(flow_alloys=19,stock_trade=95),**yard)['yard']==0
    alt=dict(yr2_ok=1,yr2_id=7,yr2_arrive=45,yr2_start=1,yr2_n=1,yr2_over=0,yr2_a=20,yr2_f=0,yr2_c=0)
    x=run(dict(stock_alloys=40),**yard,**alt)
    assert x['yard']==2 and x['count']==1 and x['id']==7 and x['try']==5
    x=run(dict(stock_alloys=40),yrduplicate=1,**yard,**alt)
    assert x['yard']==0 and x['try']==3
    # A combined solution can use a local vacancy, a parallel construction
    # chain and a ship purchase while maintaining quarterly replacement.
    x=run(d|dict(stock_alloys=4,stock_minerals=500,flow_alloys=17),laopena=1,**chain,**yard)
    assert x['role']==1 and x['build']==5 and x['yard']==1 and x['try']==12
    assert x['end_alloys']==4+24*(17+3)+19*6-80
    assert x['end_minerals']==500+72-33+22*8-19*12-24*6
    # Test a fractional net, prepayment, quantity limits and expiry.
    cases=[(dict(stock_trade=0,flow_trade=100,flow_alloys=-1),6,1),
           (dict(stock_trade=4,flow_alloys=-1),6,2),
           (dict(stock_trade=1000,flow_alloys=-100),5,1),
           (dict(stock_trade=1000,flow_alloys=-1,no_market=True),4,1),
           (dict(stock_influence=3,flow_influence=-.25),2,13)]
    for state,reason,month in cases:
        r=run(state)
        assert (r['why'],r['month'])==(reason,month),r
    x=run(dict(stock_trade=200,flow_alloys=-1.01))
    assert x['buy_alloys']==2 and x['bill']==8 and isclose(x['end_alloys'],23.76)
    return executed


if __name__=='__main__':print('Joint horizon checks',verify_joint14())
