"""Generate native priorities and per-country forecasts, shared by the UI and colony logic."""
from hulls import plans
warfields='afcdnlx'  # alloys, food, crystals, yard-days, priced hulls, long hulls, unpriced
charge={'alloys':'a','food':'f','rare_crystals':'c'}
def amounts(a=0,f=0,c=0,d=0,n=1,l=0,x=0):return dict(zip(warfields,(a,f,c,d,n,l,x)))
def preset(k,days):
    p=plans[k].cost
    return amounts(p['alloys'],p.get('food',0),p.get('rare_crystals',0),days,1,int(days>90))
basic=preset('m1',60)
mauler=amounts(86,250,0,75)
weaver=amounts(109,545.5,0,120,1,1)
fleetprices={'corvette':basic,'frigate':preset('f0',90),'cruiser':preset('c0',240),'battleship':preset('b0',480)}
for t in range(1,4):
    fleetprices['mauler_stage_'+str(t)]=mauler
    fleetprices['weaver_stage_'+str(t)]=weaver
def bind(bucket,prices,verb='set'):
    return ' '.join(f'{verb}_variable = {{ which = ssw_{bucket}_{k} value = {v} }}' for k,v in prices.items())
def resetbucket(bucket):return ' '.join('clear_variable = ssw_'+bucket+'_'+k for k in warfields)
def policy(p,source):
    return bind('force',p)+' set_variable = { which = ssw_source value = '+str(source)+' }'
def multi(p,n):return {k:v*n for k,v in p.items()}
bio_ok='country_uses_bio_ships = yes is_beastmasters_empire = no'
metal_ok='uses_standard_ship_sizes = yes country_uses_bio_ships = no'
tr('war_active','is_ai = no is_at_war = yes NOT = { is_variable_set = ssw_paused }')
tr('war_preset','is_variable_set = ssw_source')
tr('war_history','is_variable_set = ssw_live_n check_variable = { which = ssw_live_n value > 0 }')
tr('war_unknown','is_variable_set = ssw_live_x check_variable = { which = ssw_live_x value > 0 }')
tr('war_sample','sst_war_preset = no sst_war_history = no sst_war_unknown = no')
valuation=['sst_yards_here = { base = 0 '+' '.join('complex_trigger_modifier = { trigger = count_starbase_modules parameters = { type = '+t+' include_being_constructed = no } mode = add }' for t in ('shipyard','orbital_ring_shipyard'))+' }']
for tag,module in [('normal','shipyard'),('ring','orbital_ring_shipyard')]:
    valuation.append('sst_yards_'+tag+' = { base = 0 complex_trigger_modifier = { trigger = count_starbase_modules parameters = { type = '+module+' include_being_constructed = no } mode = add } }')
for r,k in list(charge.items())+[('food_buffer','f')]:
    if r=='food_buffer':valuation.append('sst_q_food_buffer = { base = 0 add = value:sst_in_six_food mult = 0.5 }')
    else:valuation.append(f'sst_q_{r} = {{ base = 0 add = value:sst_flow_{r} mult = 3 }}')
    def insufficient(price):return f'check_variable_arithmetic = {{ which = value:sst_q_{r} value < {price} }}'
    tr('need_'+r,'OR = { '+' '.join([
        'AND = { sst_war_preset = yes '+insufficient('ssw_force_'+k)+' }',
        'AND = { sst_war_preset = no sst_war_history = yes '+insufficient('ssw_live_'+k)+' }',
        'AND = { sst_war_sample = yes '+bio_ok+' '+insufficient(mauler[k])+' }',
        'AND = { sst_war_sample = yes '+metal_ok+' '+insufficient(basic[k])+' }'])+' }')
emit('common/script_values/sst_war.txt','\n'.join(valuation))
# Protect imminent shortages before directing spare capacity into a wartime deficit.
order=['energy','food','minerals','consumer_goods','alloys']
for i,r in enumerate(order):
    prefix='sst_war_active = yes '+' '.join('sst_priority_'+s+' = no' for s in order[:i])+' '
    if r=='alloys':test='sst_forge_input = no OR = { sst_need_alloys = yes sst_low_alloys = yes }'
    elif r=='food':test='OR = { sst_low_food = yes AND = { country_uses_bio_ships = yes sst_need_food = yes OR = { sst_need_food_buffer = yes sst_need_alloys = no } } }'
    elif r=='consumer_goods':test='sst_low_consumer_goods = yes sst_low_minerals = no'
    else:test='sst_low_'+r+' = yes'
    tr('priority_'+r,test)
    tr('war_'+r,prefix+'sst_priority_'+r+' = yes')
def first(*groups):return list(dict.fromkeys(a for g in groups for a in g))
def regular_war(k,gate,d,z,b,lines):
    if k not in ('capital','urban','industrial','foundry','factory'):return gate
    for r in order:
        if k in ('industrial','foundry','factory') and r not in ('consumer_goods','alloys'):continue
        if (k,r) in [('factory','alloys'),('foundry','consumer_goods')]:continue
        if r in ('consumer_goods','alloys'):
            typ='foundry' if r=='alloys' else 'factory'
            _,_,ds,zs,bs=candidates(typ)
            # Keep conditional facilities and put upkeep reductions before upgrades.
            bs=sorted(bs,key=lambda t:('_upkeep_' not in t,t!='building_'+typ+'_1'))
        else:
            typ={'minerals':'mining','food':'farming','energy':'generator'}[r]
            ds=['district_'+typ];zs=['zone_'+r];bs=[]
        lines.append(template('sst_war_'+k+'_'+r,gate+' owner = { sst_war_'+r+' = yes }',
                              first(ds,d),first(zs,z),first(bs,b),k))
    gate+=' owner = { NOR = { '+' '.join('sst_war_'+s+' = yes' for s in (
         order if k in ('capital','urban') else ['alloys','consumer_goods'] if k=='industrial' else ['alloys'] if k=='foundry' else ['consumer_goods']))+' } }'
    return gate
def wild_war(name,selector_gate,assertion,d,z,choices,out):
    if name not in ['col_wilderness_'+s for s in ('capital','generator','mining','farming','forge')]:return selector_gate
    safe='sst_managed = yes has_building_construction = no NOR = { num_zones = { type = zone_research_wilderness value > 0 } num_zones = { type = zone_unity_wilderness value > 0 } }'
    # Keep specialized raw production worlds on their own input, except spare food worlds.
    for r,district in [('energy','photosynthesis_fields'),('food','orchard_forests'),('minerals','hollow_mountains'),('alloys','craglands')]:
        if name.endswith('_generator') and r!='energy' or name.endswith('_mining') and r!='minerals':continue
        if name.endswith('_farming') and r not in ('food','alloys'):continue
        if name.endswith('_forge') and r!='alloys':continue
        pred=safe+' owner = { sst_war_'+r+' = yes }'
        if name.endswith('_farming') and r=='alloys':
            pred+=' owner = { resource_income_compare = { resource = food value >= 0 } }'
        zone='zone_'+('foundry' if r=='alloys' else r)+'_wilderness'
        out.append(template('sst_war_'+name+'_'+r,assertion+' '+pred,first(['district_'+district],d),
                            first([zone],z),choices,'wilderness'))
        selector_gate+=' NAND = { '+pred+' }'
    return selector_gate
