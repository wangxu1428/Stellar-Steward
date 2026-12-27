"""Raw labor alternatives for the joint planner, independent of world11's chosen ledger."""

LA14_OPEN_LABELS = {
    'a': ('现有冶金岗', 'Open alloy jobs'),
    'm': ('现有采矿岗', 'Open mining jobs'),
    'f': ('现有农业岗', 'Open farming jobs'),
    'e': ('现有发电岗', 'Open energy jobs'),
}
LA14_BUILD_LABELS = {
    1: ('采矿区划', 'Mining district'),
    2: ('发电区划', 'Generator district'),
    3: ('农业区划', 'Agriculture district'),
    4: ('一级铸造厂', 'Basic foundry'),
    5: ('先采矿区划，后铸造厂', 'Mine then foundry'),
    6: ('先铸造厂，后采矿区划', 'Foundry then mine'),
}
_la14_sequences = {1:'m', 2:'e', 3:'f', 4:'a', 5:'ma', 6:'am'}
_la14_fields = ('ok','n1','n2','c1','c2','m1','m2','u1','u2')


def _la14_skills():
    # One pass per planet. Floor each group individually: two half-groups
    # may have unrelated skills. "ma" counts a dual-qualified group once.
    skills={}
    for k in LA14_OPEN_LABELS:
        regular,drone=_wljobs[k]
        skills[k]=p10or('root = { is_gestalt = no } can_work_specific_job = '+regular,
                        'root = { is_gestalt = yes } can_work_specific_job = '+drone)
    skills['ma']=p10or(skills['m'],skills['a'])
    init=[mathv('lalocal','prev.trigger:num_unemployed',('/',100)),floor('lalocal')]
    init.extend(mathv('lacan'+k,0) for k in skills)
    size=block([mathv('launits','prev.trigger:pop_group_size',('/',100)),floor('launits')])
    add=[Cond(test,'root = { '+inc('lacan'+k,'sst_launits')+' }') for k,test in skills.items()]
    eligible=('is_unemployed = yes is_being_assimilated = no is_being_purged = no '
              'has_virtual_species_trait = no is_on_slave_market = no '
              'NOR = { is_pop_category = civilian is_pop_category = maintenance_drone }')
    return ['root = { '+block(init)+' }',
            'every_owned_pop_group = { limit = { '+eligible+' } root = { '+size+' } '+
            Cond('root = { '+p10gt('launits')+' }',block(add))+' }',
            'root = { '+block([_wlcap('lacan'+k,'lalocal') for k in skills])+' }']


def _la14_open():
    # The caller may choose ONE role. Each is a separate upper bound, never
    # the sum of several alternative uses of the same unemployed group.
    rows=[]
    for k in LA14_OPEN_LABELS:
        key='laopen'+k
        for i,job in enumerate(_wljobs[k]):
            eligible=('has_available_jobs = '+job+' root = { is_gestalt = '+
                      ('yes' if i else 'no')+' '+p10gt('lacan'+k)+' }')
            take=[mathv('laslots','prev.value:sst_wlopen_'+job,('/',100)),floor('laslots'),
                  _wlcap('laslots','lacan'+k),
                  Cond(p10gt('laslots')+' '+p10eq(key,0),'prev = { save_event_target_as = sst_'+key+'_site }'),
                  inc(key,'sst_laslots')]
            rows.append(Cond(eligible,'root = { '+block(take)+' }'))
    return block(rows)


def _la14_store(i):
    seq=_la14_sequences[i]
    key='la'+str(i)+'_'
    # _bditems reads base time, mineral cost and energy upkeep from vanilla.
    # A second segment starts on first completion. Its upkeep is incremental.
    _,_,time,cost,upkeep=_bditems[seq[0]]
    n='sst_lacan'+seq if len(seq)==1 else 'sst_laq'+seq[0]
    data=dict(ok=1,n1=n,c1=cost,m1=time,u1=upkeep)
    if len(seq)==2:
        _,_,time2,cost2,upkeep2=_bditems[seq[1]]
        data.update(n2='sst_laq'+seq[1],c2=cost2,m2=time+time2,u2=upkeep2)
    return block([mathv(key+field,value) for field,value in data.items()]+
                 ['prev = { save_event_target_as = sst_'+key+'site }'])


