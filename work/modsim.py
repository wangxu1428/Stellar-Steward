# Exercise parsable scripts on controlled fixtures, not a substitute for game execution.
from modcheck import *
import operator, random, itertools
ops={'=':operator.eq,'<':operator.lt,'>':operator.gt,'<=':operator.le,'>=':operator.ge}
def clause(o,k):return next((op,v) for a,op,v in o if a==k)
class Run:
    def __init__(self,**scenario):
        self.d=dict(empire_size=216,has_planetary_ascension_tier=0,num_planetary_ascension_tiers=0,num_ascension_perk_slots=3,num_owned_planets=3,controlled_systems=25,pop_amount=100000,num_districts=21,free_jobs=0,num_unemployed=0,free_amenities=25,free_housing=1000,organic_pops_last_month_growth=5,artificial_pops_last_month_growth=0,num_tradition_categories=0,owner=True,has_force_of_will_dlc=True,ideology=True,num_ascension_perks=2)
        self.d.update(num_active_tenets=0,custodian=False,sapient_pop_amount=0,
                      planet_stability=50,planet_garrison_strength=0,
                      max_naval_capacity=0,used_naval_capacity_integer=0)
        self.d.update(scenario);self.m={};self.targets={}
    def complexval(self,k,params):
        if k=='num_assigned_jobs':return self.d.get('jobs',{}).get(get(params,'job'),0)
        if k=='free_jobs_of_type':return self.d.get('open_jobs',{}).get(get(params,'job'),0)
        if k=='count_starbase_modules':return self.d.get('modules',{}).get(get(params,'type'),0)
        if k=='num_districts':return self.d[k]
        kind={'resource_income_compare':'flow','resource_stockpile_compare':'stock','market_resource_price':'price','get_tenet_tier':'tier'}[k]
        return self.d.get(kind+'_'+(get(params,'resource') or get(params,'tenet')),0)
    def val(self,v):
        if v.startswith('prev.'):v=v[5:]
        if v=='value:potential_revolt_situation_monthly_progress_estimation':
            return self.d['potential_revolt_situation_monthly_progress_estimation']
        if v.startswith('leader.trigger:'):return self.d['leader'][v.split(':')[-1]]
        if v=='trigger:empire_sprawl_over_cap':return max(0,self.d['empire_size']-100)
        if v.startswith('owner.'):v=v[6:]
        if v.startswith('modifier:'):return self.d.get(v,0)
        if v.startswith('trigger:'):return self.d[v[8:]]
        if v.startswith('value:'):
            n=0
            for k,op,y in sv[v[6:]]:
                if k=='complex_trigger_modifier':
                    assert get(y,'mode')=='add'
                    n+=self.complexval(get(y,'trigger'),get(y,'parameters'))
                elif k=='base':n=self.val(y)
                elif k=='add':n+=self.val(y)
                elif k=='min':n=max(n,self.val(y))
                elif k=='mult':n*=self.val(y)
                else:raise ValueError(k)
            return n
        if v in self.m:return self.m[v]
        return float(v)
    def test(self,o):return all(self.one(*a) for a in o)
    def one(self,k,op,v):
        if k in ('is_situation_type','current_situation_approach','is_owned_by','species_has_happiness_with_owner'):
            return self.d.get(k)==v
        if k in ('planet_stability','planet_garrison_strength','pop_amount','situation_progress','situation_monthly_progress'):
            return ops[op](self.d[k],self.val(v))
        if k=='has_active_event':
            assert len(v)==1 and not v[0][1]
            return v[0][0] in self.d.get(k,[])
        if k=='any_owned_species':return any(Run(**c).test(v) for c in self.d.get(k,[]))
        if k=='any_situation':return any(Run(**c).test(v) for c in self.d.get('every_situation',[]))
        if k=='target':return isinstance(self.d.get(k),dict) and Run(**self.d[k]).test(v)
        if k=='planet':return isinstance(self.d.get(k),dict) and Run(**self.d[k]).test(v)
        if k=='has_holding':
            assert get(v,'owner')=='owner.overlord'
            return get(v,'holding') in self.d.get('overlord_holdings',[])
        if k=='years_passed':return ops[op](self.d.get(k,0),self.val(v))
        if k=='is_researching_technology':return v in self.d.get(k,[])
        if k=='has_migration_control':return bool(self.d.get(k,False))==(get(v,'type')=='yes')
        if k in ('is_controlled_by','is_pop_category','is_planet_class'):return self.d.get(k)==v
        if k=='colony_age':return ops[op](self.d.get(k,0),self.val(v))
        if k=='habitability':
            op,t=clause(v,'value')
            who=get(v,'who')
            if who.startswith('event_target:') and who.split('.')[0][13:] not in self.targets:return False
            return ops[op](self.d.get('habitability',0),self.val(t))
        if k=='leader_class':return self.d.get(k)==v
        if k=='leader':return bool(self.d.get('leader')) and Run(**self.d['leader']).test(v)
        if k=='exists' and v=='leader':return bool(self.d.get('leader'))
        if k=='is_variable_set':return v in self.m
        if k=='fromfrom':return self.test(v)
        if k in ('is_ship_class','is_ship_size','is_megastructure_type'):return self.d.get(k)==v
        if k=='free_building_slots':return ops[op](self.d.get(k,0),self.val(v))
        if k=='num_free_districts':
            op,t=clause(v,'value')
            return ops[op](self.d.get('free_districts',{}).get(get(v,'type'),0),self.val(t))
        if k=='num_zones':
            op,t=clause(v,'value')
            return ops[op](self.d.get('zones',{}).get(get(v,'type'),0),self.val(t))
        if k=='always':return v=='yes'
        if k=='any_country':return any(Run(**c).test(v) for c in self.d.get('contacts',[]))
        if k=='is_country_type':return self.d.get('type')==v
        if k=='has_communications':return self.d.get('known',False)
        if k=='solar_system':return Run(**self.d.get('solar_system',{})).test(v)
        if k=='any_system_planet':return any(Run(**rec).test(v) for rec in self.d.get('any_system_planet',[]))
        if k in ['AND','owner','any_owned_pop_group','ideology','federation','root']:return self.test(v)
        if k=='is_ideology_custodian':return self.d['custodian']
        if k in ['NOT','NAND']:return not self.test(v)
        if k in ['OR','NOR']:return any(self.one(*t) for t in v)==(k=='OR')
        if k=='exists' and v.startswith('event_target:'):return v[13:] in self.targets
        if k=='exists':return self.d.get(v,False)
        if k in st:return self.test(st[k])==(v=='yes')
        if k.startswith('check_variable') or k in ('get_tenet_tier','resource_income_compare'):
            op,t=clause(v,'value')
            val=self.val(get(v,'which')) if k.startswith('check_variable') else self.complexval(k,v)
            return ops[op](val,self.val(t))
        if v in ['yes','no']:return bool(self.d.get(k,False))==(v=='yes')
        if k in ('has_loyalty','federation_cohesion'):return ops[op](self.d.get(k,0),self.val(v))
        if k in ('sapient_pop_amount','free_jobs','num_unemployed','free_housing','free_amenities','num_ascension_perks','num_tradition_categories','num_active_tenets'):
            return ops[op](self.d[k],self.val(v))
        if k=='can_buy_on_market':return not self.d.get('no_market',False)
        if k.startswith('has_') or k in ['uses_district_set','can_research_technology','can_work_specific_job','is_in_federation_with','is_guaranteeing']:
            return v in self.d.get(k,[])
        raise ValueError((k,v))
    def execute(self,o):
        last=None
        for k,_,v in o:
            if k=='limit':continue
            if k=='if':
                last=self.test(get(v,'limit'))
                if last:self.execute(v)
            elif k=='else':
                assert last is not None
                if not last:self.execute(v)
            elif k=='while':
                # The generated loops have one literal count, never an
                # unbounded game-state condition or a mutation of the bound.
                counts=allv(v,'count')
                if len(counts)!=1 or not str(counts[0]).isdigit() or 'limit' in keys(v):
                    raise ValueError('Expected a fixed-count while')
                body=[row for row in v if row[0]!='count']
                for _ in range(int(counts[0])):self.execute(body)
            elif k in ('every_situation','every_owned_starbase','every_owned_megastructure','every_owned_planet','every_owned_leader','every_owned_pop_group','every_relation','every_subject'):
                parent=self.d
                for record in parent.get(k,[]):
                    self.d={**parent,**record}
                    if self.test(get(v,'limit',[])):self.execute(v)
                self.d=parent
            elif k=='target':
                parent=self.d
                self.d={**parent,**parent['target']}
                try:self.execute(v)
                finally:self.d=parent
            elif k in ('root','owner','prev','federation'):self.execute(v)
            elif k.startswith('event_target:'):
                # Only the target's identity survives in this fixture model.
                # See scripted_effects/01_start_of_game_effects.txt, human_species.
                assert all(op=='save_event_target_as' for op,_,_ in v),v
                parent=self.d
                self.d=dict(name=self.targets[k[13:]])
                try:self.execute(v)
                finally:self.d=parent
            elif k=='save_event_target_as':self.targets[v]=self.d.get('name','unnamed')
            elif k=='clear_variable':self.m.pop(v,None)
            elif k in ('carrier_event','country_event'):pass
            elif k.startswith('sst_'):self.execute(group('scripted_effects')[k])
            elif k in ('set_country_flag','remove_country_flag'):
                flags=set(self.d.get('has_country_flag',[]))
                if k=='set_country_flag':flags.add(v)
                else:flags.discard(v)
                self.d['has_country_flag']=flags
            elif k=='create_ship_design':self.pending=get(v,'design')
            elif k=='add_ship_design':
                assert v=='last_created_design' and self.pending
                self.d.setdefault('designs',[]).append(self.pending)
                self.pending=None
            elif k=='export_trigger_value_to_variable':self.m[get(v,'variable')]=self.d[get(v,'trigger')]
            elif k in ['set_carrier_flag','remove_carrier_flag']:
                flags=set(self.d.get('has_carrier_flag',[]))
                if k=='set_carrier_flag':flags.add(v)
                else:flags.discard(v)
                self.d['has_carrier_flag']=flags
            elif k in ['round_variable','floor_variable','ceiling_variable']:self.m[v]={'round_variable':round,'floor_variable':math.floor,'ceiling_variable':math.ceil}[k](self.m[v])
            else:
                a=get(v,'which');b=self.val(get(v,'value'))
                if k=='set_variable':self.m[a]=b
                else:self.m[a]={'multiply_variable':operator.mul,'divide_variable':operator.truediv,'change_variable':operator.add,'subtract_variable':operator.sub}[k](self.m[a],b)
    def page(self,i):
        self.targets={}
        self.m={k:v for k,v in self.m.items() if k.startswith('ssw_')}
        self.execute(get(ev[i],'immediate'))
        descs=[v if isinstance(v,str) else get(v,'text') for v in allv(ev[i],'desc') if isinstance(v,str) or self.test(get(v,'trigger'))]
        assert len(descs)==1,(i,descs,self.d)
        self.text=strings[descs[0]]
        assert not set(re.findall(r'\[Root\.(sst_\w+)\]',self.text))-self.m.keys()
        for k in [k for k in self.m if k.startswith('sst_')]:assert math.isfinite(self.m[k])
        return {k[4:]:v for k,v in self.m.items() if k.startswith('sst_')}
    def choose(self,i,name):
        o=next(o for o in allv(ev[i],'option') if get(o,'name')==name and self.test(get(o,'trigger',[])))
        assert self.test(get(o,'trigger',[]))
        self.execute(get(o,'hidden_effect'))
        assert all(k.startswith('ssw_') for k in self.m),self.m
    def plans(self):return [k for k,v in auto.items() if self.test(get(v,'available'))]
    def rule(self,k):return self.test(st['sst_'+k])
    def emergency(self,k):return self.test(get(exc['sst_'+k],'available'))
