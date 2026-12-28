"""Read only aggregate numeric fields at prespecified dates from one lab panel."""
from collections import defaultdict
from pathlib import Path
from .export53 import fixed
from .observer import RESOURCES
import argparse
import json

BASE_DATES = (2220,2240,2260)
OFFSETS = (-3,-2,-1,0,1,3,6,12,24,60)


def export(path):
    keys=sorted(RESOURCES)
    series=defaultdict(dict)
    marker=b'SSTROW|1|ga25dr_c'
    valid=[b'BEGIN',b'CAL',b'META']+[b'R']*14+[b'P']*11+[b'END']
    current={}
    with path.open('rb') as f:
        for line in f:
            if marker not in line:
                continue
            label,raw=line.rstrip().split(marker,1)[1].split(b'|pulse|',1)
            seat=int(label)
            kind,*items=raw.split(b'|')
            if kind==b'BEGIN':
                if seat in current:
                    raise ValueError('nested frame')
                y,m,d=map(int,items[0].split(b'.'))
                if d!=1 or not 1<=m<=12:
                    raise ValueError('unexpected date')
                current[seat]=(y*12+m-1,[],{})
            month,kinds,rows=current[seat]
            kinds.append(kind)
            if kind==b'R':
                name=items[0].decode('ascii')
                if name in rows:
                    raise ValueError('repeated resource')
                rows[name]=[fixed(items[1].decode()),fixed(items[2].decode())]
            if kind==b'END':
                if month in series[seat]:
                    raise ValueError('repeated date')
                series[seat][month]=rows if kinds==valid and sorted(rows)==keys else None
                del current[seat]
    if current:
        raise ValueError('open frame')
    result=[]
    realized=[]
    missing=[]
    for year in BASE_DATES:
        for seat in sorted(series):
            start=year*12+4
            slots=[series[seat].get(start+i) for i in OFFSETS]
            if not all(slots):
                missing.append([year,seat])
                continue
            # The first four net rates are from the past or opening; only the
            # assessor reads the six future stocks. No IDs are exported.
            result.append([year,[[*[x[k][1] for x in slots[:4]],slots[3][k][0],
                                   *[x[k][0] for x in slots[4:]]] for k in keys]])
            realized.append([slots[4][k][1] for k in keys])
    return dict(keys=keys,rows=result,horizons=list(OFFSETS[4:])),dict(
        excluded=missing,frames=sum(map(len,series.values())),
        malformed=sum(r is None for s in series.values() for r in s.values())),realized


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('log',type=Path)
    p.add_argument('out',type=Path)
    opt=p.parse_args()
    data,metadata,realized=export(opt.log)
    with opt.out.open('x') as f:
        json.dump(data,f,separators=(',',':'))
    with opt.out.with_suffix('.actual.json').open('x') as f:
        json.dump(realized,f,separators=(',',':'))
    print(metadata)
