"""End-to-end selection, stop dates and quarterly backlog checks."""
from random import Random
from modbuild import (block,package11_steps,_mgdb,tech12_stats,tech12_numeric,fleet11_req,fleet11_calc,
                      fleet12_calc,duration12_steps,yard12_steps,_jresources,_f12masks)
from modsim import Run,parse,ev,get,flatten
from modcheck import expand_joint
from civil_checks import reachable
from fleet12_checks import verify_fleet12
from tech12_checks import verify_tech12
n_deep=verify_tech12()
n_reserve=verify_fleet12()
pages=set(range(801,804))|set(range(811,815))|set(range(821,825))
assert pages<=reachable(701)
for page in pages:
    body=list(expand_joint(get(ev[page],'immediate')))
    assert not any(k.startswith(('add_','set_country_flag','enable_','activate_','assign_','create_')) for k,_,_ in flatten(body))
old=parse(block(package11_steps()))
solver=parse(block(fleet12_calc()+package11_steps(True)))
fleet=parse(block(fleet11_calc()))
available={t for row in fleet11_req.values() for t in row}
def run(vars,prog,**kw):
    q=Run(**kw)
    q.m={'sst_'+k:v for k,v in vars.items()}
    q.execute(prog)
    return {k[4:]:v for k,v in q.m.items() if k.startswith('sst_')}
def scenario(s,ma,reserve,mode,u,maunity,pu,war=0,early=10000):
    r=Run(uses_standard_ship_sizes=True,has_first_contact_dlc=True,has_technology=available,stock_alloys=s,
          stock_food=1617,stock_rare_crystals=11,stock_unity=u,stock_trade=100)
    vals=dict(plan_months=60,plan_mode=2,jwar=war,jexposed=0,jburstdays=90,jearlya=early,jearlyf=1617,jearlyc=11,
              origin=1,pissues=0,warx=0,short=0,ward=0,effective=900,factor=1,
              plan_price_alloys=4,plan_price_rare_crystals=10,plan_price_food=1,
              end_alloys=3867,end_unity=u,end_food=1617,end_trade=100,end_rare_crystals=11,
              mgbest=2,mgvalue=1000,mgreserve=reserve,mgalloys=ma,mgunity=maunity,mgfood=0,
              pickset=1,paid=pu,bill=0,overhead=0,jbudget=1,rtfirst=0)
    r.m={'sst_'+k:v for k,v in vals.items()}|{'ssw_flmode':mode}
    r.execute(fleet)
    r.execute(old)
    first=(r.m['sst_flbest'],int(r.m['sst_jpack']))
    r.execute(solver)
    return first,{k[4:]:v for k,v in r.m.items() if k.startswith('sst_')}
base,x=scenario(784,627,21,5,993,268,573)
assert base==(20,3),base
assert (x['jpack'],x['jflbest'],x['jflalloys'],x['jswap'])==(7,19,125,1)
assert x['jbalance_alloys']==3115 and x['jbalance_unity']==152
rng=Random(12201)
n_pairs=0
changed=0
for case in range(192):
    w=rng.randrange(2)
    s,ma,buf,u,mu,pu,h=[rng.randrange(1,v) for v in (2000,1350,100,1500,800,800,2400)]
    base,x=scenario(s,ma,buf,rng.randrange(1,6),u,mu,pu,w,h)
    # Brute force non-ship charges and accessible fleet budget envelopes,
    # independent of the generated mask scoring/ledger.
    ok=[]
    for mask in range(8):
        project=bool(mask&4)
        charge=project*ma
        if (pu if mask&1 else 0)+project*mu>u:continue
        if charge+project*buf>s or (w and charge>h):continue
        if mask&2 and not x[f'f12_{mask}_best']:continue
        ok.append(mask)
    key=lambda m:(m.bit_count(),bool(m&2),bool(m&4),bool(m&1))
    win=max(ok,key=key)
    assert key(win)>=key(base[1])
    assert (x['jpack'],x['jfits'])==(win,len(ok)-1)
    assert x['jflbest']==(x[f'f12_{win}_best'] if win&2 else 0)
    assert x['jbalance_alloys']==3867-x['jflalloys']-bool(win&4)*ma
    assert x['jbalance_unity']==u-bool(win&4)*mu-bool(win&1)*pu
    assert x['jflalloys']+bool(win&4)*(ma+buf)<=s
    changed+=x['jswap']
    n_pairs+=1
