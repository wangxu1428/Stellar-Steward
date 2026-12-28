from pathlib import Path
from collections import defaultdict
import json, re, math, sys, zipfile, os, shutil
home=Path(__file__).resolve().parent
game=Path(os.environ.get('STELLARIS_DIR','D:/steam/steamapps/common/Stellaris')).resolve()
stage=home/'tmp/joint16-player'
key='stellar_steward'
root=stage/'fixed'/key
version='0.16.0'
name='银河级人工智能 | Stellar Steward'
filelist=set()
def emit(rel,s,bom=False):
    f=root/rel
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(s.strip()+'\n',encoding='utf-8-sig' if bom else 'utf8',newline='\n')
    filelist.add(rel)
desc=f'''version="{version}"
tags={{
    "Gameplay"
    "Utilities"
}}
name="{name}"
supported_version="4.6.*"'''
emit('descriptor.mod',desc)
modfile=root.parent/(key+'.mod')
modfile.write_text(desc+f'\npath="mod/{key}"\n',encoding='utf8')
def bracket(source,k):
    mat=re.search(r'(?m)^\s*'+k+r'\s*=\s*\{',source)
    if not mat: return ''
    n=1
    for i in range(mat.end(),len(source)):
        n+=(source[i]=='{')-(source[i]=='}')
        if not n:return source[mat.end():i]
    raise ValueError(k)
def db(f):return re.sub(r'#.*','',(game/'common'/f).read_text(encoding='utf-8-sig'))
def compact(s):return ' '.join(s.split())
values=['''# On-demand projections. The engine still owns costs, queues and resource spending.
sst_growth = {
    base = 0
    add = trigger:organic_pops_last_month_growth
    add = trigger:artificial_pops_last_month_growth
    min = 0
}
sst_six_growth = { base = 0 add = value:sst_growth mult = 6 }
sst_total_districts = { base = 0 complex_trigger_modifier = { trigger = num_districts parameters = { type = any } mode = add } }
''']
res=['energy','minerals','food','consumer_goods','alloys','volatile_motes','exotic_gases','rare_crystals','sr_living_metal','sr_zro','sr_dark_matter']
for r in res+['influence','unity','physics_research','society_research','engineering_research','trade']:
    values.append(f'''sst_flow_{r} = {{
    base = 0
    complex_trigger_modifier = {{ trigger = resource_income_compare parameters = {{ resource = {r} }} mode = add }}
}}''')
    if r.endswith('research'):continue
    values.append(f'''sst_stock_{r} = {{
    base = 0
    complex_trigger_modifier = {{ trigger = resource_stockpile_compare parameters = {{ resource = {r} }} mode = add }}
}}
sst_in_six_{r} = {{ base = 0 add = value:sst_flow_{r} mult = 6 add = value:sst_stock_{r} }}''')
emit('common/script_values/sst_projection.txt','\n'.join(values))
trig=[]
def tr(k,s):trig.append('sst_'+k+' = {\n    '+s.strip().replace('\n','\n    ')+'\n}\n')
tr('managed','''exists = owner
owner = { is_ai = no }
NOT = { has_carrier_flag = sst_bypass@owner }''')
tr('labour','''OR = {
    num_unemployed > 0
    free_jobs <= 0
    check_variable_arithmetic = { which = trigger:free_jobs value <= value:sst_six_growth }
}''')
tr('new_housing','''sst_managed = yes
has_building_construction = no
free_housing >= 0
check_variable_arithmetic = { which = trigger:free_housing value < value:sst_six_growth }''')
for r in res[:5]:
    tr('low_'+r,f'''resource_income_compare = {{ resource = {r} value < 0 }}
check_variable_arithmetic = {{ which = value:sst_in_six_{r} value <= 0 }}''')
tr('forge_input','''OR = {
    AND = { is_catalytic_empire = yes sst_low_food = yes }
    AND = { is_catalytic_empire = no sst_low_minerals = yes }
}''')
tr('science_input','''OR = {
    AND = { is_hive_empire = yes sst_low_minerals = yes }
    AND = { is_machine_empire = yes sst_low_energy = yes }
    AND = { is_gestalt = no sst_low_consumer_goods = yes }
}''')
tr('input_block','''OR = {
    AND = { has_research_designation = yes owner = { sst_science_input = yes } }
    AND = { has_unity_designation = yes owner = { is_gestalt = no sst_low_consumer_goods = yes } }
    AND = { has_foundry_designation = yes owner = { sst_forge_input = yes } }
    AND = { has_factory_designation = yes owner = { sst_low_minerals = yes } }
    AND = { has_industrial_designation = yes owner = { sst_low_minerals = yes sst_forge_input = yes } }
}''')
tr('domestic_pause','''OR = {
    free_amenities < 0
    has_carrier_flag = unrest_timer
    AND = { planet_stability < 25 pop_amount >= 1000 }
    AND = { has_modifier = instability_join_revolt planet_stability < 35 }
}''')
tr('construction','''has_building_construction = no
sst_domestic_pause = no
sst_labour = yes
sst_input_block = no''')
tr('capital_energy','owner = { sst_low_energy = yes }')
tr('capital_food','owner = { sst_low_energy = no sst_low_food = yes }')
tr('capital_minerals','owner = { sst_low_energy = no sst_low_food = no sst_low_minerals = yes }')
spec=['capital','factory','farming','farming_habitat','fortress','foundry','generator','generator_betharian','industrial','mining','research','trade','unity','urban']
buildings_if={
    'building_organic_sanctuary':'owner = { has_valid_civic = civic_machine_servitor }',
    'building_dread_encampment':'owner = { has_valid_civic = civic_reanimated_armies }',
    'building_military_academy':'owner = { NOT = { has_valid_civic = civic_reanimated_armies } }',
    'building_foundry_1':'has_any_foundry_zone = yes',
    'building_factory_1':'has_any_factory_zone = yes'
}
def candidates(key):
    # Use database identifiers from the installed 4.6 build, with our own selection logic.
    path='colony_automation/00_'+key+'_automation.txt'
    src=db(path)
    binding=re.match(r'\s*(\w+)\s*=',src)[1]
    d=bracket(src,'prio_districts').split()
    z=bracket(src,'prio_zones').split()
    b=re.findall(r'\bbuilding\s*=\s*(\w+)',bracket(src,'buildings'))
    assert b and d and z and all(x.startswith(('district_','zone_','building_')) for x in d+z+b)
    return path,binding,d,z,b
