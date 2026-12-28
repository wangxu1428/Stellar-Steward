"""Scope, causal timing and modifier-order measurements on non-player lab saves."""
from .experiments42 import Study,country,marker,check


def make(case):
    if case in ('scope','clock','clock_control'):
        return scope() if case=='scope' else clock(case=='clock')
    if case in ('phase','phase_control'):
        return phase(case=='phase')
    if case in ('growth','growth_control','growth_placebo'):
        return growth(case)
    if case.removesuffix('_control').removesuffix('_zero') in ('stability','mixed','stacks'):
        from .stack43 import study
        return study(case)
    raise ValueError('unknown study '+case)


def scope():
    p=Study(3)
    p.files['common/scripted_triggers/ssx.txt']='''ssx_capital = {
        is_same_value = event_target:ssx_cap
        owner = { is_same_value = root }
    }'''
    p.files['common/scripted_effects/ssx.txt']='''ssx_forward = {
        if = { limit = { prev = { is_same_value = root } } set_planet_flag = ssx_previous }
        if = { limit = { is_same_value = event_target:ssx_cap } set_planet_flag = ssx_current }
    }'''
    at_star=check('star_is_cap','is_same_value = event_target:ssx_cap')
    at_star+=check('star_prev','prev = { is_same_value = event_target:ssx_home }')
    at_star+=check('star_prevprev','prevprev = { is_same_value = event_target:ssx_cap }')
    at_star+=check('star_prev3','prevprevprev = { is_same_value = root }')
    at_star+='set_planet_flag = ssx_other save_event_target_as = ssx_star'
    at_home='save_event_target_as = ssx_home star = { '+at_star+' }'
    for key,cond in [
        ('exists_first','any_system_planet = { has_planet_flag = ssx_first }'),
        ('exists_other','any_system_planet = { has_planet_flag = ssx_other }'),
        ('one_witness','any_system_planet = { has_planet_flag = ssx_first has_planet_flag = ssx_other }'),
        ('two_witnesses','any_system_planet = { has_planet_flag = ssx_first } any_system_planet = { has_planet_flag = ssx_other }'),
        ('scope_filter','any_system_planet = { has_planet_flag = ssx_first owner = { is_same_value = root } }'),
        ('empty_any','any_system_planet = { has_planet_flag = ssx_never }'),
        ('negated_pair','NOT = { always = yes always = no }'),
        ('nor_pair','NOR = { always = yes always = no }'),
        ('nand_pair','NAND = { always = yes always = no }')]:
        at_home+=check(key,cond)
    at_cap='save_event_target_as = ssx_cap set_planet_flag = ssx_first '
    for key,cond in [('this_cap','this = { is_same_value = event_target:ssx_cap }'),('cap_prev','prev = { is_same_value = root }'),
                     ('root_is_cap','is_same_value = root'),('cap_owner','owner = { is_same_value = root }'),
                     ('nested_prev','owner = { prev = { is_same_value = event_target:ssx_cap } }'),
                     ('scripted','ssx_capital = yes')]:
        at_cap+=check(key,cond)
    at_cap+=' ssx_forward = yes '+check('forward_prev','has_planet_flag = ssx_previous')
    at_cap+=check('forward_this','has_planet_flag = ssx_current')+' solar_system = { '+at_home+' }'
    at_cap+=check('pop_scope','is_same_value = event_target:ssx_cap')
    at_cap+=' colony_event = { id = ssprobe.10 }'
    matrix=''
    for op in ('AND','OR','NOT','NOR','NAND'):
        for a in ('yes','no'):
            for b in ('yes','no'):
                matrix+=check(op+'_'+a+'_'+b,op+' = { always = '+a+' always = '+b+' }')
    p.at(3,'save_event_target_as = ssx_actor capital_scope = { '+at_cap+' } '+
         check('after_cap','is_same_value = event_target:ssx_actor')+
         ' country_event = { id = ssprobe.12 days = 2 }'+matrix)
    p.events.append('''colony_event = {
      id = ssprobe.10 is_triggered_only = yes hide_window = yes
      trigger = { has_planet_flag = ssx_first }
      immediate = { '''+check('planet_self','is_same_value = event_target:ssx_cap')+
        check('planet_from','from = { is_same_value = event_target:ssx_actor }')+
        check('planet_root','is_same_value = root')+
        ' owner = { country_event = { id = ssprobe.11 } } } }')
    p.events.append(country(11,check('nested_root','is_same_value = event_target:ssx_actor')+
        check('nested_from','from = { is_same_value = event_target:ssx_cap }')+
        check('nested_fromfrom','fromfrom = { is_same_value = event_target:ssx_actor }')))
    p.events.append(country(12,check('delayed_target','exists = event_target:ssx_cap')+
        check('delayed_actor','from = { is_same_value = root }')))
    p.at(8,check('fresh_target','exists = event_target:ssx_cap')+
         check('fresh_flag','capital_scope = { has_planet_flag = ssx_first }'))
    return p


