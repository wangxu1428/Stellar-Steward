"""Private 4.6.2 sprint arm: AI construction scores, base design and budget.

The lab controller alone may assign sstlab_sprint. No flag writes, orders,
grants, tech changes, gameplay modifiers or automation callbacks here.
Never distribute the generated local overlays. Vanilla 4.6.2 describes
additional_ai_weight in common/buildings/00_example.txt, and AI template
selection in common/starbase_types/00_starbase_types.txt.
"""
from __future__ import annotations
from hashlib import sha256
import json
from pathlib import Path
import re
import stat


FLAG = 'sstlab_sprint'
_GATE = ('has_country_flag = '+FLAG+' is_country_type = default is_multiplayer = no '
         'is_ironman = no is_nomadic = no is_wilderness_empire = no '
         'country_uses_bio_ships = no uses_standard_ship_sizes = yes years_passed < 50')
_VALUES = 'common/script_values/zz_sstlab14_sprint.txt'
_BUDGET = 'common/ai_budget/zz_sstlab14_sprint.txt'
_FOUNDRY = 'common/buildings/04_manufacturing_buildings.txt'
_SCIENCE = 'common/buildings/05_research_buildings.txt'
_ARMY = 'common/buildings/09_army_buildings.txt'
_BASES = 'common/starbase_types/00_starbase_types.txt'
# This experiment targets the precise installed source revision. An update
# requires a new audit of the schema, native costs, budget categories and gates.
_REVISION = {
    _FOUNDRY:'48d9fb1613fd0c32b07c98399441f744464b72c0c902ab0c53749c348e69c44c',
    _SCIENCE:'17f2bf908c25b2c357756628340790457d41cdd5a9e2e07a62fb9fbc6d209af5',
    _ARMY:'f3f847c877e6ce8aa64340c13f059f535105290ec7fe4cca4df71cf0360f780e',
    _BASES:'6b33beda36c5f2836721e5b1c1f5b31fad473fc7ce21587ace112b08b17422b7',
    'common/ai_budget/00_minerals_budget.txt':'0cac3eb23c23df75bab87a2aa0af71a52395f59280dae1f9ddfb97f70e7ff0e9',
    'common/ai_budget/01_alloys_budget.txt':'630666963788dbe3362d65bb075f4ab5d33f82d6b3dd6296f3150a4c83b6e510',
    'common/starbase_modules/00_starbase_modules.txt':'c267b88eaddbfff8f56376ea7222193a71cc620048fc6cfee534c76986822cf0',
}
_COSTS = {'b1_minerals':400,'b2_minerals':600,'b1_upkeep':2,'b2_upkeep':5,
          'b2_rare_cost':50,'b2_rare_upkeep':1,'b3_rare_cost':100,'b3_rare_upkeep':2}
_BUILDINGS = {_FOUNDRY:('building_foundry_1','building_foundry_2'),
              _SCIENCE:('building_research_lab_1','building_research_lab_2'),
              _ARMY:('building_stronghold',)}
_TOKEN = re.compile(rb'#[^\r\n]*|"(?:[^"\\]|\\.)*"|[{}=]|[^\s{}"#=]+')


def _net(resource, amount):
    return f'resource_income_compare = {{ resource = {resource} value >= {amount} }}'


def _stock(resource, amount):
    return f'resource_stockpile_compare = {{ resource = {resource} value >= {amount} }}'


# Thresholds, years and priority deltas below are experimental choices, not
# claims about the engine. They never replace native unlocks or prerequisites.
_THREAT = 'OR = { is_at_war = yes highest_threat >= 50 }'
_CALM = 'is_at_war = no highest_threat < 50'
# The 50 floor is a policy margin, not the engine's revolt threshold.
# Do not compete with local stabilization or divert the next construction
# budget to a healthy world while another colony is in immediate distress.
_LOCAL = ('planet_stability >= 50 free_amenities >= 0 free_housing > 0 '
          'planet_crime < 25 planet_devastation < 10 has_orbital_bombardment = no')
_SECURE = ('NOR = { any_situation = { is_situation_type = situation_planetary_revolt } '
           'any_situation = { is_situation_type = situation_ideological_revolt } '
           'any_owned_planet = { OR = { planet_stability < 40 free_amenities < 0 '
           'free_housing < 0 planet_crime > 30 planet_devastation >= 10 '
           'has_orbital_bombardment = yes } } }')
_CAP = ('OR = { used_naval_capacity_percent >= 0.70 '
        'AND = { years_passed >= 10 max_naval_capacity < 50 } }')
_HOME = ('any_owned_starbase = { has_starbase_module = shipyard '
         'controller = { is_same_value = root.owner } }')
_SUPPLY = ' '.join((_net('energy',6),_net('minerals',8),
                    'OR = { country_uses_food = no '+_net('food',0)+' }',
                    'OR = { country_uses_consumer_goods = no '+_net('consumer_goods',0)+' }'))
