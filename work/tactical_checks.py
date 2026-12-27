"""Independent small oracles, native menu traversal and replay checks."""
from modsim import Run,ev,get,allv,flatten,plans,preview
from modbuild import pages,simdata,ranked_teams
from battle import gun,hit,layers,battle,Ship,frame,seed0,SEEDS,trials,run,DT,DAYS
import math, random
assert abs(hit(.9,.7,.2)-.4)<1e-6
assert hit(1.5,.3,.5)==1 and hit(.2,.8,.1)==0
assert abs(hit(1,1,0)-.1)<1e-6
assert gun('LARGE_MASS_DRIVER_1').dead==45 and gun('MISSILE_1').reach==100
assert frame('screen').tracking==.1 and frame('screen').aim<=40
assert frame('target').hp==(1200,1200,2400)
assert frame('m1').hp==(100,200,200) and frame('m1').ev==.63
assert frame('bio').hp==(80,80,308)
assert frame('m1').pattern=='orbit' and frame('kite').pattern=='maintain_distance'
assert abs(frame('m1').speed-7.2)<.0001
assert frame('f0').size==8 and frame('target').size==20
def trial(w,raw,hp,expected,harden=0):
    layers(hp,raw,gun(w),harden)
    assert max(abs(a-b) for a,b in zip(hp,expected))<.00001,(w,hp,expected)
trial('MISSILE_1',20,[50,15,200],[50,0,195])
trial('MISSILE_1',20,[50,15,200],[40,5,200],.5)
trial('MISSILE_1',20,[50,15,200],[30,15,200],1)
trial('SMALL_MASS_DRIVER_1',20,[15,2,200],[0,0,194])
trial('SMALL_RED_LASER',20,[0,15,100],[0,0,87.5])
trial('SMALL_DISRUPTOR_1',8,[30,30,30],[25,28,28])
trial('SMALL_DISRUPTOR_1',8,[30,30,30],[20,30,30],.5)
trial('ARC_EMITTER_2',1000,[500,500,1500],[500,500,500])
trial('POINT_DEFENCE_1',4,[0,3,3],[0,0,.5])
assert Ship('kite',0,0,0).step(Ship('gun',1,20,0),1)<0
assert Ship('m1',0,0,0).step(Ship('gun',1,20,0),1)==0
class Luck:
    def random(self):return 0
p=Ship('m1',0,0,0)
p.damage(120,gun('ARC_EMITTER_2'),Luck())
assert not p.exit and not p.attempt and p.hp[2]==80
p.damage(1,gun('ARC_EMITTER_2'),Luck())
assert p.exit and p.hp[2]==79
p=Ship('m1',0,0,0);p.hp[2]=10
p.damage(100,gun('ARC_EMITTER_2'),Luck())
assert not p.exit and not p.hp[2]
truce=battle(['f0'],['gun'],999,0,seed0,horizon=1)
assert truce['draw']==1 and truce['yard']==truce['alloys']==0 and 'first0' not in truce
events=0
for n,(groups,red,opening,hard) in trials.items():
    assert set(groups)==set(simdata[n])
    for k,team in groups.items():
        main=simdata[n][k]
        assert main['n']==len(team)
        assert main['cost']['alloys']==sum(plans[j].cost['alloys'] for j in team)
        assert main['cost']['food']==sum(plans[j].cost.get('food',0) for j in team)
        assert main['cost']['alloys']<=(660 if len(red)==6 else 1100)
        for rec in (main,main['slow']):
            assert rec['win']+rec['loss']+rec['draw']==SEEDS
            assert 0<=rec['dead0']+rec['exit0']<=len(team)+.011
            assert 0<=rec['dead1']+rec['exit1']<=len(red)+.011
            assert 0<=rec['pd0']<=rec['launched1'] and 0<=rec['pd1']<=rec['launched0']
            assert 0<=rec['alloys']<=rec['cost']['alloys'] and 0<=rec['food']<=rec['cost']['food']
            assert all(rec[j] is None or 0<rec[j]<=DAYS for j in ['first0','first1'])
            if len(set(team))==1:
                # Mean losses were rounded to two places. Reconstruct the integer count.
                kills=round(rec['dead0']*SEEDS)
                assert rec['alloys']==round(kills*plans[team[0]].cost['alloys']/SEEDS,2)
                assert rec['food']==round(kills*plans[team[0]].cost.get('food',0)/SEEDS,2)
            events+=SEEDS
