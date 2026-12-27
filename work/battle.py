"""Versioned test-range model. Runs on the maintainer's machine only.
Everything the real-time game does is a bounded table lookup and resource arithmetic.
The integrator and AI rules below are hypotheses, not a game-engine implementation.
"""
import random, re, math, statistics, json, hashlib
from collections import Counter
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache
from hulls import plans,cruiser
from shipdb import c,clean,braces,field,parts,weapons,var,hulls,assess
from versioncheck import home
defines=clean(c/'defines/00_defines.txt')
behaviors={field(s,'name'):s for s in clean(c/'ship_behaviors/01_standard_ship_behaviors.txt').split('ship_behavior = {')[1:]}
def get(s,k,v=var,default=0):
    x=field(s,k)
    return float(v.get(x,x)) if x else default
SCALE=get(defines,'SHIP_SPEED_SCALE')
MAXE=get(defines,'SHIP_MAX_EVASION')
THRESH=get(defines,'SHIP_DISENGAGE_HEALTH_THRESHOLD')
EXIT=get(defines,'SHIP_DISENGAGE_BASE_CHANCE')
CAP=get(defines,'SHIP_DISENGAGE_MAX_CHANCE')
NEAR=get(defines,'COMBAT_DESIRED_RANGE_MULT')
# Time and position model. A fifth of a day is a model step; expected time between
# triggers uses the CSV warmup and cooldown separately. Opening range is an input.
TICKS=10
DT=0.2
DAYS=120
SEEDS=32
seed0=426200
def hit(accuracy,evasion,tracking):
    return max(0,min(1,accuracy-max(0,min(MAXE,evasion)-tracking)))
def layers(hp,raw,gun,hard=0):
    """Absorb part of the incoming energy; overflow is restored to raw units."""
    assert 0<=hard<=1 and raw>=0
    for i,(pen,mult) in enumerate(((gun.sp,gun.sm),(gun.ap,gun.am))):
        if not hp[i] or raw<=0:continue
        intercept=raw*(1-max(0,pen-hard))
        if mult<=0:raw-=intercept;continue
        used=min(hp[i],intercept*mult)
        hp[i]=max(0,hp[i]-used)
        raw=max(0,raw-used/mult)
    used=min(hp[2],raw*gun.hm)
    hp[2]-=used
    return used
@dataclass(frozen=True)
class Gun:
    key:str; lo:float; hi:float; acc:float; track:float; reach:float; dead:float
    cd:float; early:float; late:float; sm:float; am:float; hm:float; sp:float; ap:float
    size:float; speed:float; ev:float; life:tuple; pd:bool; craft:bool
@lru_cache(None)
def gun(k):
    s,v=parts[k]
    if 'HANGAR' in k:
        a=lambda t,d=0:get(s,t,v,d)
        return Gun(k,a('min'),a('max'),a('accuracy'),a('tracking'),a('engagement_range'),0,
            a('cooldown'),0,0,a('shield_damage',1),a('armor_damage',1),a('hull_damage',1),a('shield_penetration'),0,0,
            a('speed')*SCALE,a('evasion'),(a('shield'),a('armor'),a('health')),False,True)
    row=weapons[k]
    n=lambda j:float(row[j])
    return Gun(k,n('min_damage'),n('max_damage'),n('accuracy'),n('tracking'),n('range'),get(s,'min_range',v),
        n('cooldown')/TICKS,n('min_windup')/TICKS,n('max_windup')/TICKS,n('shield_damage'),n('armor_damage'),n('hull_damage'),
        n('shield_penetration'),n('armor_penetration'),n('size_damage_factor'),n('missile_speed')*SCALE,n('missile_evasion'),
        tuple(n('missile_'+j) for j in ('shield','armor','health')),field(s,'size')=='point_defence',False)
def practice():
    # Non-importable, shielded test target. Keep all weapons and replace four of eight armor modules.
    hull,load,core=cruiser(False)
    for i in range(1,5):load['bow'][1]['MEDIUM_UTILITY_'+str(i)]='MEDIUM_SHIELD_1'
    assert assess(hull,load,core)[1]==30
    return hull,load,core
@dataclass(frozen=True)
class Frame:
    key:str; hp:tuple; speed:float; ev:float; size:float; slots:float
    tracking:float; acc:float; rate:float; reach:float; explosive:float
    aim:float; pattern:str; weapons:tuple; escape:float; build:float
