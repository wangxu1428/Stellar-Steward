"""Intake for source-cited human trajectories. No automatic execution or policy release."""
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

VISIBLE={'stocks','monthly_net','alloy_monthly','science_monthly','unity_monthly',
         'empire_size','research_cards','jobs','construction','war','fleet','naval_capacity'}


def date(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{4}\.\d{2}\.\d{2}',s):
        raise ValueError('Missing date')
    # Stellaris has twelve 30-day months.
    y,m,d=map(int,s.split('.'))
    if not (1<=m<=12 and 1<=d<=30):
        raise ValueError('Bad game date')
    return 360*y+30*(m-1)+d-1


def partition(lineage):
    value=int(hashlib.sha256(lineage.encode()).hexdigest()[:12],16)%10
    return 'train' if value<7 else 'dev' if value==7 else 'blind'


def present(s):
    return isinstance(s,str) and bool(s.strip())


def intake(games):
    sources={}
    ids=set()
    rows=[]
    weak=[]
    seen=set()
    for g in games:
        key=g.get('game_id')
        family=g.get('lineage_id')
        if not present(key) or key in ids or not present(family):
            raise ValueError('Missing lineage or duplicate game')
        ids.add(key)
        url=g.get('source_url') or ''
        if g.get('source_kind') not in ('aar','video','save'):
            raise ValueError('Unknown provenance')
        if url:
            u=urlsplit(url)
            if u.scheme not in ('http','https') or not u.hostname:
                raise ValueError('Invalid source')
            if sources.setdefault(url,family)!=family:
                raise ValueError('Source crosses lineages')
        prev=-1
        for step in g['steps']:
            pos=step.get('locator')
            choices=step.get('options')
            chosen=step.get('chosen')
            x=step.get('observed') or {}
            before=step.get('before_save')
            try:
                current=date(step.get('date'))
            except ValueError:
                weak.append((key,pos,'date'))
                continue
            if current<prev:
                raise ValueError('Out of order')
            prev=current
            if step.get('outcome_date') and date(step['outcome_date'])<current:
                raise ValueError('Result before choice')
            if (not present(pos) or not (url or present(before)) or not present(g.get('version')) or
                    step.get('execution')!='observed' or not isinstance(choices,list) or len(choices)<2 or
                    not all(present(s) for s in choices) or len(set(choices))!=len(choices) or
                    not present(chosen) or chosen not in choices or not isinstance(x,dict) or
                    not set(x)<=VISIBLE or not any(v not in (None,{},[],'') for v in x.values())):
                weak.append((key,pos,'partial_or_indirect'))
                continue
            token=(family,url or before,pos,current,chosen)
            if token in seen:
                weak.append((key,pos,'duplicate'))
                continue
            seen.add(token)
            # Keep provenance and labels out of the feature dictionary.
            rows.append(dict(game=key,split=partition(family),locator=pos,
                inputs=dict(date=step['date'],observed=x,options=choices),
                label=chosen,requires_review=True))
    return rows,weak


def main(root):
    games=[json.loads(p.read_text('utf-8-sig')) for p in sorted(Path(root).rglob('game.json'))]
    rows,weak=intake(games)
    print(json.dumps(dict(games=len(games),weak=len(weak),verified_by_human=0,
        pending={k:sum(r['split']==k for r in rows) for k in ['train','dev','blind']})))


if __name__=='__main__':
    main(sys.argv[1])
