"""One-step progress and commissioning dates for continuously observed builds."""
from collections import Counter
from decimal import Decimal, ROUND_CEILING
from .invest25 import BUILD


def active(row):
    projects=row['queues']['projects']
    positions={}
    for p in projects or []:
        if (p['kind']!='planet_building' or p['subject'] not in BUILD.values()
                or p['planet_id'] is None or p['state']!='active'):
            continue
        key=(p['planet_id'],p['queue'],p['id'],p['subject'])
        if key in positions:
            raise ValueError('Ambiguous construction identity')
        positions[key]=Decimal(str(p['progress'])),Decimal(str(p['needed']))
    return positions


def predict(previous,current):
    """Estimate only from two consecutive active progress readings."""
    p,need=current
    if not 0<p<need:
        raise ValueError('Expected active project')
    base=Decimal(30)
    speed=base
    if previous is not None and previous[1]==need and 0<previous[0]<p:
        speed=p-previous[0]
    def project(rate):
        return min(p+rate,need),int(((need-p)/rate).to_integral_value(rounding=ROUND_CEILING))
    return project(base),project(speed)


def installed(row,key):
    for p in row['jobs']['planets'] or []:
        if p['planet_id']==key[0] and p['sites'] is not None:
            return p['sites'][key[-1]]
    return None


def evaluate(data):
    months=data['months']
    out=Counter()
    cases=[]
    for cid in months[0]['rows']:
        rows=[m['rows'][cid] for m in months]
        series=[active(row) for row in rows]
        for i in range(len(rows)-1):
            for key,cur in series[i].items():
                prev=series[i-1].get(key) if i else None
                old,new=predict(prev,cur)
                nxt=series[i+1].get(key)
                if nxt is not None and nxt[1]==cur[1] and nxt[0]>=cur[0]:
                    actual=nxt[0]
                elif (not nxt and rows[i+1]['queues']['projects'] is not None
                      and installed(rows[i],key) is not None
                      and installed(rows[i+1],key)==installed(rows[i],key)+1):
                    actual=cur[1]
                    out['installed']+=1
                else:
                    out['unresolved']+=1
                    continue
                out['checks']+=1
                for name,forecast in [('fixed',old),('adaptive',new)]:
                    error=abs(forecast[0]-actual)
                    out[name+'_absolute']+=float(error)
                    out[name+'_failed']+=int(error>Decimal('0.0001'))
                if old!=new:
                    cases.append(dict(country=cid,month=i,planet=key[0],project=key[2],
                                    before=float(cur[0]),fixed=float(old[0]),adjusted=float(new[0]),
                                    actual=float(actual),fixed_eta=old[1],adjusted_eta=new[1]))
    return dict(stats=dict(out),examples=cases)