@lru_cache(None)
def frame(k):
    hull,load,core=practice() if k=='target' else plans[k].stages[0]
    b=braces(hulls,hull)
    mod=Counter()
    gear=list(core)+[x for _,mount in load.values() for x in mount.values()]
    arm=[]
    behavior=''
    for name in gear:
        s,v=parts[name]
        if name in weapons or 'HANGAR' in name:arm.append(gun(name))
        if name=='SMALL_BIO_ARMOR_1':
            mod['ship_armor_add']+=float(var['@bio_ship_armor_s_1'])
            mod['ship_hull_add']+=float(var['@bio_ship_hull_s_1'])
        behavior=field(s,'ship_behavior') if 'COMBAT_COMPUTER' in name else behavior
        for key in ('ship_shield_add','ship_armor_add','ship_hull_add','ship_evasion_add','ship_evasion_mult',
                    'ship_tracking_add','ship_accuracy_add','ship_fire_rate_mult','ship_weapon_range_mult',
                    'weapon_type_explosive_weapon_damage_mult','ship_base_speed_mult','ship_speed_mult'):
            mod[key]+=get(s,key,v)
    m=behaviors[behavior]
    reach=1+mod['ship_weapon_range_mult']+get(b,'ship_weapon_range_mult')
    ranges=[g.reach*reach for g in arm if not g.pd]
    preferred=field(m,'preferred_attack_range')
    aim=NEAR*({'min':min,'max':max,'median':statistics.median}[preferred](ranges) if preferred in ('min','max','median') else float(preferred))
    if preferred=='median':aim=min(aim,min(ranges))
    return Frame(k,(mod['ship_shield_add'],mod['ship_armor_add'],get(b,'max_hitpoints')+mod['ship_hull_add']),
        get(b,'max_speed')*SCALE*(1+mod['ship_base_speed_mult'])*(1+mod['ship_speed_mult']),
        min(MAXE,(get(b,'ship_evasion_add')+mod['ship_evasion_add'])*(1+mod['ship_evasion_mult'])/100),
        get(b,'size_multiplier'),get(b,'fleet_slot_size'),mod['ship_tracking_add']/100,mod['ship_accuracy_add']/100,
        1+mod['ship_fire_rate_mult'],reach,1+mod['weapon_type_explosive_weapon_damage_mult'],aim,
        field(m,'attack_move_pattern'),tuple(arm),get(b,'combat_disengage_chance'),get(b,'base_buildtime'))
class Ship:
    def __init__(self,k,side,x,hard):
        self.spec=frame(k);self.side=side;self.x=x;self.hard=hard;self.hp=list(self.spec.hp)
        self.slots=[[g,0,None] for g in self.spec.weapons]
        self.launched=0;self.rebuild=0
        self.exit=False;self.attempt=False;self.lock=None
    def damage(self,raw,g,rng,escape=True):
        before=self.hp[2];mx=self.spec.hp[2]
        harm=layers(self.hp,raw,g,self.hard)
        # One neutral-space escape opportunity below threshold, before damage.
        if harm and 0<self.hp[2] and before<THRESH*mx and not self.attempt and escape:
            self.attempt=True
            self.exit=rng.random()<min(CAP,EXIT*self.spec.escape*harm/(THRESH*mx))
    def distance(self,t):return abs(self.x-t.x)
    def step(self,t,dt,backoff=1):
        f=self.spec;d=self.distance(t)
        if f.pattern=='stationary':return self.x
        # Orbit projected onto one axis. Only maintain_distance actively retreats here.
        gap=d-f.aim
        if gap<0 and f.pattern!='maintain_distance':return self.x
        v=f.speed*dt*(backoff if gap<0 else 1)
        return self.x+(1 if t.x>self.x else -1)*max(-v,min(v,gap))
class Round:
    def __init__(self,owner,g,t):
        self.owner=owner;self.g=g;self.target=t;self.x=owner.x;self.hp=list(g.life)
        self.ready=0;self.ev=g.ev;self.swaps=0
def lock(s,opp,rng):
    # Choose one current target, weighted toward nearby damaged hulls. Randomize equal choices.
    if s.lock in opp:return s.lock
    if len(opp)==1:s.lock=opp[0]
    else:s.lock=rng.choices(opp,[max(.1,1-.002*s.distance(t))*(1.5 if t.hp[2]<t.spec.hp[2]*.5 else 1) for t in opp])[0]
    return s.lock
def damage(g,s,t,rng):
    if rng.random()>=hit(g.acc+s.spec.acc,t.spec.ev,g.track+s.spec.tracking):return 0
    return rng.uniform(g.lo,g.hi)*(1+g.size*t.spec.size)*(s.spec.explosive if g.speed and not g.craft else 1)