assert events==3264
assert simdata['incoming']['screen']['pd0']>simdata['incoming']['m1']['pd0']==0
assert simdata['ambush']['f0']['win']>simdata['range']['f0']['win']
assert simdata['direct']['kite']['win']>simdata['direct']['kite']['slow']['win']
assert simdata['hard']['m3']['alloys']>simdata['range']['m3']['alloys']
# Deterministic live replays verify the table, not just its structure.
for n in ('incoming','range'):
    for back in (1,.5):
        for k in (('screen','escort') if n=='incoming' else ('f0','m3')):
            teams,foes,d,h=trials[n]
            runs=[battle(teams[k],foes,d,h,seed0+i,backoff=back) for i in range(SEEDS)]
            ref=simdata[n][k]
            if back!=1:ref=ref['slow']
            for stat in ('win','draw','loss','alloys','pd0','yard','exit1'):
                val=sum(x.get(stat,0) for x in runs)
                if stat not in ('win','draw','loss'):val=round(val/SEEDS,2)
                assert ref[stat]==val,(n,k,stat,val,ref[stat])
def runner(bio=False,**kwargs):
    alltech={t for p in plans.values() for t in p.req}
    return Run(**(dict(has_technology=alltech,country_uses_bio_ships=bio,uses_standard_ship_sizes=not bio,
        has_biogenesis_dlc=True,has_first_contact_dlc=True,stock_food=1800,stock_alloys=2000,flow_food=10,flow_alloys=30)|kwargs))
def test_page(n,expected,bio=False,**kwargs):
    r=runner(bio,**kwargs)
    i=pages[n]
    x=r.page(i)
    visible={get(o,'name')[9:] for o in allv(ev[i],'option') if get(o,'name').startswith('sst_view_') and r.test(get(o,'trigger'))}
    if expected is None:
        assert x['pick']==0 and not visible
    else:
        assert x['pick']>0 and ranked_teams[n][int(x['pick'])-1]==expected,(n,x)
        selected=set(trials[n][0][expected])
        assert visible==selected
        assert x['need']==math.ceil(max(simdata[n][expected]['alloys'],simdata[n][expected]['slow']['alloys']))
        r.choose(i,'sst_view_'+sorted(selected)[0])
        assert not r.d.get('designs')
    return x
for n in trials:
    assert test_page(n,None,stock_alloys=0)['eligible']>0
    assert test_page(n,None,has_technology=[])['eligible']==0
    test_page(n,None,uses_standard_ship_sizes=False)
assert test_page('incoming','screen',stock_alloys=648)['months']==0
test_page('incoming','m2',stock_alloys=647)
test_page('incoming','m2',stock_alloys=625)
test_page('incoming','m3',stock_alloys=624)
test_page('incoming',None,stock_alloys=615)
test_page('incoming','screen',stock_alloys=708,flow_alloys=-10)
test_page('incoming','biop',True)
test_page('incoming','bio',True,stock_food=1137)
test_page('incoming',None,True,stock_food=1049)
assert test_page('incoming','bio',True,stock_food=1137,flow_food=0)['months']==-1
assert test_page('incoming','bio',True,stock_food=1137,flow_food=10)['months']==16
test_page('ambush','f0')
test_page('ambush','kite',has_first_contact_dlc=False)
test_page('range','kite')
test_page('hard','kite')
test_page('direct','gun')
x=test_page('point','gun',flow_alloys=30)
assert x['months']==math.ceil(x['need']/30)
assert test_page('point','gun',flow_alloys=0)['months']==-1
for n in ('ambush','range','hard'):test_page(n,None,True)
# Independent exact dynamic programming over each locally available tier subset.
mix_count=0
for mask in range(8):
    tech={t for p in plans.values() for t in p.req if not t.startswith('tech_missiles_')}
    options=[]
    for j,(price,value) in enumerate([(110,120),(125,159),(154,210)]):
        if mask>>j&1:
            options.append((price,value))
            tech.add('tech_missiles_'+str(j+1))
    dp=[(0,0)]
    for b in range(1,5001):
        dp.append(max([dp[-1]]+[(dp[b-price][0]+score,dp[b-price][1]-price) for price,score in options if b>=price]))
    for b in list(range(0,701))+[1000,2345,3001,4999,5000]:
        r=runner(stock_alloys=b,has_technology=tech)
        q=r.page(227)
        ns=[q['count'+str(i)] for i in (1,2,3)]
        assert all(x>=0 and (not x or (mask>>j&1)) for j,x in enumerate(ns))
        assert sum(a*b0 for a,b0 in zip(ns,[110,125,154]))==q['spent']
        assert sum(a*b0 for a,b0 in zip(ns,[120,159,210]))==q['score']
        assert (q['score'],-q['spent'])==dp[b] and q['left']>=0,(mask,b,q,dp[b])
        assert abs(q['impact']-q['score']*.325)<.006
        mix_count+=1
z=runner(stock_alloys=355,flow_alloys=-20).page(227)
assert [z[k] for k in ['pool','count1','count2','count3','spent']]==[235,1,1,0,235]
assert runner(stock_alloys=234).page(227)['count1']==2
assert runner(stock_alloys=300).page(227)['count3']==1
assert runner(stock_alloys=1000,flow_alloys=-200).page(227)['score']==0
print('Tactics: exact mixed-budget cases',mix_count,'battle samples',events,'deterministic replays',8*SEEDS)
