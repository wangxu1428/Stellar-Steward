"""Compile the investment frontier into private, tagged single-player AI advice."""
import re
from research.invest25 import BUILD, JOBS, OPTIONS, RATES, calendar
from research.invest25 import rank


SPARE='num_assigned_jobs = { job = civilian value >= 100 }'
GATE='is_multiplayer = no is_ironman = no is_country_type = default has_country_flag = sst19_managed'
TARGETS={'tech_physics_1':'lab','tech_administrative_ai':'lab',
         'tech_alloys_1':'forge','tech_mining_1':'mine','tech_power_plant_2':'power'}


def flag(role,action):
    return 'sst25_'+role+'_'+action


def mirror(body):
    return re.sub(r'log = "SST(?:WAR19|INV25|JOB19)\|[^"]+"',
                  lambda m:m[0]+' '+m[0].replace('"SST','"M25'),body)


def readings(text,plan):
    if plan.get('action_mirror')!=1:
        return text
    lines=[]
    previous=None
    for line in text.splitlines():
        m=re.search(r'(SST|M25)((?:WAR19|INV25|JOB19)\|.*)$',line)
        if not m:
            lines.append(line)
            continue
        if m[1]=='SST':
            previous=m[2]
            lines.append(line)
            continue
        if previous!=m[2]:
            def identity(value):
                fields=value.split('|')
                return fields[:4] if fields[0]=='JOB19' else fields[:3]
            if previous and identity(previous)==identity(m[2]):
                raise ValueError('Conflicting decision receipts')
            lines.append('SST'+m[2])
        previous=None
    return '\n'.join(lines)


def vacancy(role):
    return 'OR = { '+' '.join('free_jobs_of_type = { job = '+j+' value >= 100 }'
                              for j in JOBS[role])+' }'


def candidate(role,action):
    name=flag(role,action)
    colony=vacancy(role)
    if role=='lab':
        funds='OR = { country_uses_consumer_goods = no resource_income_compare = { resource = consumer_goods value >= 2 } }'
    elif role=='forge':
        funds='is_catalytic_empire = no resource_income_compare = { resource = minerals value >= 6 }'
    else:
        funds='always = yes'
    if action=='cross':
        funds+=' any_owned_colony = { '+SPARE+' } resource_stockpile_compare = { resource = energy value >= 250 }'
        colony+=' free_housing >= 100 NOT = { '+SPARE+' }'
    elif action=='build':
        funds+=''' resource_stockpile_compare = { resource = minerals value >= 600 }
            resource_income_compare = { resource = energy value >= 2 }'''
        zone=('OR = { has_any_research_physics_zone = yes has_any_unspecialized_research_zone = yes }'
              if role=='lab' else 'has_any_industrial_zone = yes')
        colony=f'''{SPARE} {zone} free_building_slots > 0 has_building_construction = no
            NOT = {{ has_building = {BUILD[role]} }}'''
    else:
        colony+=' '+SPARE
    source=''
    if action=='cross':
        source=f'''if = {{
            limit = {{ has_country_flag = {name} }}
            ordered_owned_colony = {{ limit = {{ {SPARE} }} position = 0
                order_by = trigger:free_housing inverse = yes set_carrier_flag = sst25_source
                check_planet_employment = yes }}
        }}'''
    return f'''{name} = {{
        if = {{
            limit = {{ NOT = {{ has_country_flag = sst25_taken }} {funds} }}
            ordered_owned_colony = {{
                limit = {{ {colony} }}
                position = 0 order_by = trigger:free_housing
                set_carrier_flag = {name}
                owner = {{ set_country_flag = sst25_taken set_country_flag = {name} }}
                check_planet_employment = yes
            }}
            {source}
        }}
    }}'''


