"""Export restart openings and masked month-end histories for ga25dr."""
from hashlib import sha256
import argparse
import json
import lzma
from pathlib import Path
import numpy as np
from .controls56 import EXTRA
from .industry56 import pack
from .windows56 import opening,plan,read_log,roster,write
from .forensic56 import source
from .starts56 import environment,prices
from .doctrine56 import seats

YEARS=(2210,2230,2250)
COUNTS=(240,240,120)
OPENING_MONTHS=120


def unpack(payload,arms=3):
    """Decode industry56.pack, restoring delta encoded months."""
    raw=lzma.decompress(payload)
    divisor=18*arms*11*8
    if not raw or len(raw)%divisor:
        raise ValueError('packed label size')
    months=len(raw)//divisor
    delta=np.frombuffer(raw,dtype='<i8').reshape(18,arms,11,months).transpose(1,3,2,0).copy()
    # industry56.pack stores the first month as a delta from zero too.
    return np.cumsum(delta,axis=1)


def _external_anchor(external,ids,arm=0,month=119):
    """Return a sorted control row in the caller's original roster order."""
    ordered=sorted(ids)
    row=external[arm,month]
    if row.shape[0]!=len(ordered):
        raise ValueError('external anchor shape')
    return np.asarray([row[ordered.index(cid)] for cid in ids]).copy()


def _validate_external_boundary(year,opening_months,external_months,log_first):
    first=year*12+1
    last=first+opening_months-1
    external_last=year*12+external_months-120
    if opening_months<=0 or external_months<120 or last!=external_last or log_first!=last+1:
        raise ValueError('external/log month boundary')


def _verify_anchor(stream,ids,state,year,witness=None):
    index=year*12
    for j,cid in enumerate(sorted(ids)):
        row=witness[ids.index(cid)] if witness is not None else stream.get((index,ids.index(cid)))
        if row is None:
            raise ValueError('missing opening month-end pulse')
        for k,value in enumerate(state[j]['stock']):
            if value>=0 and row[k]!=value:
                raise ValueError('opening inventory disagrees with pulse')


def _window(ids,stream,year,count,state):
    ordered=sorted(ids)
    out=np.full((count,len(ordered),18),-1,dtype='<i8')
    for t in range(count):
        for j,cid in enumerate(ordered):
            row=stream.get((year*12+t+1,ids.index(cid)))
            if row is None:
                continue
            out[t,j]=row
            for k,value in enumerate(state[j]['stock']):
                if value<0:
                    out[t,j,k]=-1
                    out[t,j,k+8]=0
    return out


def _opening_path(node,long,year):
    date=f'{year}.01.01'
    if year==2210:
        return node/'profiles'/'ga25dr'/'monthly'/f'autosave_{date}.sav'
    return long/'snapshots'/f'autosave_{date}.sav'


def _opening_context(snapshot,panel):
    difficulty,fields=environment(snapshot,panel)
    for row,flags in zip(fields,seats(snapshot,sorted(x['country_id'] for x in panel)),strict=True):
        row['doctrine']=flags
    markets=prices(snapshot,panel)
    for row,market in zip(fields,markets,strict=True):
        row['market']=market
    return difficulty,fields


def export(node,checks,long,out):
    node,checks,long,out=map(Path,(node,checks,long,out))
    tag='ga25dr'
    panel=plan(node,tag)['panel']
    ids=roster(node,tag)
    if len(ids)!=11 or len(set(ids))!=11 or sorted(ids)!=sorted(x['country_id'] for x in panel):
        raise ValueError('unexpected panel')
    stream,repairs=read_log(long/'game.log',tag)
    # The long log starts at the first month after the external control run.
    expected_first=2220*12+1
    if not any(key[0]==expected_first for key in stream):
        raise ValueError('long log month boundary')

    control=json.loads((out/'controls.json').read_bytes())
    ext_meta=control.get('external',{})
    if tuple(ext_meta.get('arms',()))!=tuple(EXTRA):
        raise ValueError('external control arms')
    external=unpack((out/'external.xz').read_bytes(),len(EXTRA))
    expected_shape=(len(EXTRA),240,11,18)
    if external.shape!=expected_shape or ext_meta.get('shape')!=list(expected_shape):
        raise ValueError('external control shape')
    if sha256(external.astype('<i8',copy=False).tobytes()).hexdigest()!=ext_meta.get('digest'):
        raise ValueError('external control digest')
    archive=json.loads((checks/'ga25dr-months25.json').read_bytes())
    months=archive.get('months',())
    if archive.get('run')!=tag or len(months)!=241:
        raise ValueError('restart archive')

    openings={}
    windows={}
    info={}
    for year,count in zip(YEARS,COUNTS,strict=True):
        date=f'{year}.01.01'
        path=_opening_path(node,long,year)
        digest=sha256(path.read_bytes()).hexdigest()
        if year==2210:
            link=months[120]
            if link.get('date')!=date or link.get('digest')!=digest:
                raise ValueError('opening archive link')
        snapshot=source((path,digest,date))
        # Controls are sorted by arm, month, then country slot. The anchor at
        # 2210.01 is external month 119; subsequent 2210 months are 120..239.
        if year==2210:
            anchor=_external_anchor(external,ids)
        else:
            anchor=[stream.get((year*12,ids.index(cid))) for cid in ids]
            if any(row is None for row in anchor):
                raise ValueError('missing opening month-end pulse')
        state=opening(snapshot,ids,anchor)
        _verify_anchor(stream,ids,state,year,anchor)
        difficulty,fields=_opening_context(snapshot,panel)
        for country,extra in zip(state,fields,strict=True):
            country.update(extra)
        key=f'r{year}'
        openings[key]=dict(year=year,months=count,empires=state,source=digest,difficulty=difficulty)
        current=_window(ids,stream,year,count,state)
        if year==2210:
            first=external[0,120:240].copy()
            if first.shape!=(OPENING_MONTHS,11,18):
                raise ValueError('external opening slice')
            for j,country in enumerate(state):
                for k,value in enumerate(country['stock']):
                    if value<0:
                        first[:,j,k]=-1
                        first[:,j,k+8]=0
            current[:OPENING_MONTHS]=first
            _validate_external_boundary(year,OPENING_MONTHS,external.shape[1],expected_first)
        windows[key]=current

    for year,count in zip(YEARS,COUNTS,strict=True):
        key=f'r{year}'
        labels=windows[key][np.newaxis]
        digest=sha256(labels.astype('<i8',copy=False).tobytes()).hexdigest()
        info[key]=dict(year=year,months=count,shape=list(labels.shape),digest=digest,
                       observations=(labels[...,0]>=0).sum((0,1)).tolist(),
                       repairs=repairs if year>=2220 else [])
        write(out/f'restart-{year}.xz',pack(labels))
    write(out/'restart-openings.xz',lzma.compress(json.dumps(openings,separators=(',',':')).encode()))
    write(out/'restart.json',json.dumps(info,indent=2).encode())


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('node','checks','long','out'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    export(args.node,args.checks,args.long,args.out)