def design(k):
    base={'capital':'capital_urban','farming_habitat':'farming','generator_betharian':'generator'}.get(k,k)
    val=f'has_{base}_designation = yes'
    if k=='unity':val='OR = { has_unity_designation = yes has_designation = col_resort }'
    if base=='farming':val+=(' uses_district_set = habitat' if k.endswith('_habitat') else ' NOT = { uses_district_set = habitat }')
    if base=='generator':
        special='has_deposit = d_betharian_deposit owner = { has_technology = tech_mine_betharian }'
        val+=' '+(special if k.endswith('_betharian') else 'NAND = { '+special+' }')
    return val
def template(name,gate,d,z,b,spec_id):
    items=[]
    for i,item in enumerate(b):
        cond=buildings_if.get(item,'')
        if item=='building_organic_sanctuary' and spec_id=='unity':cond=''
        if cond:cond=' available = { '+cond+' }'
        if item=='building_organic_sanctuary' and spec_id=='capital':cond+=' planet_limit = 2'
        if item=='building_cradle_of_rebirth' and spec_id=='wilderness' and item not in b[:i]:cond+=' planet_limit = 1'
        items.append(f'        {i+1} = {{ building = {item}{cond} }}')
    return '\n'.join([name+' = {','    category = "planet_automation_designation_construction"',
        '    available = { exists = owner '+switch15_gate(spec_id)+gate+' }',
        '    prio_districts = { '+' '.join(d)+' }',
        '    prio_zones = { '+' '.join(z)+' }','    buildings = {',*items,'    }','}'])
exec(compile((home/'switch15.py').read_text(encoding='utf8'),'switch15.py','exec'))
exec(compile((home/'warplan.py').read_text(encoding='utf8'),'warplan.py','exec'))
for k in spec:
    path,base,d,z,b=candidates(k)
    # Mutually exclusive native selectors, never force a build or edit a queue.
    gate=design(k)
    lines=[template(base,gate+' sst_managed = no',d,z,b,k)]
    gate+=' sst_managed = yes sst_construction = yes'
    b=list(dict.fromkeys(b))
    if k=='urban':
        gate+=' has_trade_designation = no'
    if k=='unity':
        gate+=' NOT = { has_designation = col_resort }'
    gate=regular_war(k,gate,d,z,b,lines)
    if k=='capital':
        for r,district in [('energy','generator'),('food','farming'),('minerals','mining')]:
            dz='zone_'+r
            assert dz in z
            lines.append(template('sst_capital_'+r,gate+f' sst_capital_{r} = yes',
                     ['district_'+district]+d,[dz]+[x for x in z if x!=dz],b,k))
        gate+=' NOR = { sst_capital_energy = yes sst_capital_food = yes sst_capital_minerals = yes }'
    gate=focus15(k,gate,d,z,b,lines)
    if k in ['factory','foundry','research','industrial']:
        safe=[x for x in b if '_upkeep_' in x]
        lines.append(template('sst_lean_'+k,gate+' owner = { OR = { resource_income_compare = { resource = minerals value < 0 } resource_income_compare = { resource = energy value < 0 } resource_income_compare = { resource = consumer_goods value < 0 } resource_income_compare = { resource = food value < 0 } } }',d,z,safe+[x for x in b if x not in safe],k))
        gate+=' owner = { NOR = { resource_income_compare = { resource = minerals value < 0 } resource_income_compare = { resource = energy value < 0 } resource_income_compare = { resource = consumer_goods value < 0 } resource_income_compare = { resource = food value < 0 } } }'
    if k=='mining':b.sort(key=lambda x:'purification' not in x)
    lines.append(template('sst_normal_'+k,gate,d,z,b,k))
    emit('common/'+path,'\n\n'.join(lines))
