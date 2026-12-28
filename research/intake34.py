"""Offline checks for one game.json per recording. No online access, no training."""
from collections import Counter
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .demos33 import date as game_day, VISIBLE, partition
else:
    from demos33 import date as game_day, VISIBLE, partition


def text(x):
    return isinstance(x,str) and bool(x.strip())


def populated(x):
    if isinstance(x,dict):
        return any(map(populated,x.values()))
    if isinstance(x,list):
        return any(map(populated,x))
    return text(x) if isinstance(x,str) else x is not None


def stamp(x):
    try:
        return game_day(x)
    except ValueError:
        return None


def file_ok(root,rel):
    if not text(rel):
        return False
    p=Path(rel)
    if p.is_absolute() or p.drive or '..' in p.parts:
        return False
    q=(root/p).resolve()
    return q.is_relative_to(root.resolve()) and q.is_file()


def inspect(folder):
    seen=set()
    sources={}
    family={}
    results=[]
    for path in sorted(Path(folder).rglob('game.json')):
        data=path.read_bytes()
        game=json.loads(data.decode('utf-8-sig'))
        ident=game.get('game_id')
        lineage=game.get('lineage_id')
        if not text(ident) or not text(lineage) or ident in seen:
            raise ValueError('Missing or duplicated game ID or missing lineage: '+path.parent.name)
        seen.add(ident)
        sources.setdefault(game.get('source_url'),set()).add(lineage)
        family[ident]=lineage
        steps=game.get('steps')
        if not isinstance(steps,list) or not steps:
            raise ValueError('Missing list of steps: '+ident)
        version=game.get('version')
        out=dict(id=ident,lineage=lineage,split=partition(lineage),version=version,
                 sha256=hashlib.sha256(data).hexdigest(),status=(game.get('result') or {}).get('status'),
                 steps=[],candidate_count=0)
        last=None
        used=set()
        for i,item in enumerate(steps,1):
            codes=[]
            uid=item.get('step_id')
            if not text(uid) or uid in used:
                codes.append('step_id')
            used.add(uid)
            t=stamp(item.get('date'))
            if t is None:
                codes.append('date')
            elif last is not None and t<last:
                codes.append('branch_or_time_reversed')
            if t is not None:
                last=t
            after=stamp(item.get('outcome_date'))
            if after is None or t is None or after<t:
                codes.append('time_after')
            if not text(version) or not re.fullmatch(r'\d+\.\d+\.\d+',version):
                codes.append('version')
            if not text(item.get('locator')) or not text(item.get('outcome_locator')):
                codes.append('locator')
            url=urlsplit(game.get('source_url') or '')
            if not ((game.get('source_kind') in ('video','aar') and url.scheme in ('http','https') and url.hostname) or
                    (game.get('source_kind')=='save' and file_ok(path.parent,item.get('before_save')))):
                codes.append('source')
            obs=item.get('observed') or {}
            if not isinstance(obs,dict) or not set(obs)<=VISIBLE or not populated(obs):
                codes.append('before')
            if item.get('execution')!='observed':
                codes.append('indirect')
            choices=item.get('options')
            valid=(isinstance(choices,list) and len(choices)>=2 and all(text(c) for c in choices)
                   and len(set(choices))==len(choices) and item.get('chosen') in choices)
            if not valid:
                codes.append('choices')
            if item.get('options_source')!='visible' or item.get('options_complete') is not True:
                codes.append('menu_unverified')
            if not text(item.get('decision_type')) or item.get('atomic') is not True:
                codes.append('atomic')
            if item.get('outcome_leak_checked') is not True:
                codes.append('leak_review')
            for field in ('before_save','after_save','before_frame','after_frame'):
                if item.get(field) and not file_ok(path.parent,item[field]):
                    codes.append(field+'_not_found')
            if not any(file_ok(path.parent,item.get(k)) for k in ('before_frame','before_save')):
                codes.append('before_evidence')
            if not any(file_ok(path.parent,item.get(k)) for k in ('after_frame','after_save')):
                codes.append('after_evidence')
            if not populated(item.get('after')):
                codes.append('after')
            if any(file_ok(path.parent,item.get('before_'+kind)) and
                   file_ok(path.parent,item.get('after_'+kind)) and
                   (path.parent/item['before_'+kind]).samefile(path.parent/item['after_'+kind])
                   for kind in ('save','frame')):
                codes.append('reused_evidence')
            if codes==[]:
                out['candidate_count']+=1
            out['steps'].append(dict(step=i,flags=codes,has_menu=valid,
                                      has_before_date=t is not None,has_outcome_date=after is not None,
                                      observed=item.get('execution')=='observed'))
        results.append(out)
    if not results:
        raise ValueError('No game.json files found')
    if any(len(v)>1 for k,v in sources.items() if k):
        raise ValueError('One source crosses lineages. Reconcile before splitting.')
    steps=[s for r in results for s in r['steps']]
    return dict(games=len(results),lineages=len(set(family.values())),steps=len(steps),
        observed=sum(s['observed'] for s in steps),menus=sum(s['has_menu'] for s in steps),
        candidates=sum(r['candidate_count'] for r in results),admitted=0,
        issues=dict(Counter(x for s in steps for x in s['flags'])),records=results)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('root')
    args=parser.parse_args()
    print(json.dumps(inspect(args.root),ensure_ascii=False,indent=2))
