"""Reconcile the generated country effect against independent dated cash curves."""
def verify_flow14():
    from math import ceil, isclose
    from random import Random
    from modbuild import (FLOW14_RES, FLOW14_CAP, FLOW14_REASONS, block, flow14_init,
                          flow14_reset, flow14_calc)
    from modsim import Run, parse
    init,reset,calc=(parse(block(fn())) for fn in (flow14_init,flow14_reset,flow14_calc))
    assert len(reset)==len(calc)==1
    assert set(FLOW14_CAP)==set(FLOW14_RES)-{'trade','influence','unity'}
    assert FLOW14_RES[0]=='alloys' and FLOW14_RES[-3:]==('trade','unity','influence')
    n=0
    seen=set()

    def execute(state=None, expected_reason=None, **overrides):
        nonlocal n
        n+=1
        d=dict(state or {})
        r=Run(**d)
        r.execute(init)
        declared=set(r.m)
        assert r.m['sst_qmarket']==0 and all(k.startswith('sst_q') for k in r.m)
        r.m.update({'sst_q'+k:v for k,v in overrides.items()})
        original=dict(r.m)
        r.execute(calc)
        assert set(r.m)==declared, set(r.m)-declared
        x={k[5:]:v for k,v in r.m.items() if k.startswith('sst_q')}
        assert all(x[k]==v for k,v in overrides.items())
        seen.add(x['why'])
        assert x['ok']==int(x['why']==0)
        if expected_reason is not None:
            assert x['why']==expected_reason,(n,x['why'],expected_reason)
        if expected_reason==7:
            return x

        def curve(asset):
            # Direct cumulative sum at each boundary, independently of
            # incrementally maintained rates and branches in the scripts.
            def field(k):
                return original['sst_q'+k+'_'+asset]
            def month(m):
                base=d.get('stock_'+asset,0)-field('now')
                base+=(d.get('flow_'+asset,0)+field('net'))*m
                base-=field('loss')*(m//3)
                for action in ('build','build2','move','yard'):
                    if m>=x[action+'_m']:
                        base-=field(action)
                for src,when in [('prod','finish_m'),('prod2','finish2_m'),('moveprod','move_m')]:
                    base+=field(src)*max(m-x[when],0)
                return base
            return [month(m) for m in range(25)]

        bill=0
        fail=[]
        for i,asset in enumerate([v for v in FLOW14_RES if v!='trade']+['trade']):
            raw=curve(asset)
            required=actual=0
            if asset in FLOW14_CAP and raw[0]>=0:
                required=max(0,max(ceil(-raw[m]/m) for m in range(1,25)))
                if x['market'] and not d.get('no_market') and d.get('price_'+asset,0)>0:
                    actual=min(required,FLOW14_CAP[asset])
                    bill+=actual*d['price_'+asset]
            assert (x['need_'+asset],x['buy_'+asset])==(required,actual),(n,asset,raw,x['need_'+asset])
            points=[(0,1,raw[0])]
            for m in range(1,25):
                if asset=='trade' and bill>0:
                    points.append((m,0,raw[m-1]-bill*m))
                points.append((m,1,raw[m]+m*(-bill if asset=='trade' else actual)))
            assert isclose(x['end_'+asset],points[-1][2],abs_tol=1e-6),(n,asset,'end')
            assert isclose(x['min_'+asset],min(p[2] for p in points),abs_tol=1e-6),(n,asset,'min',points,x['min_'+asset])
            for m,at_close,cash in points:
                if cash>=0:
                    continue
                reason=(1 if m==0 else (8 if at_close else 6) if asset=='trade' else
                        2 if asset not in FLOW14_CAP else 3 if not x['market'] else
                        4 if d.get('no_market') or d.get('price_'+asset,0)<=0 else 5)
                fail.append((m,at_close,i,FLOW14_RES.index(asset)+1,-cash,reason))
                break
        assert isclose(x['bill'],bill,abs_tol=1e-6)
        m,_,_,idx,gap,reason=min(fail) if fail else (-1,1,0,0,0,0)
        assert (x['month'],x['resource'],x['why'])==(m,idx,reason),(n,fail,x['month'],x['resource'],x['why'])
        assert isclose(x['gap'],gap,abs_tol=1e-6)
        r.execute(reset)
        for k,v in original.items():
            key=k[5:]
            if key.startswith(('build_', 'build2_', 'move_', 'yard_', 'prod_', 'prod2_', 'moveprod_', 'finish_', 'finish2_')):
                assert r.m[k]==0
            elif key=='market' or key.startswith(('now_', 'loss_', 'net_', 'stock_', 'flow_', 'price_')):
                assert r.m[k]==v
        return x

    execute({},0)
    execute(dict(stock_minerals=499,flow_minerals=600,stock_trade=2000,price_minerals=1),1,
            market=1,build_minerals=500)
    execute(dict(stock_influence=24,flow_influence=-1),0)
    execute(dict(stock_unity=240),2,now_unity=10,net_unity=-10)
    execute(dict(flow_alloys=-1,price_alloys=4,stock_trade=5000),3)
    execute(dict(flow_alloys=-1,price_alloys=4,no_market=True),4,market=1)
    execute(dict(flow_energy=-1),4,market=1)
    execute(dict(flow_alloys=-11,price_alloys=4,stock_trade=5000),5,market=1)
    x=execute(dict(stock_trade=40,stock_alloys=50,flow_trade=12,flow_alloys=-1,price_alloys=4),6,
              market=1,yard_m=4,yard_alloys=58,prod_alloys=2,finish_m=9,loss_alloys=8)
    assert (x['buy_alloys'],x['bill'],x['month'],x['gap'])==(5,20,4,4)
    execute(dict(flow_minerals=-1,price_minerals=2,flow_trade=100),6,market=1)
    execute(dict(stock_trade=10,flow_trade=-1),8)
    execute({},7,move_m=25)
    execute({},7,build2_m=2,finish2_m=1,prod2_alloys=30)
    execute({},7,move_m=.5)
    execute({},7,yard_m=-1)
    x=execute(dict(stock_minerals=500,stock_unity=100,stock_alloys=20),0,
              now_minerals=90,net_unity=-1,build_m=1,build_minerals=250,
              finish_m=4,prod_alloys=3,build2_m=5,build2_minerals=60,finish2_m=11,
              prod2_alloys=2,move_m=2,move_unity=25,moveprod_alloys=1,
              yard_m=7,yard_alloys=30,loss_alloys=2)
    assert x['end_alloys']==20+20*3+13*2+22-30-2*8 and x['end_unity']==51
    x=execute(dict(stock_minerals=20),0,build_m=24,build_minerals=20,finish_m=27,prod_alloys=999)
    assert x['end_alloys']==0
    x=execute(dict(stock_trade=5000,price_food=1.25),0,market=1,move_m=4,move_food=13,moveprod_food=20)
    assert x['buy_food']==4 and x['end_food']>0
    for resource,limit in FLOW14_CAP.items():
        d={'flow_'+resource:-limit,'price_'+resource:2,'stock_trade':10000}
        assert execute(d,0,market=1)['buy_'+resource]==limit
    rng=Random(240014)
    for _ in range(46):
        d=dict(stock_trade=rng.randrange(0,200),flow_trade=rng.randrange(-10,90))
        params=dict(market=rng.randrange(2),move_m=rng.randrange(25),yard_m=rng.randrange(25))
        for suffix in ('','2'):
            start=rng.randrange(25)
            params['build'+suffix+'_m']=start
            params['finish'+suffix+'_m']=start+rng.randrange(11)
        for key in rng.sample(list(FLOW14_RES),6):
            d['stock_'+key]=rng.randrange(0,500)
            d['flow_'+key]=rng.randrange(-72,60)/4
            d['price_'+key]=rng.randrange(0,18)/4
            for prefix in ('now','build','build2','move','yard','loss'):
                params[prefix+'_'+key]=rng.randrange(30)
            for prefix in ('net','prod','prod2','moveprod'):
                params[prefix+'_'+key]=rng.randrange(-12,24)/4
        execute(d,**params)
    assert seen==set(FLOW14_REASONS)
    return n


if __name__=='__main__':print('24-month flow cases',verify_flow14())