exec(compile((home/'special.py').read_text(encoding='utf8'), 'special.py','exec'))
tr('covered','OR = { '+' '.join('has_'+x+'_designation = yes' for x in ['capital_urban','factory','farming','fortress','foundry','generator','industrial','mining','research','trade','unity','urban'])+' '+extra_designs+' }')
tr('reopen','''sst_managed = yes
has_carrier_flag = sst_jobs@owner
num_unemployed > 0''')
emit('common/scripted_triggers/sst_rules.txt','\n'.join(trig))
extras=['''sst_prepare_homes = {
    category = "planet_automation_housing"
    emergency = yes
    available = {
        OR = {
            AND = { sst_new_housing = yes '''+switch15_housing()+''' }
            # Vanilla 4.6.2 covers only district_rw_nexus on full rings in a shortage.
            AND = {
                sst_managed = yes '''+switch15_housing()+'''
                has_building_construction = no
                free_housing < 0
                uses_district_set = ring_world
                owner = { is_machine_empire = no }
            }
        }
    }
    prio_districts = {
        district_city district_hive district_nexus district_hab_housing district_arcology_housing
        district_rw_city district_rw_hive district_rw_nexus
    }
}
''']
for r,jobs in [('minerals',['miner','mining_drone']),('energy',['technician','technician_drone']),('food',['farmer','agri_drone']),('consumer_goods',['artisan','artisan_drone']),('alloys',['foundry','fabricator']),('amenities',['entertainer','maintenance_drone'])]:
    category='amenities' if r=='amenities' else 'designation_construction'
    test='free_amenities < 0' if r=='amenities' else 'owner = { sst_low_'+r+' = yes }'
    if r in ('food','alloys'):test='owner = { OR = { sst_low_'+r+' = yes sst_war_'+r+' = yes } }'
    if r=='alloys':test+=' owner = { sst_forge_input = no }'
    if r=='consumer_goods':test+=' owner = { sst_low_minerals = no }'
    changes=[]
    for job in jobs:
        changes.append(f'''        sst_restore_{job} = {{
            available = {{
                has_forbidden_jobs = {job}
                NOT = {{ has_available_jobs = {job} }}
                any_owned_pop_group = {{ can_work_specific_job = {job} }}
            }}
            job = {job}
            amount = 1
        }}''')
    extras.append('\n'.join([f'sst_restore_{r} = {{',f'    category = "planet_automation_{category}"',
      '    should_ai_use_job_micro = yes','    emergency = yes','    available = { sst_reopen = yes '+switch15_job(r)+test+' }',
      '    job_changes = {',*changes,'    }','}']))
emit('common/colony_automation_exceptions/sst_emergencies.txt','\n\n'.join(extras))
# The war ledger shifts fixed-size counters monthly. No monthly colony iteration.
events=[]
loc={}
def L(k,cn,en=None):
    loc[k]=(cn,en or cn)
    return k
def B(i,name,action='',when=''):
    target='carrier_event = { id = sstew.'+str(i)+' }' if i else ''
    return 'option = { name = '+name+(' trigger = { '+when+' }' if when else '')+' hidden_effect = { '+action+' '+target+' } }'
def mathv(k,ref,*calc):
    v='sst_'+k
    code=[f'set_variable = {{ which = {v} value = {ref} }}']
    for sym,val in calc:
        op={'+':'change','-':'subtract','*':'multiply','/':'divide'}[sym]
        code.append(f'{op}_variable = {{ which = {v} value = {val} }}')
    return '\n'.join(code)
def Cond(test,yes,no=''):
    return 'if = { limit = { '+test+' } '+yes+' }'+(' else = { '+no+' }' if no else '')
def check(k,cmp,v):return f'check_variable = {{ which = sst_{k} value {cmp} {v} }}'
def low(k,floor=0):return Cond(check(k,'<',floor),mathv(k,floor))
def rd(k,n=0):
    if not n:return 'round_variable = sst_'+k
    return f'multiply_variable = {{ which = sst_{k} value = {10**n} }} round_variable = sst_{k} divide_variable = {{ which = sst_{k} value = {10**n} }}'
def block(body):return '\n'.join(body)
_joint_defs={}
_joint_calls={}
def joint_effect(text):
    # A common prefix must be a sibling call, not a parent. On 4.6.2 six
    # nested scripted calls fail during C++ post-init, even on unopened pages.
    if text not in _joint_defs:
        prefix=max((p for p in _joint_defs if text.startswith(p+'\n')),default='',key=len)
        body=text[len(prefix)+1:] if prefix else text
        if prefix and (body.lstrip().startswith(('else','else_if')) or prefix.count('{')!=prefix.count('}')):
            prefix=''
            body=text
        key='sst_joint_calc_'+str(len(_joint_defs))
        _joint_defs[text]=(key,body)
        _joint_calls[text]=(_joint_calls[prefix]+'\n' if prefix else '')+key+' = yes'
    return _joint_calls[text]
def render(i,cn,en,desc,work,options,pic='engineering_research'):
    p='sstew.'+str(i)
    code=block(work)
    local=sorted(set(re.findall(r'set_variable = \{ which = (sst_\w+)',code)+re.findall(r' variable = (sst_\w+)',code)))
    if isinstance(desc,tuple):desc='desc = '+L(p+'.desc',*desc)
    else:desc='\n'.join('desc = { trigger = { '+test+' } text = '+L(p+'.d'+str(j),zh,eng)+' }' for j,(test,zh,eng) in enumerate(desc))
    # Each page is refreshed on entry. Drop only the outgoing page's data before the next calculation.
    clear=' '.join('clear_variable = '+v for v in local)
    if i>=700 and code and clear:
        code=joint_effect(code)
        clear=joint_effect(clear)
    opts=[o.replace('hidden_effect = {','hidden_effect = { '+clear,1) for o in options]
    events.append('\n'.join(['carrier_event = {','    id = '+p,'    title = '+L(p+'.title',cn,en),
        '    picture = GFX_evt_'+pic,'    is_triggered_only = yes','    trigger = { exists = owner owner = { is_ai = no } }',
        '    immediate = {\n        '+code.replace('\n','\n        ')+'\n    }','    '+desc.replace('\n','\n    '),
        *['    '+o for o in opts],'}']))
