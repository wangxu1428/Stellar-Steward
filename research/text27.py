"""CPU reference for eight constrained language-model tool calls."""
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import random
import time
if __package__:
    from .invest25 import ROLES,rank
else:
    from invest25 import ROLES,rank


ACTIONS=(0,25,9,85,170,240,250,255)
NAMES=('adaptive','industrial pivot','science pivot','forge','research',
       'save late','research then conserve','local only')
MENU={(t,b):[(ROLES.index(r),('local','cross','build').index(a))
             for r,a,*_ in rank(240-t,('peace','industry')[b])]
      for t in range(240) for b in (0,1)}


def state(i,*,hard=None):
    rng=random.Random(817230+i)
    r=rng.randint
    if hard is None:
        hard=i>=6144
    m,e,c,a=r(400,1800),r(0,1300),r(0,500),r(0,600)
    spare,slots=r(2,8),r(0,255)
    mi,ei,ci,base=r(10,32),r(4,18),r(3,12),r(25,90)
    size,start,d=(r(230,320),r(55,95),r(65,100)) if hard else (r(100,225),r(100,165),r(30,70))
    ai=r(3,7)
    goal=240*base+r(1600,4200)
    reserve=max(250,a+240*ai-12*d+r(350,1550))
    return (m,e,c,a,spare,slots,mi,ei,ci,base,size,start,d,ai,goal,reserve)


def execute(x,order):
    if type(order) is not int or not 0<=order<len(ACTIONS):
        raise ValueError('Unrecognized operator')
    m,e,c,a,p,v,mi,ei,ci,base,size,war,duration,ai,goal,reserve=x
    jobs=[0,0,0,0]
    pending=None
    built=spent=miss=total=level=sci=0
    for t in range(240):
        if t and t%24==0:
            p+=1
        if pending and t==pending[0]:
            jobs[pending[1]]+=1
            built+=int(pending[2]==2)
            pending=None
        w=war<=t<war+duration
        style=(ACTIONS[order]>>(2*(t//60)))&3
        mode=style==1 or (style!=2 and (w or a<100))
        if p and not pending:
            for role,action in MENU[t,mode]:
                if action and style==3:
                    continue
                if role==0 and ci<2*(jobs[0]+1):
                    continue
                if role==1 and mi+5*jobs[2]<6*(jobs[1]+1):
                    continue
                if action==2:
                    if m<600 or ei+5*jobs[3]<2*(built+1):
                        continue
                    m-=400
                    spent+=400
                else:
                    slot=1<<(role*2+action)
                    if not v&slot or (action==1 and e<250):
                        continue
                    v^=slot
                    if action==1:
                        e-=150
                        spent+=150
                if action:
                    pending=(t+(12 if action==2 else 2),role,action)
                else:
                    jobs[role]+=1
                p-=1
                break
        m+=mi+5*jobs[2]-6*jobs[1]
        c+=ci-2*jobs[0]
        e+=ei+5*jobs[3]-2*built
        a+=ai+3*jobs[1]-12*w
        if min(m,c,e,a)<0:
            miss+=1
            m,e,c,a=(max(k,0) for k in (m,e,c,a))
        flow=(base+4*jobs[0])*(100+2*min(level,10))//100
        total+=flow
        sci+=flow
        cost=900+3*max(size-100,0)+75*level
        if sci>=cost:
            level+=1
            sci-=cost
    return (a,total,miss,spent)


def label(i):
    x=state(i)
    results=[execute(x,j) for j in range(8)]
    wins=[a>=x[15] and pts>=x[14] and not missed for a,pts,missed,_ in results]
    return sum(int(w)<<j for j,w in enumerate(wins))


def batch():
    start=time.monotonic()
    with ProcessPoolExecutor(max_workers=8) as pool:
        raw=bytes(pool.map(label,range(8192),chunksize=32))
    return dict(count=len(raw),actions=8,seconds=time.monotonic()-start,
                sha=hashlib.sha256(raw).hexdigest(),labels=raw.hex())


if __name__=='__main__':
    print(json.dumps(batch()))