def phase(active):
    """Identical pulse and event schedules, with or without paired impulses."""
    p=Study(10)
    p.mods={'edge':'country_base_alloys_produces_add = 13','other':'country_base_alloys_produces_add = 17'}
    p.files['common/on_actions/ssx.txt']='on_monthly_pulse_country = { events = { ssprobe.50 } }'
    def capture(label):
        return ('export_modifier_to_variable = { modifier = country_base_alloys_produces_add variable = ssx_sum } '+
                marker(label,'[This.ssx_sum]',p.metric('alloys'),p.metric('alloys','stock'))+
                check(label+'_edge','has_modifier = ssx_edge')+check(label+'_other','has_modifier = ssx_other'))
    def add(days,name='edge'):
        return f' add_modifier = {{ modifier = ssx_{name} days = {days} }} ' if active else ''
    def remove():
        return ' remove_modifier = ssx_edge ' if active else ''
    p.events.append(country(50,capture('monthly')+
        ' if = { limit = { has_country_flag = ssx_pulse } remove_country_flag = ssx_pulse '+
        add(3)+capture('pulse_change')+' }'))
    p.events.append(country(51,capture('due')+add(3)+capture('due_change')))
    p.events.append(country(52,capture('nested')))
    actions={3:add(5)+capture('write')+capture('second')+'country_event = { id = ssprobe.52 } ',
             29:add(1),59:add(2),89:'country_event = { id = ssprobe.51 days = 1 } ',
             119:'set_country_flag = ssx_pulse ',150:add(2),
             178:add(2)+add(3,'other'),208:add(2),209:add(3),
             236:add(8),239:add(1),269:add(-1)+add(-1),270:remove()}
    days={2,3,4,5,6,7,8,9,13}
    for n in range(1,10):
        days.update(range(n*30-4,n*30+6))
    for day in sorted(days):
        p.at(day,capture('before')+actions.get(day,'')+capture('after'))
    return p


def growth(case):
    p=phase(case!='growth_control')
    if case=='growth_placebo':
        p.mods={key:'country_base_alloys_produces_add = 0' for key in p.mods}
    measures=[p.value(k,'base = 0 add = trigger:'+k)
              for k in ('pop_amount','planet_stability','free_amenities','num_unemployed')]
    jobs=[p.metric(k,'jobs') for k in ('foundry','fabricator','farmer','miner','technician','civilian')]
    extra='capital_scope = { '+marker('residents',*measures)+marker('workers',*jobs)+' }'
    p.events.append(country(53,extra))
    p.files['common/on_actions/ssx.txt']='on_monthly_pulse_country = { events = { ssprobe.50 ssprobe.53 } }'
    return p


def clock(active):
    p=Study(5)
    p.mods={'tick': 'country_base_alloys_produces_add = 11','long':'country_base_alloys_produces_add = 7'}
    p.files['common/on_actions/ssx.txt']='on_monthly_pulse_country = { events = { ssprobe.20 } }'
    net=p.metric('alloys')
    stock=p.metric('alloys','stock')
    def sample(label):
        return ('export_modifier_to_variable = { modifier = country_base_alloys_produces_add variable = ssx_total } '+
                marker(label,'[This.ssx_total]',net,stock)+
                check(label+'_flag','has_country_flag = ssx_timer')+
                check(label+'_mod','has_modifier = ssx_tick'))
    p.events.append(country(20,sample('monthly')))
    p.events.append(country(21,sample('instant')))
    p.events.append(country(22,sample('delayed')))
    for day in [2,3,4,5,6,7,8,9,15,25,27,28,29,30,31,32,34,44,57,58,59,60,61,62,65,87,88,89,90,91,92,118,119,120,121,122,145]:
        body=sample('before')
        if day==3:
            body+='set_timed_country_flag = { flag = ssx_timer days = 3 } '
            if active:
                body+='add_modifier = { modifier = ssx_tick days = 3 } '
            body+=marker('call_begin',1)+'country_event = { id = ssprobe.21 } '+marker('call_end',1)
            body+='country_event = { id = ssprobe.22 days = 3 } '
        if active:
            if day==28:
                body+='add_modifier = { modifier = ssx_long days = -1 } '
            if day==31:
                body+='add_modifier = { modifier = ssx_long days = -1 } '
            if day==59:
                body+='add_modifier = { modifier = ssx_tick days = 30 } '
            if day==61:
                body+='remove_modifier = ssx_long '
        p.at(day,body+sample('after'))
    return p