L('decision_sst_steward','智能托管 · 星球参谋','Stellar Steward')
L('decision_sst_steward_desc','查看本星建设条件、岗位和资源缺口，比较科研与飞升成本。原生自动化开关决定是否执行建设。','Inspect construction, staffing, reserves and ascension. Native automation remains the master switch.')
L('sst_tip','打开本星报告。免费，不会下单或启动自动建设。','Open this colony report. No charge or orders.')
emit('common/decisions/sst_steward.txt','''
decision_sst_steward = {
    owned_planets_only = yes
    icon = decision_engineering_research
    sound = event_administrative_work
    enactment_time = 0
    potential = { exists = owner is_colony = yes owner = { is_ai = no } }
    effect = { custom_tooltip = sst_tip hidden_effect = { carrier_event = { id = sstew.1 } } }
    ai_weight = { weight = 0 }
}''')
back=B(1,L('sst_back','返回本星报告','Colony report'))
close=B(0,L('sst_close','关闭','Close'))
main=[
 mathv('pop','trigger:pop_amount'),mathv('idle','trigger:num_unemployed'),mathv('free','trigger:free_jobs'),
 mathv('housing','trigger:free_housing'),mathv('amen','trigger:free_amenities'),mathv('pace','value:sst_growth'),rd('pace',2),
 mathv('jobsleft','trigger:free_jobs',('-','value:sst_six_growth')),rd('jobsleft',1)]
zh='§Y[Root.GetName]§!　人口 [Root.sst_pop]　月增 [Root.sst_pace]\\n待业 [Root.sst_idle]　空岗 [Root.sst_free]　住房余量 [Root.sst_housing]　舒适度结余 [Root.sst_amen]\\n半年后空岗估计 [Root.sst_jobsleft]（负数表示缺岗，忽略迁移）。\\n\\n'
en='§Y[Root.GetName]§!  Pops [Root.sst_pop]  Growth [Root.sst_pace]/mo\\nIdle [Root.sst_idle]  Vacant [Root.sst_free]  Housing [Root.sst_housing]  Amenities [Root.sst_amen]\\nVacancies in 6 mo [Root.sst_jobsleft], ignoring migration.\\n\\n'
cases=[
 ('sst_managed = no','本星已改回原版策略。','Vanilla rules selected.'),
 ('owner = { is_wilderness_empire = yes }','荒野按生物质管理，不用普通空岗阈值。保留本类专属建设并避免有建筑在建时追加。','Wilderness. No regular job gate. Wait for ongoing construction.'),
 ('free_housing < 0','住房已经不足。检查原生住房托管和可用区划。','Housing shortage. Check housing automation.'),
 ('free_amenities < 0','舒适度不足。先看现有服务岗位是否被限制。','Amenities low. Check blocked service jobs.'),
 ('sst_new_housing = yes','半年内可能住满，已允许住房托管提前补位。','Housing may run out in 6 months. Early housing allowed.'),
 ('sst_covered = no','特殊规划沿用原版建设，仍可查看本星数据。','Special designation. Vanilla build choices.'),
 ('sst_domestic_pause = yes','检测到动荡风险，暂缓常规扩建。先核对内政预警、岗位和服务供给。','Unrest risk. Pause ordinary expansion and check the domestic report, jobs and services.'),
 ('has_building_construction = yes','有建筑在建，先等完工再评估。','Construction in progress. Wait for completion.'),
 ('sst_input_block = yes','原料预计半年内耗尽，暂缓扩张。查看供需表。','Input exhausted in 6 months. Expansion on hold.'),
 ('sst_labour = no','预计半年内仍有空岗，暂缓为专精追加建设。','Spare jobs cover six months. Hold new capacity.'),
 ('AND = { has_capital_urban_designation = yes sst_capital_energy = yes }','首都优先补电，缺少可用区划时保留其他候选。','Capital prioritizes energy.'),
 ('AND = { has_capital_urban_designation = yes sst_capital_food = yes }','首都优先补粮，缺少可用区划时保留其他候选。','Capital prioritizes food.'),
 ('AND = { has_capital_urban_designation = yes sst_capital_minerals = yes }','首都优先补矿，缺少可用区划时保留其他候选。','Capital prioritizes minerals.'),
 ('always = yes','允许按规划扩建。实际开工仍看原生开关、资源与地块。','Expansion allowed, subject to native checks.')]
conds=[]; exclude=[]
for condition,t,e in cases:
    conds.append((condition+(' NOR = { '+' '.join('AND = { '+x+' }' for x in exclude)+' }' if exclude else ''),zh+'§Y托管判断§!　'+t+'\\n原生自动化与对应分项开启时执行。',en+t+'\\nRequires native automation and its categories.'))
    exclude.append(condition)
render(1,'星球参谋 · 托管判断','Stellar Steward',conds,main,[
 B(0,'sst_nav_1001','owner = { country_event = { id = sstew.1001 } }'),
 B(0,'sst_nav_1201','owner = { country_event = { id = sstew.1201 } }'),
 B(2,L('sst_manage','本星托管和岗位设置','Local automation settings')),
 B(7,L('sst_scale','帝国规模优化 · 查减免','Size optimizer')),
 B(3,L('sst_supply','供需与月单建议','Supply and monthly trades')),
 B(4,L('sst_empire','科研与殖民成本','Research and expansion')),
 B(5,L('sst_cost','传统与行星飞升','Tradition or ascension')),
 B(16,L('sst_govern','本星总督 · 比较空闲人选','Governor alternatives')),
 close],'city_planet')