_ANCHOR = ' '.join((_CALM,_CAP,_SUPPLY,_SECURE,_net('trade',8),_net('alloys',5),
                    _stock('alloys',350),'years_passed >= 5'))
_LABOR = 'OR = { num_unemployed > 0 free_jobs <= 0 }'


def _building_values():
    # Colony scope. All additions default to zero. No fake production,
    # job-output, coefficient, district unlock or demolition adjustments.
    lines=[]
    for group,keys in _BUILDINGS.items():
        for key in keys:
            upgrade=key.endswith('_2')
            country=[_GATE,_SUPPLY,_stock('minerals',600 if upgrade else 400),_SECURE]
            local=[_LOCAL,_LABOR]
            if not upgrade:
                family=keys+(('building_fortress',) if group==_ARMY else (key[:-1]+'3',))
                local.append('NOR = { '+' '.join('has_building = '+b for b in family)+' }')
            if group==_SCIENCE:
                local.append('has_any_research_zone = yes')
                country.extend((_CALM,'years_passed < 40',_net('alloys',5),_net('energy',10),
                   'OR = { country_uses_consumer_goods = no '+_net('consumer_goods',4)+' }'))
                if upgrade:
                    country.extend((_stock('exotic_gases',50),_net('exotic_gases',1)))
                score=15 if upgrade else 22
            elif group==_FOUNDRY:
                local.append('has_any_industrial_zone = yes')
                country.append('OR = { AND = { is_catalytic_empire = yes '+_net('food',18)+
                               ' } AND = { is_catalytic_empire = no '+_net('minerals',14)+' } }')
                if upgrade:
                    # Foundry II actually uses b3 rare cost and upkeep.
                    country.extend((_stock('volatile_motes',100),_net('volatile_motes',2)))
                score=16 if upgrade else 25
            else:
                # One per colony at most receives the extra preference.
                # A stronghold still needs soldiers to provide naval capacity.
                country.extend((_net('alloys',5),'OR = { '+_THREAT+' AND = { years_passed >= 5 '+_CAP+' } }'))
                score=12
            lines.append('sstlab_sprint_'+key+' = {\n    base = 0\n    modifier = {\n'
                         f'        add = {score}\n        exists = owner\n'
                         '        owner = { '+' '.join(country)+' }\n        '+' '.join(local)+'\n    }\n}')
    return ('\n'.join(lines)+'\n').encode('ascii')


def _budget():
    # An additive, relative share only. No desired_min, resources or jobs.
    # The pre-existing research and budget policy keeps its own files.
    entries=[
        ('minerals','planets','0.40',_SUPPLY+' '+_stock('minerals',400)+' years_passed < 35 '+_CALM+' '+_SECURE),
        ('alloys','starbases','0.25',_ANCHOR+' any_owned_starbase = { has_starbase_module = shipyard }'),
        ('alloys','ships','0.60',' '.join((_net('energy',3),_net('alloys',5),
            'used_naval_capacity_percent < 0.95',
            'OR = { AND = { years_passed < 5 used_naval_capacity_percent < 0.45 } '+_THREAT+' }'))),
    ]
    rows=[]
    for r,cat,w,cond in entries:
        rows.append('sstlab_sprint_'+r+'_'+cat+' = {\n'
                    f'    resource = {r}\n    type = expenditure\n    category = {cat}\n'
                    '    potential = { '+_GATE+' '+cond+' }\n'
                    '    weight = { weight = '+w+' }\n}')
    return ('\n'.join(rows)+'\n').encode('ascii')


def _patches():
    result={f:{(key,):'additional_ai_weight = value:sstlab_sprint_'+key for key in names}
            for f,names in _BUILDINGS.items()}
    # Keep the original shipyard floor. Anchorage pressure applies only to
    # available starbases after the first working shipyard. No change to
    # potential, existing type classification, module cost or cap output.
    result[_BASES]={
        ('sanchorage','ai_design','min'):
            'modifier = { add = 1 exists = owner owner = { '+_GATE+' '+_ANCHOR+' '+_HOME+' } }',
        ('sfortress','ai_design','ratio'):
            'modifier = { add = 0.15 exists = owner owner = { '+_GATE+' '+_THREAT+
            ' } solar_system = { is_bottleneck_system = yes } }',
    }
    return result


