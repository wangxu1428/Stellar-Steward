"""Read observed modifiers from authorities, enacted policies and serving officials only."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import lzma
import re
import numpy as np
from .forensic56 import source,series,ARMS
from .expenses55 import table,block
from .scope56 import get_id
from .starts56 import ROUTES,plan
from .windows56 import write
from .industry56 import pack

KEYS=('xenophobe','devouring_swarm','expansionist_stance','expansion_reach',
      'interstellar_dominion','functional_architecture','frontier_spirit','frontier_advisor',
      'expansionist','expansionist_2','expansionist_3','irenic','irenic_2','eater_chosen',
      'standardized_colonizers','expansion_adopt')
TRAITS=('trait_ruler_frontier_spirit','leader_trait_frontier_spirit',
        'trait_ruler_expansionist','trait_ruler_expansionist_2','trait_ruler_expansionist_3',
        'leader_trait_irenic','leader_trait_irenic_2','leader_trait_eater_chosen')


def values(c,traits):
    def read(name):
        return set(re.findall(rb'"(\w+)"',block(c,name)))
    ethos=read(b'ethos')
    civics=read(b'civics')
    traditions=read(b'traditions')
    perks=read(b'ascension_perks')
    policy=re.search(rb'selected="diplo_stance_expansionist(?:_wilderness)?"',block(c,b'active_policies'))
    xenophobia=sum(i for i,key in enumerate((b'',b'ethic_xenophobe',b'ethic_fanatic_xenophobe',
                                            b'ethic_absolute_xenophobe')) if key in ethos)
    active=[traits[k] for k in TRAITS]
    active[1]+=traits['leader_trait_frontier_spirit_2']
    return [xenophobia,int(b'civic_hive_devouring_swarm' in civics),int(bool(policy)),
            int(b'tr_expansion_reach_for_the_stars' in traditions),
            int(b'ap_interstellar_dominion' in perks),int(b'civic_functional_architecture' in civics),
            *active,int(b'modifier="standardized_colony_ships"' in c),int(b'tr_expansion_adopt' in traditions)]


def serving(s,ids):
    nations=table(s,b'country')
    leaders=table(s,b'leaders')
    chairs=s.split(b'\ncouncil_positions=\n{',1)[1].split(b'\n}',1)[0]
    officers={int(k):(get_id(obj,b'country'),get_id(obj,b'leader')) for k,obj in re.findall(
        rb'\n\t\t(\d+)=\n\t\t\{\n(.*?)\n\t\t\}',chairs,re.S)}
    for cid in ids:
        c=nations[cid]
        positions=list(map(int,block(block(c,b'government'),b'council_positions').split()))
        cohort={get_id(c,b'ruler')}
        for pos in positions:
            if pos==4294967295:
                continue
            owner,leader=officers[pos]
            if owner!=cid:
                raise ValueError('council identity')
            cohort.add(leader)
        traits=Counter()
        for uid in cohort-{None,4294967295}:
            if uid not in leaders:
                raise ValueError('missing official')
            # An unchosen available_trait is not an active traits field.
            found=re.findall(rb'^\s*traits="(\w+)"',leaders[uid],re.M)
            traits.update(v.decode() for v in found)
        yield cid,c,traits


def seats(s,ids):
    return [values(c,traits) for cid,c,traits in serving(s,ids)]


def opening(node,long,out):
    archive=json.loads(lzma.decompress((out/'opening-market.xz').read_bytes()))
    for name,tag in ROUTES.items():
        item=archive[name]
        seed=item['source']
        date=str(item['year'])+'.01.01'
        path=node/'seeds'/(seed+'.sav')
        if name=='later':
            path=node/'profiles'/tag/'monthly'/('autosave_'+date+'.sav')
        if name=='last':
            path=long/'snapshots'/('autosave_'+date+'.sav')
        snapshot=source((path,seed,date))
        ids=sorted(c['country_id'] for c in plan(node,tag)['panel'])
        for entry,flags in zip(item['empires'],seats(snapshot,ids),strict=True):
            entry['doctrine']=flags
    payload=json.dumps(archive,separators=(',',':')).encode()
    write(out/'opening-flags.xz',lzma.compress(payload))


def observations(node,checks,out):
    data=[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for artifact,tag in ARMS:
            ids,_,jobs=series(node,checks,artifact,tag)
            data.append(list(pool.map(lambda job:seats(source(job),ids),jobs)))
    x=np.array(data,dtype='<i8')
    if x.shape!=(len(ARMS),241,11,len(KEYS)):
        raise ValueError('wrong modifier schema')
    meta=dict(keys=KEYS,shape=x.shape,digest=sha256(x.tobytes()).hexdigest())
    write(out/'officials.xz',pack(x))
    write(out/'officials.json',json.dumps(meta,separators=(',',':')).encode())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('node','long','checks','out'):
        p.add_argument(key,type=Path)
    p.add_argument('--monthly',action='store_true')
    a=p.parse_args()
    if a.monthly:
        observations(a.node,a.checks,a.out)
    else:
        opening(a.node,a.long,a.out)
