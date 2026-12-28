"""Derive opening payroll, migration modifiers and empire indicators from a common lab seed."""
import argparse
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZipFile
from .expenses55 import table, block, amount, EXEMPT


def initial(node,checks):
    month=json.loads((checks/'native-detail-months25.json').read_bytes())['months'][0]
    raw=(node/'seeds'/(month['digest']+'.sav')).read_bytes()
    if sha256(raw).hexdigest()!=month['digest']:
        raise ValueError('seed changed')
    with ZipFile(BytesIO(raw)) as z:
        s=z.read('gamestate')
    countries=table(s,b'country')
    species=table(s,b'species_db')
    out=[]
    for k in sorted(map(int,month['rows'])):
        country=countries[k]
        origin=int(re.search(rb'founder_species_ref=(\d+)',country)[1])
        traits=block(species[origin],b'traits')
        income=block(block(country,b'current_month'),b'income')
        yields=[amount(block(income,category)).get(resource,0)
                for category,resource in [(b'planet_technician','energy'),(b'planet_miners','minerals')]]
        nomadic=int(b'"trait_nomadic"' in traits)
        sedentary=int(b'"trait_sedentary"' in traits)
        exempt=bool(set(re.findall(r'"(\w+)"',block(country,b'civics').decode()))&EXEMPT)
        out.append([*yields,(sedentary-nomadic)*35,int(exempt)])
    return dict(seed=month['digest'],opening=out)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    for k in ('node','checks','out'):
        ap.add_argument(k,type=Path)
    args=ap.parse_args()
    with args.out.open('x') as f:
        json.dump(initial(args.node,args.checks),f)