s=Run(has_mining_designation=True,free_jobs=31)
assert not s.plans()
s.d['free_jobs']=30
assert s.plans()==['sst_normal_mining']
s.d.update(has_building_construction=True,num_unemployed=500)
assert not s.plans()
s.d.update(has_building_construction=False,free_housing=29)
assert s.emergency('prepare_homes')
s.d['free_housing']=-10
assert not s.emergency('prepare_homes')

def verify_housing_coverage():
    common=game/'common'
    native=get(parse(read(common/'colony_automation_exceptions/00_crisis_exceptions.txt')),'automate_building_housing')
    early=exc['sst_prepare_homes']
    for rule in (native,early):
        assert get(rule,'category')=='planet_automation_housing' and get(rule,'emergency')=='yes'
    urban=parse(read(common/'districts/00_urban_districts.txt'))
    ring=parse(read(common/'districts/04_ringworld_districts.txt'))
    failures=[]
    for world in ('standard','shattered_ring_world','ring_world'):
        full=world=='ring_world'
        for kind in ('city','hive','nexus'):
            district=('district_rw_' if full else 'district_')+kind
            potential=get(get(ring if full else urban,district),'potential')
            for housing in (-10,0,29,30):
                r=Run(uses_district_set=[world],free_housing=housing,organic_pops_last_month_growth=5,
                      is_regular_empire=kind=='city',is_gestalt=kind!='city',
                      is_hive_empire=kind=='hive',is_machine_empire=kind=='nexus')
                assert r.test(potential),(world,district,'district not eligible')
                native_on=r.test(get(native,'available'))
                mod_on=r.emergency('prepare_homes')
                assert native_on==(housing<0)
                # A negative housing trigger alone is insufficient without a legal priority district.
                native_match=native_on and district in keys(get(native,'prio_districts'))
                mod_match=mod_on and district in keys(get(early,'prio_districts'))
                fallback=full and kind!='nexus' and housing<0
                expected=(housing<0 and not fallback, fallback or 0<=housing<30)
                if (native_match,mod_match)!=expected or mod_on!=expected[1]:
                    failures.append((world,district,housing,native_match,mod_match,mod_on,expected))
    for guard in (dict(is_ai=True),dict(has_building_construction=True),dict(has_carrier_flag=['sst_bypass@owner'])):
        for housing in (-10,29):
            r=Run(uses_district_set=['ring_world'],free_housing=housing,is_regular_empire=True,**guard)
            assert not r.emergency('prepare_homes'),(guard,housing)
    assert not failures,('native match, mod match, mod active, expected matches',failures)

