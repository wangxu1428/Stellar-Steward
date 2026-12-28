"""Isolated lab staffing. A reevaluation is not proof of a changed assignment."""
import math
import re


_GATE='is_multiplayer = no is_ironman = no is_country_type = default has_country_flag = sst19_managed'
_SPARE='OR = { num_unemployed > 0 num_assigned_jobs = { job = civilian value > 0 } }'
_FIELDS=('free_jobs','num_unemployed','free_housing','free_amenities')
_JOBS={
    'energy':('technician','technician_drone'),
    'minerals':('miner','mining_drone'),
    'food':('farmer','agri_drone'),
    'consumer_goods':('artisan','artisan_drone'),
    'alloys':('foundry','fabricator'),
    'amenities':('entertainer','maintenance_drone'),
}


def effect(key,focus):
    """Call once per month from a tagged country's event, with automation_files()."""
    if not isinstance(key,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,42}_c[0-9]+',key):
        raise ValueError('Invalid panel key')
    if focus not in ('industry','balanced'):
        raise ValueError('Unknown staffing focus')
    prefix=f'SSTJOB19|{key}|[GetDate]|'
    values=''.join('|[This.GetSstjob'+letter+']' for letter in 'abcd')
    flag='has_country_flag = sst19_industry'
    if focus=='balanced':
        flag='NOT = { '+flag+' }'
    # A colony-level check delegates acceptance, suitability and assignment to
    # the engine. Never close jobs or move people by force.
    early=''
    if focus=='industry':
        early='''AND = {
                OR = { has_available_jobs = foundry has_available_jobs = fabricator }
                OR = { num_unemployed > 0 num_assigned_jobs = { job = civilian value > 0 } }
            }'''
    return f'''if = {{
    limit = {{ {_GATE} has_country_flag = sstpanel_{key} {flag} }}
    log = "{prefix}pulse|{focus}"
    every_owned_colony = {{
        limit = {{
            OR = {{
                AND = {{
                    owner = {{ NOT = {{ has_country_flag = sstjob19_cooldown }} }}
                    OR = {{ free_housing <= 0 free_jobs > 0 free_amenities < 0 {_SPARE} }}
                }}
                {early}
            }}
        }}
        log = "{prefix}before{values}"
        check_planet_employment = yes
        log = "{prefix}after{values}"
    }}
    if = {{
        limit = {{ NOT = {{ has_country_flag = sstjob19_cooldown }} }}
        set_timed_country_flag = {{ flag = sstjob19_cooldown days = 89 }}
    }}
}}'''


def _restore(resource,jobs):
    category='designation_construction'
    gate=_GATE
    colony=_SPARE
    if resource=='amenities':
        category='amenities'
        colony+=' free_amenities < 0'
    elif resource=='alloys':
        gate+=''' has_country_flag = sst19_industry
            OR = {
                AND = { is_catalytic_empire = yes resource_income_compare = { resource = food value > 0 } }
                AND = { is_catalytic_empire = no resource_income_compare = { resource = minerals value > 0 } }
            }'''
    else:
        gate+=' resource_income_compare = { resource = '+resource+' value < 0 }'
        if resource=='consumer_goods':
            gate+=' resource_income_compare = { resource = minerals value > 0 }'
    entries=[]
    for job in jobs:
        entries.append(f'''        sstjob19_reopen_{job} = {{
            available = {{
                has_forbidden_jobs = {job}
                NOT = {{ has_available_jobs = {job} }}
                any_owned_pop_group = {{ can_work_specific_job = {job} }}
            }}
            job = {job}
            amount = 1
        }}''')
    lines='\n'.join(entries)
    return f'''sstjob19_relief_{resource} = {{
    category = "planet_automation_{category}"
    should_ai_use_job_micro = yes
    emergency = yes
    available = {{ owner = {{ {gate} }} {colony} }}
    job_changes = {{
{lines}
    }}
}}'''


def automation_files():
    """Only supply these files for the two experimental arms, never vanilla."""
    values=[]
    loc=[]
    for letter,field in zip('abcd',_FIELDS,strict=True):
        values.append('sstjob19_'+field+' = { base = 0 add = trigger:'+field+' }')
        loc.append('defined_text = { name = GetSstjob'+letter+' value = value:sstjob19_'+field+' }')
    return {
        'common/colony_automation_exceptions/sstjob19.txt':
            '\n\n'.join(_restore(resource,jobs) for resource,jobs in _JOBS.items()),
        'common/script_values/sstjob19.txt':'\n'.join(values),
        'common/scripted_loc/sstjob19.txt':'\n'.join(loc),
    }


def summarize(text,expected):
    """Check exact monthly instrumentation. expected[key][date] is the focus.

    changed counts colonies with a visible immediate vacancy or idle change;
    this need not reflect gross reassignment or the asynchronous automation.
    """
    if not isinstance(expected,dict) or any(not isinstance(v,dict) for v in expected.values()):
        raise ValueError('Expected a per-country monthly focus schedule')
    counts={key:dict(pulses=0,reevaluations=0,changed=0,free_jobs_delta=0,idle_delta=0)
            for key in expected}
    dates={key:list(schedule) for key,schedule in expected.items()}
    current=None
    before=None
    for line in text.splitlines():
        if 'SSTJOB19|' not in line:
            continue
        if line.count('SSTJOB19|')!=1:
            raise ValueError('Duplicate staffing signal')
        key,date,phase,*fields=line.split('SSTJOB19|',1)[1].strip().split('|')
        if key not in expected or date not in expected[key]:
            raise ValueError('Missing tag or unexpected staffing date')
        stats=counts[key]
        if phase=='pulse':
            focus=expected[key][date]
            if (before is not None or focus not in ('industry','balanced') or fields!=[focus]
                    or dates[key][stats['pulses']:stats['pulses']+1]!=[date]):
                raise ValueError('Invalid staffing marker')
            stats['pulses']+=1
            current=key,date
            continue
        if (current!=(key,date) or len(fields)!=4
                or phase!=('before' if before is None else 'after')):
            raise ValueError('Unpaired staffing check')
        values=list(map(float,fields))
        if not all(map(math.isfinite,values)):
            raise ValueError('Nonfinite staffing metric')
        if before is None:
            before=values
        else:
            stats['reevaluations']+=1
            stats['changed']+=int(before[:2]!=values[:2])
            stats['free_jobs_delta']+=values[0]-before[0]
            stats['idle_delta']+=values[1]-before[1]
            before=None
    if before is not None or any(v['pulses']!=len(dates[k]) for k,v in counts.items()):
        raise ValueError('Incomplete staffing ledger')
    return counts