bypass='has_carrier_flag = sst_bypass@owner'
jobs='has_carrier_flag = sst_jobs@owner'
optin='sst_managed = yes NOT = { '+jobs+' }'
render(2,'本星托管设置','Colony settings',
 ('§Y[Root.GetName]§!　策略只影响本星。\\n\\n智能模式会按劳动力和原料供给筛选建设，住房可提前半年筹备。改回原版会同时关闭岗位恢复。\\n\\n§Y岗位恢复默认关闭。§! 启用后，仅当有人待业、资源告急或舒适度不足时，尝试重新开放相关受限岗位，可能覆盖手动限制。不会主动关闭岗位。\\n\\n下方按钮显示可执行的操作。请在星球界面启用自动化及相应分项。',
  'Settings only affect this colony. Adaptive mode checks labor, input stock and housing.\\n\\nJob recovery is opt-in. In shortages it may reopen restricted jobs if there are unemployed pops. It never explicitly closes jobs. Vanilla mode disables recovery.\\n\\nButtons show actions. Native automation and categories must be enabled.'),[],[
 B(2,L('sst_vanilla','改回原版托管策略','Switch to vanilla'),'set_carrier_flag = sst_bypass@owner remove_carrier_flag = sst_jobs@owner','sst_managed = yes'),
 B(2,L('sst_enable','启用智能托管策略','Enable adaptive rules'),'remove_carrier_flag = sst_bypass@owner',bypass),
 B(2,L('sst_allow','允许恢复受限岗位','Allow reopening restricted jobs'),'set_carrier_flag = sst_jobs@owner',optin),
 B(2,L('sst_deny','关闭岗位恢复','Disable job recovery'),'remove_carrier_flag = sst_jobs@owner',jobs),back,close],'city_planet')
# Market baseline limits come from the earlier independently checked 30-day model.
names=['能量币','矿物','食物','消费品','合金','易爆微粒','异星天然气','稀有水晶','活体金属','泽珞','暗物质']
lots=[100,100,100,50,25,10,10,10,5,5,5]
buy=[42,42,42,21,10,4,4,4,2,2,2]
sell=[64,64,64,32,16,6,6,6,3,3,3]
market=[]
for i,r in enumerate(res):
    market.append('sst_quote_'+r+' = { base = 0 complex_trigger_modifier = { trigger = market_resource_price parameters = { resource = '+r+' amount = 1 trade_type = market_buy } mode = add } }')
emit('common/script_values/sst_quotes.txt','\n'.join(market))
for num,group in [(3,range(5)),(6,range(5,11))]:
    work=[mathv('trade','owner.value:sst_stock_trade'),mathv('cash','owner.value:sst_flow_trade'),
          mathv('budget','sst_trade',('/',6),('+','sst_cash')),low('budget'),
          Cond(check('budget','>','sst_trade'),mathv('budget','sst_trade')),mathv('balance','sst_budget')]
    cn=['§Y库存 / 月净产 / 下单后半年余量 / 月单 / 买价§!']
    en=['§YStock / net / 6mo after / order / buy§!']
    limits=[];elimits=[]
    for i in range(len(res)):
        r=res[i]; t=str(i)
        s='a'+t;f='f'+t;g='g'+t;q='q'+t;p='p'+t
        work.extend([mathv(s,'owner.value:sst_stock_'+r),mathv(f,'owner.value:sst_flow_'+r),mathv(g,'owner.value:sst_in_six_'+r),
            mathv(q,0),mathv(p,0),
            Cond('owner = { can_buy_on_market = '+r+' }',block([mathv(p,'owner.value:sst_quote_'+r),
                Cond(check(g,'<',0),block([mathv(q,'sst_'+g,('/' ,-6)),'ceiling_variable = sst_'+q,Cond(check(q,'>',buy[i]),mathv(q,buy[i]))]),
                Cond(check(f,'>',0),block([mathv(q,'sst_'+f),'floor_variable = sst_'+q,Cond(check(q,'>',sell[i]),mathv(q,sell[i])),'multiply_variable = { which = sst_'+q+' value = -1 }'])))])),
            mathv('soon'+t,'sst_'+s,('+','sst_'+f)),mathv('order'+t,'sst_'+q),
            Cond(check(q,'>',0),mathv('order'+t,0))])
    for sign in ('<=','>'):
        for i in [0,2,1,3,4,5,6,7,8,9,10]:
            t=str(i);k='order'+t
            work.append(Cond(' '.join([check('soon'+t,sign,0),check('q'+t,'>',0),check('p'+t,'>',0)]),block([
                mathv(k,'sst_balance',('/','sst_p'+t)),'floor_variable = sst_'+k,
                Cond(check(k,'>','sst_q'+t),mathv(k,'sst_q'+t)),
                mathv('spend','sst_'+k,('*','sst_p'+t)),mathv('balance','sst_balance',('-','sst_spend')),low('balance')])))
    work.extend([mathv('spent','sst_budget',('-','sst_balance')),rd('spent',2),rd('budget',2)])
    for i in group:
        r=res[i];t=str(i);s='a'+t;f='f'+t;g='g'+t;q='order'+t;p='p'+t
        work.extend([mathv('post'+t,'sst_'+q,('*',6),('+','sst_'+g)),rd('post'+t,1),rd(s),rd(f,1),rd(p,2)])
        line='  '.join('[Root.sst_'+k+']' for k in [s,f,'post'+t,q,p])
        cn.append('§H'+names[i]+'§!　'+line)
        en.append('£'+r+'£ '+line)
        if (buy[i],sell[i]) not in limits:limits.append((buy[i],sell[i]))
    cn+=['§G正买§!　§H负卖§!　0 不动。第三列为负仍需补产。','两页合计月买入约 [Root.sst_spent]，贸易额月预算 [Root.sst_budget]。','按现价先补下月告急项，卖出只动月盈余。','国内基准月买/卖参考　'+('基础 42/64　消费品 21/32　合金 10/16' if num==3 else '前三项 4/6　后三项 2/3'),'已有月单、成交价和银河交易会改变结果。请核价后手动下单。']
    en+=['Positive buys, negative sells. Negative 6mo means short.','Both pages cost ~[Root.sst_spent] of [Root.sst_budget]/mo. Immediate deficits first.','Domestic baseline buy/sell '+('basics 42/64, goods 21/32, alloys 10/16.' if num==3 else 'first 3 4/6, last 3 2/3.'),'Check prices, existing orders and external trades. Manual orders only.']
    render(num,'半年供需 · '+('基础物资' if num==3 else '战略资源'),'Resource outlook',('\\n'.join(cn),'\\n'.join(en)),work,[
      B(6,L('sst_rare','战略资源','Strategic resources')) if num==3 else B(3,L('sst_basic','基础物资','Basic resources')),back,close],'city_planet')