verify_housing_coverage()
s.d.update(has_research_designation=True,has_mining_designation=False,flow_minerals=-10,stock_minerals=60,is_hive_empire=True,is_gestalt=True)
assert not s.plans()
s.d.update(stock_minerals=61)
assert s.plans()==['sst_lean_research']
s.d.update(stock_minerals=59)
assert not s.emergency('restore_minerals')
s.page(2);s.choose(2,'sst_allow')
assert s.emergency('restore_minerals')
s.page(2);s.choose(2,'sst_vanilla')
assert not s.emergency('restore_minerals') and s.plans()==['automate_research_planet']
s.page(2);s.choose(2,'sst_enable');assert not s.plans()
s.d.update(is_ai=True);assert s.plans()==['automate_research_planet']
for hive,machine,r in [(False,False,'consumer_goods'),(True,False,'minerals'),(False,True,'energy')]:
    for n in [5,6,7]:
        t=Run(has_research_designation=True,is_hive_empire=hive,is_machine_empire=machine,is_gestalt=hive or machine,**{'flow_'+r:-2,'stock_'+r:n*2})
        assert bool(t.plans())==(n>6)
for cat in (True,False):
    assert bool(Run(has_foundry_designation=True,is_catalytic_empire=cat,flow_minerals=-100).plans())==cat
    assert bool(Run(has_foundry_designation=True,is_catalytic_empire=cat,flow_food=-100).plans())!=cat