def effects():
    parts=[candidate(*o) for o in OPTIONS]
    body=[]
    for mode in RATES:
        condition='has_country_flag = sst19_industry'
        if mode=='peace':
            condition='NOT = { '+condition+' }'
        spans=[]
        for start,end,order in calendar(mode):
            calls=' '.join(flag(*o)+' = yes' for o in order)
            spans.append(f'if = {{ limit = {{ days_passed >= {start} days_passed < {end} }} {calls} }}')
        body.append('if = { limit = { '+condition+' } '+' '.join(spans)+' }')
    names=[flag(*o) for o in OPTIONS]
    clean=' '.join('remove_country_flag = '+n for n in names+['sst25_taken'])
    clear=' '.join('remove_carrier_flag = '+n for n in names+['sst25_source'])
    parts.append('sst25_plan = { '+clean+' every_owned_colony = { '+clear+' } '+' '.join(body)+' }')
    return '\n'.join(parts)


def pulse(key):
    log='SSTINV25|'+key+'|[GetDate]|'
    lines=['sst25_plan = yes']
    for o in OPTIONS:
        name=flag(*o)
        lines.append(f'if = {{ limit = {{ has_country_flag = {name} }} log = "{log}{name}" }}')
    lines.append('if = { limit = { NOT = { has_country_flag = sst25_taken } } log = "'+log+'hold" }')
    return '\n'.join(lines)


def automation():
    rules=[]
    for r,a in OPTIONS:
        n=flag(r,a)
        if a=='build':
            body=f'buildings = {{ {n}_site = {{ building = {BUILD[r]} }} }}'
        else:
            jobs=' '.join(f'''{n}_{j} = {{
                available = {{ has_forbidden_jobs = {j}
                    any_owned_pop_group = {{ can_work_specific_job = {j} }} }}
                job = {j} amount = 1 }}''' for j in JOBS[r])
            body='job_changes = { '+jobs+' }'
        rules.append(f'''{n}_rule = {{
            category = "planet_automation_designation_construction"
            should_ai_use_job_micro = yes
            emergency = yes
            available = {{ has_carrier_flag = {n} owner = {{ {GATE} has_country_flag = {n} }} }}
            {body}
        }}''')
    return '\n'.join(rules)


def files(game):
    # Only reweight already offered cards. Never grant technology or resources.
    from work.ai_tech14 import _locations
    out={'common/scripted_effects/sst25.txt':effects(),
         'common/colony_automation_exceptions/sst25.txt':automation()}
    targets=TARGETS
    seen=set()
    for path in sorted((game/'common/technology').glob('*.txt')):
        data=path.read_bytes()
        locations=_locations(data)
        changes=[]
        for tech in sorted(targets.keys() & locations.keys()):
            if tech in seen or len(locations[tech])!=1:
                raise ValueError('Unsupported tech '+tech)
            seen.add(tech)
            when=' '.join('has_country_flag = '+flag(r,a) for r,a in OPTIONS if r==targets[tech])
            rule=f'\n modifier = {{ factor = 2 {GATE} OR = {{ {when} }} }}\n'
            changes.append((locations[tech][0],rule.encode()))
        if changes:
            for pos,rule in sorted(changes,reverse=True):
                data=data[:pos]+rule+data[pos:]
            out['common/technology/'+path.name]=data.decode().replace('\r\n','\n')
    if seen!=set(targets):
        raise ValueError('Technology set changed')
    return out


def receipts(text,timeline):
    """Each intervention needs exactly one receipt, in the right month and regime."""
    rows={k:{} for k in timeline}
    for line in text.splitlines():
        if 'SSTINV25|' not in line:
            continue
        key,stamp,name=line.split('SSTINV25|',1)[1].strip().split('|')
        if key not in rows or stamp in rows[key] or stamp not in timeline[key]:
            raise ValueError('Unexpected investment identity or date')
        mode='industry' if timeline[key][stamp]=='industry' else 'peace'
        from . import program
        remaining=240-program.day(stamp)//30
        menu={flag(r,a):(gain,payback) for r,a,gain,payback in rank(remaining,mode)}
        if name!='hold' and name not in menu:
            raise ValueError('Investment past break-even deadline')
        rows[key][stamp]=(name,*menu.get(name,(0,0)))
    if any(list(rows[k])!=list(timeline[k]) for k in rows):
        raise ValueError('Incomplete investment ledger')
    return rows
