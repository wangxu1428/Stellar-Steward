"""Read only the local deficit table. Unknown civilization predicates fail closed."""
from pathlib import Path
import re
from collections import Counter
from dataclasses import dataclass
from .deficit29 import RESOURCES


@dataclass(frozen=True)
class Empire:
    flags: frozenset
    planets: frozenset=frozenset()
    species: frozenset=frozenset()
    origin: str='origin_default'


BOOLEANS={'is_nomadic','country_uses_bio_ships','is_machine_empire','is_hive_empire',
          'is_gestalt','country_uses_consumer_goods','is_catalytic_empire',
          'country_uses_food','is_lithoid_empire'}


def allows(expr,empire,logic='and'):
    values=[]
    for k,v in expr:
        if k in ('owner','any_owned_planet','any_owned_species','NOT','OR','AND'):
            match=allows(v,empire,'or' if k=='OR' else 'and')
            values.append(not match if k=='NOT' else match)
        elif k in BOOLEANS and v in ('yes','no'):
            values.append((k in empire.flags)==(v=='yes'))
        elif k=='is_archetype':
            values.append(v in empire.species)
        elif k=='is_planet_class':
            values.append(v in empire.planets)
        elif k=='has_origin':
            values.append(v==empire.origin)
        else:
            raise ValueError('Unsupported condition '+k)
    return any(values) if logic=='or' else all(values)


def blocks(source):
    # Retain repeated effects, unlike a dict-based parser.
    tokens=iter(re.findall(r'"[^"]*"|[{}]|[^\s{}=<>]+',re.sub(r'#.*','',source)))
    def read(nested):
        pairs=[]
        for key in tokens:
            if key=='}':
                if not nested:
                    raise ValueError('Unexpected brace')
                return pairs
            v=next(tokens)
            pairs.append((key,read(True) if v=='{' else v.strip('"')))
        if nested:
            raise ValueError('Incomplete table')
        return pairs
    return read(False)


def modifiers(body,empire,variables):
    out=Counter()
    for k,v in body:
        if k=='modifier':
            for key,x in v:
                out[key]+=float(variables.get(x,x))
        elif k=='triggered_modifier':
            if allows(dict(v).get('potential',[]),empire):
                out.update(modifiers(v,empire,variables))
                for key,x in v:
                    if key not in ('potential','modifier','triggered_modifier'):
                        out[key]+=float(variables.get(x,x))
    return dict(out)


def compile_rules(game,empire):
    file=Path(game)/'common/situations/02_deficit_situations.txt'
    entries=blocks(file.read_text('utf-8-sig'))
    variables={k:v for k,v in entries if k.startswith('@')}
    table={}
    for resource in RESOURCES:
        stem='mineral' if resource=='minerals' else resource
        raw=dict(entries)['situation_'+stem+'_deficit']
        obj=dict(raw)
        if not allows(obj.get('potential',[]),empire):
            continue
        stages=[(int(dict(v)['end']),modifiers(v,empire,variables)) for _,v in obj['stages']]
        if int(obj['initial_progress'])!=15 or [x for x,_ in stages]!=[25,50,75,100]:
            raise ValueError('Review changed boundaries before running')
        options={}
        for k,v in raw:
            if k=='approach' and allows(dict(v).get('potential',[]),empire):
                name=dict(v)['name'].removeprefix('deficit_approach_')
                options[name]=modifiers(v,empire,variables)
        table[resource]=dict(stages=stages,options=options)
    return table


def effects(table,resource,progress,approach):
    row=table[resource]
    if not 0<=progress<100:
        raise ValueError('Expected active situation below default')
    costs=next(x for edge,x in row['stages'] if progress<edge)
    return costs,row['options'][approach]


def typical():
    return Empire(frozenset({'country_uses_consumer_goods','country_uses_food'}),
                  species=frozenset({'BIOLOGICAL'}))


def static_shortages(game):
    source=Path(game)/'common/static_modifiers/09_static_modifiers_deficit.txt'
    rows=dict(blocks(source.read_text('utf-8-sig')))
    names={'sr_zro':'sr_zro_deficit','sr_dark_matter':'dark_matter_deficit',
           'sr_living_metal':'sr_living_metal_deficit'}
    return {key:{m:float(x) for m,x in rows[name] if m not in
                 ('show_only_custom_tooltip','custom_tooltip','icon')} for key,name in names.items()}
