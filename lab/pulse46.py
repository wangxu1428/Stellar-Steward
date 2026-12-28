"""Align 4.6.2 timer substeps by record order, not the printed date of a Micro line."""
import json
import math
from pathlib import Path
from statistics import median
from .program import date,day


def intervals(lines):
    micros=[]
    prev=None
    for line in lines:
        fields=line.split()
        if len(fields)<2 or fields[1] not in ('Micro','Day'):
            continue
        if len(fields)!=3:
            raise ValueError('malformed timer row')
        stamp,kind,sec=fields
        k=day(stamp)
        ms=float(sec)*1000
        if not math.isfinite(ms) or ms<0:
            raise ValueError('invalid timer value')
        if kind=='Micro':
            micros.append((k,ms))
            continue
        if prev is not None:
            if k!=prev+1 or len(micros)!=10 or any(t not in (k-1,k) for t,_ in micros):
                raise ValueError('incomplete or misaligned Day')
            if abs(math.fsum(v for _,v in micros)-ms)>.012:
                raise ValueError('Micro total inconsistent with Day')
            yield k,ms,[v for _,v in micros]
        prev=k
        micros=[]


def measure(log,archives,first,stop):
    """Analyze complete 30-day windows with observed save dates from verified files."""
    lo,hi=day(first),day(stop)
    if not lo<hi or lo%30 or hi%30:
        raise ValueError('use a whole number of months')
    data={k:(ms,parts) for k,ms,parts in intervals(log) if lo<=k<hi}
    if len(data)!=hi-lo:
        raise ValueError('timer coverage')
    result=[]
    for k in range(lo,hi,30):
        seq=[data[j][0] for j in range(k,k+30)]
        result.append(dict(month=date(k),saved='autosave_'+date(k)+'.sav' in archives,
                           day1=seq[0],day2=seq[1],day3=seq[2],ordinary=median(seq[2:]),
                           total=math.fsum(seq),parts1=data[k][1],parts2=data[k+1][1]))
    return result


def paired(full,other):
    if len(full)!=len(other) or not full:
        raise ValueError('unpaired traces')
    diffs=[]
    for a,b in zip(full,other):
        if a['month']!=b['month']:
            raise ValueError('different calendar')
        diffs.append(dict(month=a['month'],saved_a=a['saved'],saved_b=b['saved'],
                          **{k:a[k]-b[k] for k in ('day1','day2','day3','ordinary','total')},
                          parts2=[x-y for x,y in zip(a['parts2'],b['parts2'],strict=True)]))
    return diffs


def run(folder,first,stop):
    session=json.loads((folder/'session.json').read_bytes())
    file,=folder.glob('gametimer*.tsv')
    return measure(file.read_text(encoding='utf-8-sig').splitlines(),session['saves'],first,stop)


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('first')
    p.add_argument('stop')
    args=p.parse_args()
    print(json.dumps(run(args.folder,args.first,args.stop),allow_nan=False))