def size_model():
    w=[mathv('size','owner.trigger:empire_size'),mathv('stock','owner.value:sst_stock_unity'),mathv('net','owner.value:sst_flow_unity'),
       mathv('impact',1,('+','owner.modifier:empire_size_penalty_mult')),low('impact'),
       mathv('taxable','sst_size',('-',100)),low('taxable'),
       mathv('over','sst_taxable',('*','sst_impact')),
       mathv('tech',1,('+','owner.modifier:tech_cost_empire_size_mult')),low('tech'),
       mathv('trad',1,('+','owner.modifier:tradition_cost_empire_size_mult')),low('trad')]
    for a in ['tech','trad']:
        w.append(mathv(a+'pct','sst_over',('*','sst_'+a),('*',0.2)))
        w.append(mathv(a+'mul','sst_'+a+'pct',('/',100),('+',1)))
    return w
sci=size_model()+[mathv('pen','sst_impact',('-',1),('*',100)),mathv('agenda','sst_over',('*',0.1)),
  mathv('extra',1,('+','owner.modifier:empire_size_colonies_mult')),low('extra'),
  mathv('totalmod',1,('+','owner.modifier:empire_size_mult')),low('totalmod'),
  mathv('addsize','sst_extra',('*','sst_totalmod'),('*',20)),mathv('excess','sst_size',('+','sst_addsize'),('-',100)),low('excess'),
  mathv('netextra','sst_excess',('-','sst_taxable'),('*','sst_impact'),('*',0.002)),
  mathv('need','sst_netextra',('*','sst_tech'),('/','sst_techmul'),('*',100)),
  mathv('needun','sst_netextra',('*','sst_trad'),('/','sst_tradmul'),('*','sst_net')),low('needun')]
for i,k in enumerate(['physics','society','engineering']):
    sci.extend([mathv('raw'+str(i),'owner.value:sst_flow_'+k+'_research'),
       mathv('eff'+str(i),'sst_raw'+str(i),('/','sst_techmul')),
       mathv('need'+str(i),'sst_raw'+str(i),('*','sst_need'),('/',100))])
    for t in ['raw','eff','need']:sci.append(rd(t+str(i),2))
for t in ['pen','over','agenda','addsize','techpct','tradpct','need','needun']:sci.append(rd(t,2))
data='\\n'.join(['£'+k+'_research£  '+'   /   '.join('[Root.sst_'+x+str(i)+']' for x in ['raw','eff','need']) for i,k in enumerate(['physics','society','engineering'])])
render(4,'科研 · 扩张代价','Research and growth',
('规模 §Y[Root.sst_size]§!　规模效果 [Root.sst_pen]%　有效超额 [Root.sst_over]\\n科技费用 +[Root.sst_techpct]%　传统 +[Root.sst_tradpct]%　议程 +[Root.sst_agenda]%\\n\\n§Y各系月产 / 扣除规模后的等效产出 / 持平需增产§!\\n'+data+'\\n\\n单增一处殖民地（不含人口和区划）规模约 +[Root.sst_addsize]。研究速度不变时各系需增产 [Root.sst_need]%，凝聚力月净产需增加 [Root.sst_needun] 才能维持长期购买力。','Size [Root.sst_size], effect [Root.sst_pen]%, effective excess [Root.sst_over].\\nTech +[Root.sst_techpct]%, traditions +[Root.sst_tradpct]%, agendas +[Root.sst_agenda]%.\\n\\nOutput / adjusted / extra to break even\\n'+data+'\\n\\nOne colony without pops or districts adds [Root.sst_addsize] size. Need [Root.sst_need]% more science and [Root.sst_needun] more monthly unity.'),sci,[B(5,'sst_cost'),back,close])
def tradkeys():
    for path in sorted((game/'common/tradition_categories').glob('0[01]_*.txt')):
        data=db('tradition_categories/'+path.name)
        pick=lambda k:re.search(k+r'\s*=\s*"?(\w+)',data)[1]
        keys=re.findall(r'\btr_\w+',bracket(data,'traditions'))
        yield (pick('adoption_bonus'),pick('finish_bonus'),keys)
