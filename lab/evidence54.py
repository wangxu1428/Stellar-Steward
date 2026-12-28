"""Bind archived ledger exceptions to their original lab quotes and event snapshots."""
from collections import defaultdict
from pathlib import Path
import argparse
import csv
import json
from .panel53 import export, BASE_DATES
from .export53 import fixed


def extract(path,archive):
    frozen,info,actual=export(path)
    for k,obj in [('forecast',frozen),('forecast.actual',actual)]:
        if json.loads((archive/(k+'.json')).read_bytes())!=obj:
            raise ValueError('panel drift')
    quotes=defaultdict(dict)
    hooks=defaultdict(list)
    dates={}
    seats=set()
    with path.open('rb') as stream:
        for line in stream:
            if b'SSTROW|1|ga25dr_c' in line:
                id_,payload=line.rstrip().split(b'SSTROW|1|ga25dr_c',1)[1].split(b'|pulse|')
                seat=int(id_)
                seats.add(seat)
                kind,*items=payload.decode().split('|')
                if kind=='BEGIN':
                    dates[seat]=items[0]
                elif kind=='P' and 'NA' not in items[1:3]:
                    quotes[seat,dates[seat]][items[0]]=list(map(fixed,items[1:3]))
            if b'SSTTRACE|ga25dr_c' in line:
                seat,date,event,*values=line.split(b'SSTTRACE|ga25dr_c',1)[1].decode().split('|')
                if date[5:7]=='05' and int(date[:4]) in BASE_DATES:
                    hooks[int(seat),int(date[:4])].append([date,event,*map(fixed,values[:4])])
    order=[(s,y) for y in BASE_DATES for s in sorted(seats) if [y,s] not in info['excluded']]
    result=[]
    for (s,y),(year,rows),flows in zip(order,frozen['rows'],actual,strict=True):
        if year!=y:
            raise ValueError('bad date')
        result.append(dict(seat=s,year=y,values=[v[:6]+[n] for v,n in zip(rows,flows,strict=True)],
                           events=hooks[s,y],prices=[quotes[s,f'{y}.{m:02}.01'] for m in (5,6)]))
    with (archive/'counterexamples.csv').open(encoding='utf-8-sig') as f:
        cases=[[int(r['panel']),int(r['year']),r['resource'],fixed(r['unexplained']),
                fixed(r['forecast_error'])] for r in csv.DictReader(f) if r['category']=='ledger']
    return dict(keys=frozen['keys'],panels=result,cases=cases)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('log','archive','out'):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    data=extract(a.log,a.archive)
    with a.out.open('x') as f:
        json.dump(data,f,separators=(',',':'))