def record(roster,side,field):
    return [s for s in roster if s.side==side and (s.exit if field=='exit' else s.hp[2]<=0)]
def battle(players,foes,distance,hard,seed,dt=DT,horizon=DAYS,escape=True,backoff=1):
    rng=random.Random(seed)
    team=[[Ship(k,i,distance*i,hard if i else 0) for k in group] for i,group in enumerate((players,foes))]
    roster=team[0]+team[1]
    clouds=[[],[]];logs=Counter()
    for tick in range(int(horizon/dt)):
        now=tick*dt
        if not team[0] or not team[1]:break
        live=team[0]+team[1]
        # Snapshot both teams first. In-flight ordnance is resolved after movement and PD.
        moves=[]
        for s in live:
            foes_now=team[1-s.side]
            t=lock(s,foes_now,rng)
            moves.append((s,s.step(t,dt,backoff)))
        for s,x in moves:s.x=x
        direct=[];arrivals=[];pds=[]
        for s in live:
            side=s.side;f=s.spec
            for mount in s.slots:
                g,ready,target=mount
                if now+1e-9<ready:continue
                if g.pd:
                    pds.append((s,mount));continue
                if target is None:
                    t=s.lock
                    if not g.dead<=s.distance(t)<=g.reach*f.reach:
                        t=next((z for z in team[1-side] if g.dead<=s.distance(z)<=g.reach*f.reach),None)
                        if t is None:continue
                    if g.craft:
                        src,ns=parts[g.key]
                        count=get(src,'count',ns)
                        airborne=sum(p.owner is s and p.g is g and p.hp[2]>0 for p in clouds[side])
                        if airborne<count and (s.launched<count or now>=s.rebuild):
                            clouds[side].append(Round(s,g,t))
                            s.launched+=1
                            s.rebuild=now+1/get(src,'regeneration_per_day',ns)
                            mount[1]=now+max(dt,get(src,'launch_time',ns)/TICKS)
                        continue
                    mount[2]=target=t
                    mount[1]=ready=now+rng.uniform(g.early,g.late)/f.rate
                    if ready>now+1e-9:continue
                mount[2]=None
                if target not in team[1-side] or not g.dead<=s.distance(target)<=g.reach*f.reach:continue
                mount[1]=ready+g.cd/f.rate
                if g.speed:
                    clouds[side].append(Round(s,g,target))
                    logs['launched'+str(side)]+=1
                else:direct.append((s,g,target))
        for side in (0,1):
            for p in clouds[side]:
                if p.g.craft and p.owner not in team[side]:p.hp[2]=0;continue
                if p.target not in team[1-side]:
                    other=min(team[1-side],key=lambda t:abs(t.x-p.x))
                    if not p.g.craft:
                        bound=float(weapons[p.g.key]['missile_retarget_range'])
                        if abs(other.x-p.x)>bound or rng.random()>=max(0,1-.35*p.swaps):p.hp[2]=0;continue
                        p.swaps+=1
                    p.target=other
                delta=p.target.x-p.x
                step=p.g.speed*dt
                p.x+=max(-step,min(step,delta))
                if abs(delta)<=step+(10 if p.g.craft else 0):arrivals.append(p)
        rng.shuffle(pds)
        for s,mount in pds:
            g=mount[0];side=s.side
            q=min((p for p in clouds[1-side] if p.hp[2]>0 and abs(p.x-s.x)<=g.reach*s.spec.reach),
                  key=lambda p:(p.g.craft!=('FLAK' in g.key),abs(s.x-p.x)),default=None)
            if q is None:continue
            mount[1]=now+(g.cd+rng.uniform(g.early,g.late))/s.spec.rate
            if rng.random()<hit(g.acc+s.spec.acc,q.ev,g.track+s.spec.tracking):
                layers(q.hp,rng.uniform(g.lo,g.hi),g)
                if q.hp[2]<=0:logs[('craft' if q.g.craft else 'pd')+str(side)]+=1
        for q in arrivals:
            if q.hp[2]<=0 or q.ready>now:continue
            direct.append((q.owner,q.g,q.target))
            if q.g.craft:q.ready=now+q.g.cd
            else:q.hp[2]=0
        for i in (0,1):clouds[i]=[p for p in clouds[i] if p.hp[2]>0]
        rng.shuffle(direct)
        for s,g,t in direct:
            if t.exit or t.hp[2]<=0:continue
            raw=damage(g,s,t,rng)
            if not raw:continue
            logs.setdefault('first'+str(s.side),round(now+dt,2))
            t.damage(raw,g,rng,escape)
        for i in (0,1):team[i]=[s for s in team[i] if s.hp[2]>0 and not s.exit]
    logs['win']=int(bool(team[0]) and not team[1])
    logs['loss']=int(bool(team[1]) and not team[0])
    logs['draw']=1-logs['win']-logs['loss']
    for i in (0,1):
        killed=record(roster,i,'kill');left=record(roster,i,'exit')
        logs['dead'+str(i)]=len(killed);logs['exit'+str(i)]=len(left)
        assert len(killed)+len(left)+len(team[i])==sum(s.side==i for s in roster)
        if i==0:
            logs['yard']=sum(s.spec.build for s in killed)
            for r in ('food','alloys'):logs[r]=sum(plans[s.spec.key].cost.get(r,0) for s in killed)
    return dict(logs)