trees=list(tradkeys())
assert len(trees)>=30
def cost_table():
    # Only queried via the ascension page.
    x=[mathv('n',0),mathv('partial',0),mathv('remain',6),mathv('trees',0),mathv('completed',0)]
    for adopt,finish,keys in trees:
        checks=[Cond('owner = { has_tradition = '+k+' }','change_variable = { which = sst_partial value = 1 }') for k in keys]
        normal=block([mathv('partial',0),*checks, 'change_variable = { which = sst_n value = sst_partial }',
           mathv('left',len(keys),('-','sst_partial')),low('left',1),
           Cond(check('left','<','sst_remain'),mathv('remain','sst_left'))])
        x.append(Cond('owner = { has_tradition = '+adopt+' }',block(['change_variable = { which = sst_trees value = 1 }',
          'change_variable = { which = sst_n value = 1 }',
          Cond('owner = { has_tradition = '+finish+' }','change_variable = { which = sst_n value = '+str(len(keys)+1)+' } change_variable = { which = sst_completed value = 1 }',normal)])))
    x+=[mathv('base',0),mathv('next',0)]
    for n in range(60):
        values=[300+(8*(n+i))**1.8 for i in range(6)]
        x+=[Cond(check('n','=',n),block([mathv('next',f'{values[0]:.4f}'),mathv('base',f'{values[0]:.4f}')]+[Cond(check('remain','>',i),f'change_variable = {{ which = sst_base value = {v:.4f} }}') for i,v in enumerate(values[1:],1)]))]
    return x
cost=size_model()+cost_table()+[
 mathv('tier','trigger:has_planetary_ascension_tier'),mathv('slots','owner.trigger:num_ascension_perk_slots'),
 mathv('cap','sst_slots',('-',2)),low('cap'),Cond(check('slots','>=',8),mathv('cap',10)),
 mathv('rate',1,('+','modifier:planetary_ascension_cost_mult')),low('rate',0.1),
 mathv('power',1,('+','owner.modifier:planetary_ascension_effect_mult')),low('power'),
 mathv('sum','owner.trigger:num_planetary_ascension_tiers'),
 mathv('price','sst_sum',('*',0.6),('+',1),('*',10),('*','sst_size'),('*','sst_rate')),
 'export_trigger_value_to_variable = { trigger = num_districts parameters = { type = any } variable = sst_districts }',
 mathv('dp',1,('+','owner.modifier:empire_size_districts_mult')),low('dp'),
 mathv('dc',1,('+','owner.modifier:empire_size_colonies_mult')),low('dc'),
 mathv('pp',1,('+','owner.modifier:empire_size_pops_mult')),low('pp'),
 mathv('mt',1,('+','owner.modifier:empire_size_mult')),low('mt'),
 mathv('col','sst_dc',('*',20)),mathv('district','sst_dp',('*','sst_districts'),('*',0.5)),
 mathv('planet','trigger:pop_amount',('*','sst_pp'),('*',0.005),('+','sst_col'),('+','sst_district'),('*','sst_mt')),
 mathv('cut','sst_power',('*',0.05)),mathv('room','sst_cut',('*',-1),('*','sst_tier'),('+',0.9)),low('room'),
 Cond(check('cut','>','sst_room'),mathv('cut','sst_room')),
 mathv('saving','sst_planet',('*','sst_cut')),mathv('newsize','sst_size',('-','sst_saving')),low('newsize',50),
 mathv('newtax','sst_newsize',('-',100)),low('newtax'),
 mathv('improve','sst_newtax',('*','sst_impact'),('*','sst_tech'),('*',0.002),('+',1)),
 mathv('gain','sst_techmul',('/','sst_improve'),('-',1),('*',100)),
 mathv('post','sst_newtax',('*','sst_impact'),('*','sst_trad'),('*',0.002),('+',1)),
 mathv('bill','sst_base',('*','sst_tradmul')),mathv('nextbill','sst_next',('*','sst_tradmul')),
 mathv('after','sst_base',('*','sst_post')),mathv('saved','sst_bill',('-','sst_after')),
 mathv('billwait','sst_bill',('-','sst_stock')),low('billwait'),
 mathv('ascwait','sst_after',('+','sst_price'),('-','sst_stock')),low('ascwait'),
 Cond(check('net','>',0),block(['divide_variable = { which = sst_billwait value = sst_net } ceiling_variable = sst_billwait','divide_variable = { which = sst_ascwait value = sst_net } ceiling_variable = sst_ascwait'])),
 mathv('categories','owner.trigger:num_tradition_categories')]