def _la14_build():
    # Only standard districts and tier-one foundries. Global free slots plus
    # a compatible zone cannot verify that particular zone's vacant slot.
    gate={k:_bdgate(k) for k in 'mef'}
    gate['a']=('root = { has_technology = '+_bditems['a'][1]+' } free_building_slots > 0 '
               'NOT = { has_modifier = slave_colony } '
               'OR = { has_any_foundry_zone = yes has_mixed_industrial_zone = yes }')
    setup=['root = { '+block([mathv('laallow'+k,0) for k in gate])+' }']
    for k,test in gate.items():
        setup.append(Cond('root = { '+p10gt('lacan'+k)+' } '+test,'root = { '+mathv('laallow'+k,1)+' }'))
    plans=[]
    for i,k in _la14_sequences.items():
        if len(k)!=1:continue
        plans.append(Cond(check('lacan'+k,'>',2),mathv('lacan'+k,2)))
        plans.append(Cond(p10gt('laallow'+k)+' '+check('lacan'+k,'>','sst_la'+str(i)+'_n1'),_la14_store(i)))
    # For two jobs the exact capacity constraints are M, A and their union.
    # Require one full team at each stage. Maximize total teams, then alloys.
    both=[mathv('laqa','sst_lacanma',('-',1)),_wlcap('laqa','lacana'),
          mathv('laqm','sst_lacanma',('-','sst_laqa')),_wlcap('laqm','lacanm'),
          mathv('latotal','sst_laqm',('+','sst_laqa'))]
    better=p10or(check('latotal','>','sst_labest'),
                 check('latotal','=','sst_labest')+' '+check('laqa','>','sst_la5_n2'))
    both.append(Cond(better,block([mathv('labest','sst_latotal'),_la14_store(5),_la14_store(6)])))
    plans.append(Cond(p10gt('laallowm')+' '+p10gt('laallowa')+' '+check('lacanma','>=',2),block(both)))
    available=p10or(*(p10gt('laallow'+k) for k in gate))
    setup.append(Cond('root = { '+available+' }',Cond('has_building_construction = yes',
        'root = { '+inc('labusy',1)+' }','root = { '+block(plans)+' }')))
    scope=('uses_district_set = standard sst_domestic_pause = no NOR = { has_modifier = resort_colony '
           'has_carrier_flag = arcology_project_construction } '
           'root = { is_nomadic = no is_fallen_empire_spiritualist = no NOT = { has_country_flag = fallen_empire_1 } }')
    return Cond(scope,block(setup))


def labor14_calc():
    # The portfolio restarts from raw resources. Ignore previous world11
    # allocations and exclude every tracked vacancy planet from construction.
    steps=[mathv('labusy',0),mathv('labest',0)]
    steps.extend(mathv('laopen'+k,0) for k in LA14_OPEN_LABELS)
    steps.extend(mathv('la'+str(i)+'_'+field,0) for i in _la14_sequences for field in _la14_fields)
    any_open='OR = { '+' '.join('has_available_jobs = '+job for jobs in _wljobs.values() for job in jobs)+' }'
    planet=(_mvcolony+' num_unemployed >= 100 NOT = { has_carrier_flag = virtual_jobs }')
    rows=_la14_skills()+[Cond(any_open,_la14_open(),_la14_build())]
    steps.append(Cond('is_wilderness_empire = no NOT = { has_country_flag = virtual_jobs }',
                      'every_owned_planet = { limit = { '+planet+' } '+block(rows)+' }'))
    return steps
