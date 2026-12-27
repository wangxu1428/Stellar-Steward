"""Offline sprint checks. No game process, save, profile or external service."""
from __future__ import annotations

from hashlib import sha256
import json
import operator
import os
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import ai_sprint14 as sprint, ai_native14 as native, ai_tech14 as tech
else:
    import ai_sprint14 as sprint, ai_native14 as native, ai_tech14 as tech

_DEFAULT=Path(os.environ.get('STELLARIS_DIR','D:/steam/steamapps/common/Stellaris'))
_OPERATORS={'=':operator.eq,'<':operator.lt,'>':operator.gt,'<=':operator.le,'>=':operator.ge}


def _clauses(block):
    assert isinstance(block,list) and len(block)%3==0,block
    return zip(block[::3],block[1::3],block[2::3])


def _test(clauses,state,mode='AND'):
    """Evaluate only the generated gate language. Missing fields fail loudly."""
    def one(k,op,v):
        if k=='add':
            assert op=='=' and float(v)>0
            return True
        if k in ('AND','OR','NOR'):
            return _test(v,state,k)
        if k in ('owner','controller','solar_system'):
            return _test(v,state[k])
        if k in ('any_situation','any_owned_planet','any_owned_starbase'):
            return any(_test(v,r) for r in state[k])
        if k=='exists':
            return v in state and state[v] is not None
        if k in ('resource_income_compare','resource_stockpile_compare'):
            (f,_,r),(target,comparison,goal)=list(_clauses(v))
            assert (f,target)==('resource','value')
            return _OPERATORS[comparison](state['stock' if k=='resource_stockpile_compare' else 'net'][r],float(goal))
        if k in ('has_building','has_country_flag','has_starbase_module'):
            assert op=='='
            return v in state[k]
        if v in ('yes','no'):
            assert op=='=' and type(state[k]) is bool
            return state[k]==(v=='yes')
        if isinstance(state[k],str):
            assert op=='='
            return state[k]==v
        return _OPERATORS[op](state[k],float(v))
    result=[one(*x) for x in _clauses(clauses)]
    return all(result) if mode=='AND' else any(result) if mode=='OR' else not any(result)


def _world():
    owner=dict(has_country_flag={'sstlab_sprint'},is_country_type='default',is_multiplayer=False,
               is_ironman=False,is_nomadic=False,is_wilderness_empire=False,uses_standard_ship_sizes=True,
               country_uses_bio_ships=False,years_passed=12,highest_threat=0,is_at_war=False,
               used_naval_capacity_percent=.6,max_naval_capacity=35,country_uses_food=True,
               country_uses_consumer_goods=True,is_catalytic_empire=False,
               net=dict(energy=30,food=20,alloys=10,minerals=25,trade=12,consumer_goods=10,
                        volatile_motes=2,exotic_gases=1),
               stock=dict(minerals=600,alloys=500,volatile_motes=100,exotic_gases=50),
               any_situation=[],any_owned_planet=[],
               any_owned_starbase=[dict(has_starbase_module={'shipyard'},controller={'is_same_value':'root.owner'})])
    place=dict(owner=owner,num_unemployed=0,free_jobs=0,has_any_research_zone=True,
               has_any_industrial_zone=True,planet_stability=60,free_amenities=4,free_housing=20,
               planet_crime=4,planet_devastation=0,has_orbital_bombardment=False,
               has_building=set(),solar_system=dict(is_bottleneck_system=True))
    return place


def _snapshot(root):
    return {f.relative_to(root).as_posix():sha256(f.read_bytes()).hexdigest()
            for f in root.rglob('*') if f.is_file()}


def _reject(fn):
    try:
        fn()
    except (ValueError,OSError):
        return
    raise AssertionError('unsafe generation accepted')