for r in ['energy','minerals','food']:
    t=Run(has_capital_urban_designation=True,**{'flow_'+r:-10})
    assert t.plans()==['sst_capital_'+r]
for stock,flow,answer in [(0,-42,42),(144,-36,12),(0,15,-15),(200,100,-64),(500,-30,0),(0,-95,42)]:
    t=Run(stock_minerals=stock,flow_minerals=flow);assert t.page(3)['q1']==answer
assert Run(no_market=True,flow_alloys=-50).page(3)['q4']==0
r=Run(**{'modifier:empire_size_pops_mult':-.9,'has_ethic':['ethic_absolute_pacifist'],'has_menace_perk':['menp_force_of_will_dominion'],'has_authority':['auth_democratic'],'has_country_flag':['bio_cloning'],'has_tradition':['tr_domination_finish','tr_harmony_kinship'],'has_technology':['tech_psionic_theory'],'has_purity_imperfection_remediation_tradition':True,'empire_size':500})
assert r.page(8)['seven']==90 and r.page(8)['rest']==0
assert r.page(7)['perten']==5 and r.page(7)['gap']==10 and r.page(7)['drop10']==50
r.d.update(has_active_tenet=['tenet_civility'],tier_tenet_civility=3)
r.d['modifier:empire_size_pops_mult']=-1.0
assert r.page(8)['rest']==0 and r.page(11)['roomc']==0
assert r.page(7)['gap']==0 and r.page(7)['drop5']==0
r.d['modifier:empire_size_pops_mult']=-1.05
assert r.page(7)['waste']==5 and r.page(7)['drop25']==0
assert r.page(8)['rest']==5
assert Run(is_megacorp=True).page(10)['pref']==0
assert Run(is_nomadic=True).page(10)['domain']==0
assert Run(is_hive_empire=True,is_gestalt=True).page(9)['availcivic']==10
assert Run(is_machine_empire=True,is_gestalt=True).page(9)['availota']==10
assert Run(is_wilderness_empire=True).page(9)['availdom']==0
assert Run(has_authority=['auth_democratic'],is_egalitarian=True).page(9)['availlib']==10
assert Run(has_authority=['auth_democratic'],is_egalitarian=True,has_civic=['civic_beacon_of_liberty']).page(9)['availlib']==0
s={'size':216,'impact':-25,'unity':59500,'net':306.5,'colonies':-40,'districts':-5}
t=Run(**{'empire_size':s['size'],'modifier:empire_size_penalty_mult':s['impact']/100,'stock_unity':s['unity'],'flow_unity':s['net'],'modifier:empire_size_colonies_mult':s['colonies']/100,'modifier:empire_size_districts_mult':s['districts']/100,'pop_amount':2221,'has_tradition':[k for a,b,p in trees[:3] for k in [a,b]],'num_tradition_categories':3})
x=t.page(5)
assert [x[k] for k in ['n','price','saved','billwait','ascwait']]==[21,2160,190,99,106],x
assert t.page(4)['techpct']==17.4
print('Scenario checks passed: stock, adaptive filters, activation, exclusions, zero cap, costs')
random.seed(342)
N=0
for _ in range(50):
    t=Run(**{'modifier:empire_size_pops_mult':random.choice([0.2,-0.5,-0.8,-1.2,-1]),'empire_size':random.choice([50,99,100,101,2000]),'free_housing':random.randint(-50,200),'num_ascension_perk_slots':random.randint(0,8),'num_tradition_categories':random.choice([0,7]),'has_planetary_ascension_tier':random.randint(0,10),'is_machine_empire':True,'is_gestalt':True,'flow_unity':random.choice([-3,0,20,500])})
    for i in ev:
        t.page(i)
        t.choose(i,'sst_close')
        N+=1
print('Menu render and cleanup simulations',N)
