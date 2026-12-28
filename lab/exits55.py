"""Detect interrupted queue items from identity continuity, independently of cash."""
import argparse
from pathlib import Path
import json
import lzma
import numpy as np
from .series54 import ARMS


def interrupted(start,end):
    def key(p):
        return tuple(p[k] for k in ('payer','queue','id','kind','subject','planet_id'))
    remaining={key(p) for p in end}
    leads={p['queue'] for p in start if p['position']==0 and key(p) in remaining}
    early=[p for p in start if key(p) not in remaining and p['needed'] and
           (p['progress'] or 0)*2<p['needed']]
    return bool(early) and all(p['queue_type']=='planet' and p['position']>0 and
                               p['queue'] in leads and p['progress']==0 for p in early)


def masks(checks):
    result=[]
    for name,tag in ARMS:
        data=json.loads((checks/(name+'-months25.json')).read_bytes())
        if data['run']!=tag or len(data['months'])!=241:
            raise ValueError('archive')
        months=data['months']
        arm=[]
        for t,u in zip(months,months[1:]):
            who=sorted(t['rows'],key=int)
            arm.append([interrupted(t['rows'][i]['queues']['projects'],
                                    u['rows'][i]['queues']['projects']) for i in who])
        result.append(arm)
    return np.array(result,dtype=np.uint8)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('checks',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args()
    with a.out.open('xb') as f:
        f.write(lzma.compress(masks(a.checks).tobytes()))
