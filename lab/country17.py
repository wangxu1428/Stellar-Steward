"""Extract non-identifying, day-zero country selectors from a 4.6.2 lab save.

Console IDs are full references from the save. A selector proves composition
within that baseline, not transfer of player control; also verify is_ai = no.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile

from .order_save16 import _block, _lookup, _num, _one, _records, _require
from .saveinfo import inspect_save


def _name(key,prefix):
    _require(isinstance(key,str) and re.fullmatch(prefix+r'_[A-Za-z0-9_]+',key),
             'invalid '+prefix+' token')
    return key


def _keys(text,prefix):
    values=[]
    for tok in text.split():
        _require(tok.startswith('"') and tok.endswith('"'),'quoted key')
        values.append(_name(tok[1:-1],prefix))
    _require(len(values)==len(set(values)),'duplicate key')
    return sorted(values)


def _mark_unique(rows):
    for row in rows:
        # Script checks are inclusive. A superset of the same traits would
        # also match, even if the two records differ as Python dictionaries.
        row['unique']=sum(
            all(row[k]==target[k] for k in ('authority','origin','colonies'))
            and all(set(row[k]).issubset(target[k]) for k in ('ethics','civics'))
            for target in rows)==1
    return rows


def _parse(text):
    player=_num(_block(text,'player',0),'country',2)
    empires=_records(_block(text,'country',0),1)
    _lookup(empires,player)
    rows=[]
    for country_id,body in empires.items():
        if _one(r'^\t\ttype="(\w+)"$',body,'country type')!='default':
            continue
        if not re.search(r'^\t\tcapital=\d+$',body,re.M):
            continue
        capital=_num(body,'capital',2)
        if capital==4294967295:
            continue
        owned=[int(k) for k in _block(body,'owned_planets',2).split()]
        _require(capital in owned and len(set(owned))==len(owned),'colony list')
        gov=_block(body,'government',2)
        origin=_one(r'^\t\t\torigin="(\w+)"$',gov,'origin')
        authority=_one(r'^\t\t\tauthority="(\w+)"$',gov,'authority')
        rows.append(dict(country_id=country_id,player=country_id==player,
                         colonies=len(owned),origin=_name(origin,'origin'),
                         authority=_name(authority,'auth'),
                         ethics=_keys(_block(_block(body,'ethos',2),'ethics',3),'ethic'),
                         civics=_keys(_block(gov,'civics',3),'civic')))
    _require(any(r['player'] for r in rows),'ordinary player country')
    return _mark_unique(rows)


def countries(save_path):
    """List living, ordinary empires. No save writes, UI or game commands."""
    info=inspect_save(save_path,expected_version='4.6.2')
    _require(info['player_count']==1 and info['ironman'] is False
             and info['multiplayer'] is not True,'single player')
    blob=Path(save_path).read_bytes()
    _require(hashlib.sha256(blob).hexdigest()==info['sha256'],'save changed')
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        return _parse(archive.read('gamestate').decode('utf-8').replace('\r\n','\n'))


def identity_trigger(row):
    """Country-scope opening check. Always use an unmodified countries() row."""
    _require(row['unique'] is True,'ambiguous country selector')
    _require(type(row['colonies']) is int and row['colonies']>0,'colony count')
    conditions=['is_country_type = default','num_owned_planets = '+str(row['colonies']),
                'has_authority = '+_name(row['authority'],'auth'),
                'has_origin = '+_name(row['origin'],'origin')]
    for key,prefix in (('ethics','ethic'),('civics','civic')):
        conditions.extend('has_'+prefix+' = '+_name(x,prefix) for x in row[key])
    return ' '.join(conditions)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('save',type=Path)
    print(json.dumps(countries(parser.parse_args().save),indent=2))