# Team identifiers are independent of localized strings. Keep bioship and standard comparisons separate.
small={k:[k]*(660//int(plans[k].cost['alloys'])) for k in ['m1','m2','m3','kite','gun','screen','phase']}
small['escort']=['screen']*2+['m1']*4
small['mix']=['m3']*2+['m2']+['m1']*2
organic={k:[k]*5 for k in ['bio','biop']}
heavy={k:[k]*(1100//int(plans[k].cost['alloys'])) for k in ['f0','m3','phase','c0','kite']}
heavy['cover']=['screen']*2+['f0']*5
# 1100 - 216 - 865 = 19. Baseline and hardened target have identical firepower.
trials={
 'incoming':(small|organic,['m1']*6,120,0),
 'point':(small|organic,['screen']*6,120,0),
 'direct':(small|organic,['gun']*6,120,0),
 'ambush':(heavy,['target'],20,0),
 'range':(heavy,['target'],120,0),
 'hard':(heavy,['target'],120,.5)
}
def run(name,count=SEEDS,dt=DT,seed=seed0,backoff=1):
    teams,foes,distance,hard=trials[name]
    result={}
    for k,group in teams.items():
        scores=[battle(group,foes,distance,hard,seed+i,dt=dt,backoff=backoff) for i in range(count)]
        totals=Counter()
        for item in scores:totals.update(item)
        rec={j:totals[j] for j in ('win','draw','loss')}
        for j in ('dead0','dead1','exit0','exit1','pd0','pd1','launched0','launched1','alloys','food','yard','craft0'):
            rec[j]=round(totals[j]/count,2)
        for j in ('first0','first1'):
            vals=[s[j] for s in scores if j in s]
            rec[j]=round(statistics.median(vals),2) if vals else None
            rec['contact'+j[-1]]=len(vals)
        rec['n']=len(group)
        rec['cost']={r:sum(plans[g].cost.get(r,0) for g in group) for r in ('alloys','food')}
        result[k]=rec
    return name,result
def signature():
    h=hashlib.sha256()
    for file in ('battle.py','hulls.py','shipdb.py','fleet_inputs.py','baseline.json'):
        h.update((home/file).read_bytes().replace(b'\r\n',b'\n'))
    return h.hexdigest()
def read_results():
    d=json.loads((home/'trials.json').read_text(encoding='utf8'))
    assert d['signature']==signature() and d['samples']==SEEDS,'Re-run python -B battle.py after reviewing changed inputs'
    return d['results']
if __name__=='__main__':
    from concurrent.futures import ProcessPoolExecutor
    from versioncheck import check
    import sys,time
    check()
    now=time.monotonic()
    count=SEEDS if len(sys.argv)==1 else int(sys.argv[1])
    with ProcessPoolExecutor(max_workers=4) as pool:
        cases=list(trials)*2
        work=list(pool.map(run,cases,[count]*len(cases),[float(sys.argv[2]) if len(sys.argv)>2 else DT]*len(cases),
                      [seed0]*len(cases),[1]*len(trials)+[.5]*len(trials)))
        rows=dict(work[:len(trials)])
        for n,t in work[len(trials):]:
            for k,r in t.items():rows[n][k]['slow']=r
    for n,t in rows.items():print(n,[(k,r['win'],r['slow']['win'],r['alloys']) for k,r in t.items()])
    print('Battles',sum(map(len,rows.values()))*count*2,'seconds',round(time.monotonic()-now,1))
    if len(sys.argv)==1:
        (home/'trials.json').write_text(json.dumps(dict(signature=signature(),samples=SEEDS,results=rows),indent=1)+'\n',encoding='utf8')