def verify_sprint14(game=_DEFAULT):
    game=Path(game)
    scratch=Path(__file__).resolve().parent/'tmp'
    scratch.mkdir(exist_ok=True)
    count=0
    with TemporaryDirectory(prefix='sprint14-',dir=scratch) as td:
        local=Path(td)
        assert local.resolve().parent==scratch.resolve() and local.name.startswith('sprint14-')
        root=local/'mod'/'stellar_steward_observer'
        native.build_policy(game,root)
        tech_result=tech.build_tech_policy(game,root)
        before=_snapshot(root)
        report=sprint.build_sprint_policy(game,root)
        assert len(report['files'])==6
        assert {**before,**report['files']}==_snapshot(root)
        assert set(before).isdisjoint(report['files'])
        assert tech.verify_tech_policy(game,root)==tech_result
        assert report==sprint.build_sprint_policy(game,root)==sprint.verify_sprint_policy(game,root)
        assert {**before,**report['files']}==_snapshot(root)
        count+=1
        # Inspect the parsed additions in the final files independently.
        def tree(name):
            return native._tree((root/name).read_text(encoding='utf-8-sig'))
        for name,patches in sprint._patches().items():
            restored=sprint._undo((root/name).read_bytes(),patches)
            assert restored==(game/name).read_bytes()
            assert not any(t in part for part in patches.values() for t in (
                'add_resource','country_modifier','effect =','triggered_country_modifier',
                'set_country_flag','technology =','ai_resource_production','create_ship'))
            count+=1
        powers={}
        values=tree(sprint._VALUES)
        for name,items in sprint._BUILDINGS.items():
            for key in items:
                b=native._one(tree(name),key)
                field=native._one(b,'additional_ai_weight')
                assert field=='value:sstlab_sprint_'+key
                value=native._one(values,field[6:])
                assert native._one(value,'base')=='0'
                powers[key]=native._one(value,'modifier')
        assert len(powers)==5 and len(values)==3*len(powers)
        star=tree(sprint._BASES)
        for template,field in [('sanchorage','min'),('sfortress','ratio')]:
            block=native._one(native._one(native._one(star,template),'ai_design'),field)
            inserts=[v for v in native._values(block,'modifier') if 'sstlab_sprint' in str(v)]
            assert len(inserts)==1
            powers[template]=inserts[0]
        budget=tree(sprint._BUDGET)
        assert len(budget)==9
        for key,op,v in _clauses(budget):
            category=native._one(v,'category')
            assert op=='=' and key=='sstlab_sprint_'+native._one(v,'resource')+'_'+category
            assert len(v)==15 and native._one(v,'type')=='expenditure'
            assert float(native._one(native._one(v,'weight'),'weight'))>0
            powers[category]=native._one(v,'potential')
        assert len(powers)==10
        count+=1
        def active(state):
            return {k for k,clauses in powers.items()
                    if _test(clauses,state['owner'] if k in ('ships','starbases','planets') else state)}
        base=_world()
        buildings=set(report['buildings'])
        calm=buildings|{'sanchorage','starbases','planets'}
        assert active(base)==calm
        for k,v in (('has_country_flag',{'sstlab_policy'}),('is_multiplayer',True),('is_ironman',True),
                    ('is_country_type','fallen_empire'),('is_nomadic',True),('is_wilderness_empire',True),
                    ('uses_standard_ship_sizes',False),('country_uses_bio_ships',True),('years_passed',50)):
            for danger in (0,70):
                w=_world()
                w['owner'].update({k:v,'highest_threat':danger})
                assert not active(w),(k,v,active(w))
                count+=1
        for prop,val in [('planet_stability',49),('free_housing',0),('free_amenities',-1),
                         ('planet_crime',25),('planet_devastation',10),('has_orbital_bombardment',True),
                         ('free_jobs',1)]:
            w=_world()
            w[prop]=val
            assert buildings.isdisjoint(active(w)),(prop,val)
            count+=1
        for prop,val in [('planet_stability',39),('free_housing',-1),('free_amenities',-1),
                         ('planet_crime',31),('planet_devastation',10),('has_orbital_bombardment',True)]:
            w=_world()
            other=_world()
            other[prop]=val
            w['owner']['any_owned_planet']=[other]
            assert not active(w),(prop,val)
            count+=1
        for situation in ['situation_planetary_revolt','situation_ideological_revolt']:
            w=_world()
            w['owner']['any_situation']=[dict(is_situation_type=situation)]
            assert not active(w)
            count+=1
        w=_world()
        w['owner']['highest_threat']=60
        assert active(w)=={'sfortress','ships','building_stronghold','building_foundry_1','building_foundry_2'}
        w['solar_system']['is_bottleneck_system']=False
        w['owner']['used_naval_capacity_percent']=.95
        assert 'ships' not in active(w) and 'sfortress' not in active(w)
        w['owner']['any_situation']=[dict(is_situation_type='situation_planetary_revolt')]
        assert buildings.isdisjoint(active(w))
        count+=1
        w=_world()
        w['owner'].update(years_passed=2,used_naval_capacity_percent=.30)
        assert 'ships' in active(w) and 'sanchorage' not in active(w)
        w['owner'].update(years_passed=12,max_naval_capacity=51)
        assert {'sanchorage','ships','starbases'}.isdisjoint(active(w))
        w['owner'].update(used_naval_capacity_percent=.70)
        assert {'sanchorage','starbases'}<=active(w)
        w['owner']['any_owned_starbase']=[]
        assert {'sanchorage','starbases'}.isdisjoint(active(w))
        count+=1
        for group,res,amount,off in [
            ('net','trade',7,{'sanchorage','starbases'}),('stock','minerals',399,buildings),
            ('net','consumer_goods',3,{'building_research_lab_1','building_research_lab_2'}),
            ('net','minerals',13,{'building_foundry_1','building_foundry_2'}),
            ('stock','volatile_motes',99,{'building_foundry_2'}),
            ('net','volatile_motes',1,{'building_foundry_2'}),
            ('stock','exotic_gases',49,{'building_research_lab_2'}),
            ('net','exotic_gases',0,{'building_research_lab_2'})]:
            w=_world()
            w['owner'][group][res]=amount
            assert off.isdisjoint(active(w)),(group,res)
            count+=1
        w=_world()
        w['owner']['is_catalytic_empire']=True
        w['owner']['net']['food']=17
        assert {'building_foundry_1','building_foundry_2'}.isdisjoint(active(w))
        w['owner']['net']['food']=18
        w['has_building']={'building_foundry_1','building_research_lab_2','building_fortress'}
        assert 'building_foundry_2' in active(w)
        assert {'building_stronghold','building_foundry_1','building_research_lab_1'}.isdisjoint(active(w))
        count+=1
        # No file from another policy is replaced, even on conflict in the
        # final output. Sources and output paths must be separate.
        collision=local/'conflict'
        file=collision/sprint._BASES
        file.parent.mkdir(parents=True)
        file.write_bytes(b'other policy')
        old=_snapshot(collision)
        _reject(lambda:sprint.build_sprint_policy(game,collision))
        assert old==_snapshot(collision)
        _reject(lambda:sprint.verify_sprint_policy(game,game))
        _reject(lambda:sprint.verify_sprint_policy(game,game/'common'))
        _reject(lambda:sprint.verify_sprint_policy(game,local/'a'/'..'/'b'))
        _reject(lambda:sprint.verify_sprint_policy(game,local/'absent'))
        assert not (local/'absent').exists()
        _reject(lambda:sprint._overlay(b'a = { additional_ai_weight = 1 }',{('a',):'x'}))
        _reject(lambda:sprint._overlay(b'a = { } a = { }',{('a',):'x'}))
        _reject(lambda:sprint._overlay(b'# a = { }',{('a',):'x'}))
        count+=8
        assert local.resolve().parent==scratch.resolve()
    assert not local.exists()
    return count


if __name__=='__main__':
    print(json.dumps({'checks':verify_sprint14(),'kind':'offline','engine':False}))
