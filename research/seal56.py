"""Opening-only 240-month forecasts. No reader for historical labels in this path."""
from hashlib import sha256
from .industrial56 import start,timed,digest

OPENING='13e5d3ee96eae9c2e89ff14dc392b28e3d831f99d2ba101b5441e391ab701b99'
GROUPS=('main','second','later','last')


def seal(path,device='cuda',horizon=240):
    if {p.name for p in path.iterdir()}!={'opening-flags.xz'}:
        raise ValueError('pass a directory containing only the opening packet')
    if sha256((path/'opening-flags.xz').read_bytes()).hexdigest()!=OPENING:
        raise ValueError('opening packet changed')
    out={}
    for name in GROUPS:
        initial=start(path,name)
        if initial['months']>horizon:
            raise ValueError('projection shorter than truth')
        data,seconds=timed(initial['empires'],horizon,('full',),device)
        out[name]=dict(digest=digest(data),observed_prefix=digest(data[:,:initial['months']]),
                       seconds=round(seconds,6),seats=len(initial['empires']),
                       horizon=horizon,truth=initial['months'])
    return dict(input=OPENING,groups=out)


def check(path,receipt,names,device='cuda'):
    from .score56 import evaluate
    if receipt['input']!=OPENING:
        raise ValueError('wrong seal')
    scores={}
    for name in names:
        key='main' if name=='external' else name
        proof=receipt['groups'][key]
        score=evaluate(path,name,('full',),device,check=True,
                       horizon=proof['horizon'],expect=proof['digest'])
        if (score['detail']['digest']!=proof['observed_prefix'] or
                score['months']!=proof['truth'] or score['empires']!=proof['seats']):
            raise ValueError('scoring window drift')
        scores[name]=score
    return scores