def _overlay(original,patches):
    # Match nested blocks structurally, then insert only the extra score or
    # ai_design modifier. Do not reserialize unrelated vanilla text.
    stack=[]
    prev=last=None
    offsets={}
    for m in _TOKEN.finditer(original):
        t=m[0]
        if t.startswith(b'#'):
            continue
        if t==b'{':
            stack.append(prev.decode('ascii','replace') if last==b'=' and prev else '')
            key=tuple(stack)
            if key in patches:
                if key in offsets:
                    raise ValueError('ambiguous sprint target')
                offsets[key]=m.end()
        elif t==b'}':
            if not stack:
                raise ValueError('unbalanced sprint source')
            stack.pop()
        elif t==b'additional_ai_weight' and tuple(stack) in patches:
            raise ValueError('unexpected existing AI build weight')
        prev,last=last,t
    if stack or set(offsets)!=set(patches) or FLAG.encode() in original:
        raise ValueError('invalid sprint source or missing target')
    newline=b'\r\n' if b'\r\n' in original else b'\n'
    result=bytearray(original)
    for key,pos in sorted(offsets.items(),key=lambda x:x[1],reverse=True):
        extra=newline+b'\t'*len(key)+patches[key].encode('ascii')+newline
        result[pos:pos]=extra
    if _undo(bytes(result),patches)!=original:
        raise ValueError('sprint transform is not reversible')
    return bytes(result)


def _undo(body,patches):
    newline=b'\r\n' if b'\r\n' in body else b'\n'
    for key,line in patches.items():
        add=newline+b'\t'*len(key)+line.encode('ascii')+newline
        if body.count(add)!=1:
            raise ValueError('missing or duplicated sprint insertion')
        body=body.replace(add,b'',1)
    return body


def _safe_path(path,*,file=False):
    raw=Path(path).absolute()
    if '..' in raw.parts:
        raise ValueError('ambiguous sprint path')
    for part in (*reversed(raw.parents),raw):
        try:
            info=part.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('linked sprint path')
        if part==raw and file:
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('expected ordinary sprint file')
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError('expected ordinary sprint directory')
    if raw.resolve()!=raw:
        raise ValueError('unexpected sprint path resolution')
    return raw


def _source(game,name):
    path=_safe_path(game/name,file=True)
    data=path.read_bytes()
    if name in _REVISION and sha256(data).hexdigest()!=_REVISION[name]:
        raise ValueError('recheck 4.6.2 definition before rebuilding '+name)
    return data


def _plan(game,modroot):
    game=_safe_path(game)
    root=_safe_path(modroot)
    if game.is_relative_to(root) or root.is_relative_to(game) or Path(__file__).resolve().is_relative_to(root):
        raise ValueError('use a separate private lab mod folder')
    if json.loads(_source(game,'launcher-settings.json').decode('utf-8-sig')).get('rawVersion')!='v4.6.2':
        raise ValueError('sprint setup requires reviewed 4.6.2 data')
    variables=_source(game,'common/scripted_variables/00_scripted_variables.txt').decode('utf-8-sig')
    for key,price in _COSTS.items():
        seen=re.findall(r'(?m)^\s*@'+key+r'\s*=\s*([^\s#]+)',variables)
        if seen!=[str(price)]:
            raise ValueError('construction cost assumption changed '+key)
    originals={name:_source(game,name) for name in _REVISION}
    output={_VALUES:_building_values(),_BUDGET:_budget()}
    for name,updates in _patches().items():
        output[name]=_overlay(originals[name],updates)
    for name,body in output.items():
        path=_safe_path(root/name,file=True)
        if path.exists() and path.read_bytes()!=body:
            raise FileExistsError('refusing conflicting private sprint file '+name)
    return root,output,originals


def _verify(root,output,originals):
    files={}
    changes=_patches()
    for name,expected in output.items():
        path=_safe_path(root/name,file=True)
        body=path.read_bytes()
        if body!=expected or (name in changes and _undo(body,changes[name])!=originals[name]):
            raise ValueError('sprint integrity check failed '+name)
        files[name]=sha256(body).hexdigest()
    return dict(enabled=True,version='4.6.2',flag=FLAG,files=files,
                scope='flagged_single_player_standard_settled_only',
                buildings=[k for keys in _BUILDINGS.values() for k in keys],
                starbase_choices=['sanchorage.ai_design.min','sfortress.ai_design.ratio'],
                budget_categories=['minerals.planets','alloys.starbases','alloys.ships'],
                end_year_exclusive=2250,verified='static_round_trip',
                limits=['human_ai_use_unverified','no_orders_or_grants',
                        'no_guaranteed_slots_or_workers','not_a_live_result'])


def verify_sprint_policy(game:Path,modroot:Path)->dict:
    """Read-only audit of an existing, already generated private branch."""
    return _verify(*_plan(game,modroot))


def build_sprint_policy(game:Path,modroot:Path)->dict:
    """Generate this arm in the disposable observer only. Never replace a file."""
    plan=_plan(game,modroot)
    root,output,_=plan
    for name,data in output.items():
        path=_safe_path(root/name,file=True)
        if path.exists():
            continue
        path.parent.mkdir(parents=True,exist_ok=True)
        _safe_path(path,file=True)
        with path.open('xb') as stream:
            stream.write(data)
    return _verify(*plan)