assert changed>0
n_duration=0
dates=parse(block(duration12_steps()))
for H in [60,120,240]:
    for w in [0,1]:
        for it in range(96):
            buy=rng.randint(1,10)
            stock=rng.randint(0,700)
            flow=rng.randint(-14,12)
            quarter=w*rng.randint(1,70)
            start=rng.randint(0,stock)
            ship=rng.randint(0,start)
            def left(t,paid,burst):
                charges=min(H//3,t//3*(2 if burst else 1))*quarter
                return stock-start+flow*t+buy*min(paid,t)-charges
            net=left(H,H,False)
            half=left(H//2,H,True)
            y=run(dict(plan_months=H,jhalf=H//2,jbuy=buy,px_alloys=5,jwar=w,
                  pissues=int(net<0),warx=0,jbalance_alloys=net,jearlya=half+start,jflalloys=ship,
                  jmega=1,mgalloys=start-ship),dates)
            feasible=next((p for p in range(H+1) if left(H,p,False)>=0 and (not w or left(H//2,p,True)>=0)),None)
            assert y['odgate']==int(feasible is not None)
            if feasible is not None:
                assert y['odmax']==feasible and y['odreduce']==(H-feasible)*buy*5
                for burst in (False,True):
                    assert min(left(t,feasible,burst) for t in range(H+1))>=0
                if feasible:assert any(left(t,feasible-1,True)<0 for t in range(H+1))
            n_duration+=1
d=Run(flow_alloys=-1,stock_alloys=59,flow_trade=5,stock_trade=5,price_alloys=5,no_market=False)
test=d.page(803)
assert (test['jbuy'],test['odmax'],test['odleft'],test['odreduce'])==(1,1,0,295),test
n_yard=0
yard=parse(block(yard12_steps()))
for months in [60,120,240]:
    for speed in (0,0.75,1,1.35):
        for slots in (0,1,2,8):
            for days in (60,75,120,225,545):
                out=run(dict(jdays=days,warx=0,plan_months=months,end_energy=1000,quarters=months//3,py=3,pb=6,jhalf=months//2,
                    one=90*speed,jburstdays=slots*90*speed-2*days,jsteadyf=4,jsteadyc=5,
                    jearlyf=1,jearlyc=2,jsteadya=200,jearlya=100),yard,stock_alloys=100)
                backlog=0
                catch=0
                for q in range(1,months//6+1):
                    backlog=max(0,backlog+2*days-(slots+(q>=3))*90*speed)
                    if q==2:assert abs(out['ydinitial']-backlog)<1e-7
                    if q>=3 and not backlog and not catch:catch=q
                assert abs(out['ydnew']-backlog)<1e-7 and out['ydenergy']==1006-months
                if out['ydinitial']>0 and catch:assert out['ydrecover']==catch
                n_yard+=1
for mid in [39.84,50,60]:
    z=run(dict(jdays=75,warx=0,plan_months=60,end_energy=200,quarters=20,one=90,jburstdays=-60,py=3,pb=6,jhalf=30,
        jsteadyf=4,jsteadyc=5,jearlyf=1,jearlyc=2,jsteadya=200,jearlya=mid),yard,stock_alloys=600)
    assert (z['ydflag'],z['ydrecover'],z['ydinitial'],z['ydstay'],z['ydnew'])==(3 if mid<50 else 5,6,120,600,0)
    assert (z['ydwork'],z['ydpeople'],z['ydfeed'])==((4,100,24) if mid<50 else (0,0,0))
# Integrated events: no use of a speculative future yard, technology or order saving in the budget.
for war in [True,False]:
    r=Run(is_at_war=war,uses_standard_ship_sizes=True,stock_alloys=10660,stock_unity=6000,stock_rare_crystals=100,
        every_owned_starbase=[dict(modules={'shipyard':6})],every_owned_megastructure=[dict(is_megastructure_type='dyson_sphere_1')],
        has_technology=available|{v['tech'] for v in _mgdb.values()},has_first_contact_dlc=True,price_alloys=4,
        price_energy=1,flow_energy=100,flow_alloys=150,flow_food=150)
    r.m.update(ssw_plan_months=240)
    q=r.page(701)
    for p in (702,801,803):
        v=r.page(p)
        assert all(v[k]==q[k] for k in ('jpack','jflbest','jfits','jact'))
        if p==801 and v['jship']:r.choose(801,'sst_nav_'+str(811+_f12masks.index(int(v['jpack']))))
    assert r.page(802)['effective']==q['effective']
    if not war:
        assert (q['mgbest'],q['jpack'],q['jflalloys'])==(2,6,660),[(k,q[k]) for k in ('mgbest','jpack','jflalloys','mgreserve','mgvalue')]
print('Joint 12 verified',n_deep,n_reserve,n_pairs,n_duration,n_yard,'changes',changed)
