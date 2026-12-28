"""Factorial interventions. One change set per settlement on an isolated profile."""
from itertools import combinations

from .experiments42 import Study,marker


COUNTRY={'base':'country_base_alloys_produces_add','global':'country_alloys_produces_mult'}
COLONY={'stab':'planet_stability_add','stabmul':'planet_stability_mult',
        'jobs':'planet_jobs_produces_mult','ores':'planet_jobs_alloys_produces_mult',
        'forge':'planet_metallurgists_produces_mult',
        'flat':'planet_metallurgists_alloys_produces_add','local':'planet_metallurgists_alloys_produces_mult'}
SIZE={'base':7,'global':'0.25','jobs':'0.4','ores':'0.25','forge':'0.2','flat':2,'local':'0.5'}
STEPS=(0,1,10,24,45,-1,-10,-20,-27,-28,-35,-45,-60,-75,-90,0)
FACTORS=tuple(tuple(c) for n in (0,1,2) for c in combinations(SIZE,n))+(
    ('base','global','jobs'),('jobs','ores','forge','local'),
    ('jobs','ores','forge','local','flat'),tuple(SIZE),tuple(reversed(SIZE)),())
MIXED=((0,0),(5,0),(0,'0.1'),(5,'0.1'),(5,'-0.1'),(-15,'0.1'),
       (-15,'-0.1'),(35,'-0.5'),(35,0),(0,'-0.5'),(-40,'0.25'),(0,0))


def exports(mapping,label):
    effects=[]
    values=[]
    for k,field in mapping.items():
        effects.append('export_modifier_to_variable = { modifier = '+field+' variable = ssx_'+k+' }')
        values.append('[This.ssx_'+k+']')
    return ' '.join(effects)+marker(label,*values)


def plan(case):
    if case=='stability':
        return [dict(stab=q) if q else {} for q in STEPS]
    if case=='stacks':
        return [{k:SIZE[k] for k in keys} for keys in FACTORS]
    if case=='mixed':
        return [dict((k,v) for k,v in zip(('stab','stabmul'),row) if v) for row in MIXED]
    raise ValueError('unknown factorial')


def study(case):
    raw=case.removesuffix('_control').removesuffix('_zero')
    control=case.endswith('_control')
    placebo=case.endswith('_zero')
    cases=plan(raw)
    p=Study(len(cases)+1)
    loc=[p.value(k,'base = 0 add = trigger:'+k)
         for k in ('pop_amount','planet_stability','free_amenities','num_unemployed')]
    jobs=[p.metric(k,'jobs') for k in ('foundry','fabricator','farmer','miner','technician','civilian')]
    inner=marker('colony',*loc)+marker('jobs',*jobs)+exports(COLONY,'planet')
    main=marker('wallet',p.metric('alloys'),p.metric('alloys','stock'),p.metric('minerals'))+exports(COUNTRY,'country')
    sample=main+' capital_scope = { '+inner+' } '
    for m,active in enumerate(cases,1):
        apply=[]
        for index,(k,q) in enumerate(active.items()):
            ident=f'test_{m}_{index}'
            p.mods[ident]=(COUNTRY|COLONY)[k]+' = '+str(0 if placebo else q)
            effect=' add_modifier = { modifier = ssx_'+ident+' days = 6 } '
            if k in COLONY:
                effect=' capital_scope = { '+effect+' } '
            if not control:
                apply.append(effect)
        p.at(m*30-4,marker('case',m)+''.join(apply))
    p.at([30*m+d for m in range(1,len(cases)+1) for d in (-1,0,3)],sample)
    return p