for t in ['stock','net','price','nextbill','bill','saved','newsize','gain']:cost.append(rd(t,2 if t in ('net','newsize','gain') else 0))
unlocked=check('tier','<','sst_cap')
locked=check('tier','>=','sst_cap')
unknown='OR = { '+check('categories','<','sst_trees')+' '+check('categories','>','sst_trees')+' '+check('completed','>=',7)+' '+check('n','>=',60)+' }'
known='NOT = { '+unknown+' }'
z1='凝聚力 §Y[Root.sst_stock]§!　月净产 [Root.sst_net]　天赋槽 [Root.sst_slots]\\n本星 [Root.sst_tier] / [Root.sst_cap] 级　帝国累计 [Root.sst_sum] 级\\n'
e1='Unity [Root.sst_stock] ([Root.sst_net]/mo), slots [Root.sst_slots]\\nLocal tier [Root.sst_tier]/[Root.sst_cap], total [Root.sst_sum]\\n'
z2='下一传统约 [Root.sst_nextbill]，还需 [Root.sst_remain] 项，合计 [Root.sst_bill]。\\n'
e2='Next [Root.sst_nextbill], [Root.sst_remain] picks cost [Root.sst_bill].\\n'
z3='本星再升一级约 §Y[Root.sst_price]§!，规模降至约 [Root.sst_newsize]，等效科研 +[Root.sst_gain]%。\\n'
e3='Ascend for [Root.sst_price]. Size ~[Root.sst_newsize], science +[Root.sst_gain]%.\\n'
z4='\\n按原版普通传统树及 1 倍费用估算，忽略飞升增产、特殊路线与未来奖励。以游戏实际报价和解锁条件为准。'
e4='\\nStandard 1x tree. No extra output or future perks. Check actual prices.'
render(5,'凝聚力 · 先花在哪里？','Unity and ascension',[
 (unknown+' '+locked,z1+'本星已达当前上限。传统已满或路线无法完整识别。',e1+'Tier capped. Tree complete or not recognized.'),
 (unknown+' '+unlocked,z1+z3+'传统已满或路线无法完整识别。'+z4,e1+e3+'Tree complete or unknown.'+e4),
 (known+' '+locked,z1+z2+'本星已达当前上限，继续解锁天赋槽后再评估。'+z4,e1+e2+'Tier capped. Unlock more slots.'+e4),
 (known+' '+unlocked+' '+check('net','<=',0),z1+z2+z3+'凝聚力未增长，先检查现有库存和维护费。'+z4,e1+e2+e3+'No net unity. Check reserves.'+e4),
 (known+' '+unlocked+' '+check('net','>',0)+' '+check('billwait','<','sst_ascwait'),z1+z2+z3+'本轮传统省 [Root.sst_saved]。§G先点传统§! 约 [Root.sst_billwait] 个月完成，先飞升约 [Root.sst_ascwait] 个月。'+z4,e1+e2+e3+'Traditions first [Root.sst_billwait] mo. Ascend first [Root.sst_ascwait] mo. Prefer traditions.'+e4),
 (known+' '+unlocked+' '+check('net','>',0)+' '+check('billwait','>=','sst_ascwait'),z1+z2+z3+'本轮传统省 [Root.sst_saved]。§G可优先飞升§!，约 [Root.sst_ascwait] 个月完成传统。只点传统约 [Root.sst_billwait] 个月。'+z4,e1+e2+e3+'Ascend first [Root.sst_ascwait] mo. Traditions only [Root.sst_billwait] mo. Ascending does not delay completion.'+e4)
 ],cost,[B(4,'sst_empire'),back,close])
exec(compile((home/'scale.py').read_text(encoding='utf8'), 'scale.py','exec'))
exec(compile((home/'routes.py').read_text(encoding='utf8'), 'routes.py','exec'))
exec(compile((home/'blueprints.py').read_text(encoding='utf8'), 'blueprints.py','exec'))
exec(compile((home/'war.py').read_text(encoding='utf8'),'war.py','exec'))
exec(compile((home/'civil.py').read_text(encoding='utf8'),'civil.py','exec'))
exec(compile((home/'planner10.py').read_text(encoding='utf8'),'planner10.py','exec'))
exec(compile((home/'joint11.py').read_text(encoding='utf8'),'joint11.py','exec'))
exec(compile((home/'fleet12.py').read_text(encoding='utf8'),'fleet12.py','exec'))
exec(compile((home/'package11.py').read_text(encoding='utf8'),'package11.py','exec'))
exec(compile((home/'tech12.py').read_text(encoding='utf8'),'tech12.py','exec'))
exec(compile((home/'joint12.py').read_text(encoding='utf8'),'joint12.py','exec'))
for unit13 in ('move13','build13','draw13','growth13','route13','frontier13','joint13'):
    exec(compile((home/(unit13+'.py')).read_text(encoding='utf8'),unit13+'.py','exec'))
for unit14 in ('labor14','yard14','flow14','crisis14','joint14','hzpages14','civil14','arrival14'):
    exec(compile((home/(unit14+'.py')).read_text(encoding='utf8'),unit14+'.py','exec'))
joint14_init()
crisis14_init(1001,'sst_nav_1001')
civil14_init(1001,'sst_nav_1001')
arrival14_init(1101,'sst_nav_1101')
for unit15 in ('hand15','campaign15','compare49'):
    exec(compile((home/(unit15+'.py')).read_text(encoding='utf8'),unit15+'.py','exec'))
switch15_init()
hand15_init()
compare49_init()
campaign15_init()
emit('common/scripted_effects/sst_joint11.txt','\n'.join(name+' = {\n'+body+'\n}' for name,body in _joint_defs.values()))
emit('events/sst_steward_events.txt','namespace = sstew\n\n'+'\n\n'.join(events))
for i,lang in enumerate(['simp_chinese','english']):
    emit('localisation/'+lang+'/sst_steward_l_'+lang+'.yml','l_'+lang+':\n'+'\n'.join(' '+k+':0 "'+v[i]+'"' for k,v in loc.items()),True)
assert filelist=={f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()}
print('files',len(filelist),'trees',len(trees),'events',len(events),'loc',len(loc))
