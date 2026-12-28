"""Country permissions layered onto existing colony selectors. No direct orders."""

_switch15_jobs=(
    ('minerals','矿物','Minerals'),('energy','能量','Energy'),('food','食物','Food'),
    ('consumer_goods','消费品','Consumer goods'),('alloys','合金','Alloys'),
    ('amenities','舒适度','Amenities'))
_switch15_designs=(
    ('capital','首都','Capital'),('urban','都市','Urban'),
    ('research','科研','Research'),('unity','凝聚力','Unity'),
    ('trade','贸易','Trade'),('fortress','堡垒','Fortress'),
    ('industrial','工业','Industrial'),('factory','工厂','Factory'),
    ('foundry','铸造','Forge'),('mining','矿业','Mining'),
    ('generator','发电','Generator'),('farming','农业','Agriculture'),
    ('generator_betharian','贝塞里安发电','Betharian power'),
    ('farming_habitat','农业居住站','Farm habitat'),
    ('penal','流放地','Penal'),('resort','度假地','Resort'),
    ('slave','奴隶星球','Slave colony'),('wilderness','荒野','Wilderness'))


def _switch15_permit(flag):
    # The engine's category settings and local bypass always retain precedence.
    return (' OR = { sst_managed = no owner = { NOR = { is_variable_set = ssw_hold15 '
            'is_variable_set = '+flag+' } } } ')


def switch15_gate(spec_id):
    assert spec_id in {row[0] for row in _switch15_designs},spec_id
    return _switch15_permit('ssw_skip15_'+spec_id)


def switch15_housing():
    return _switch15_permit('ssw_homes15')


def switch15_job(r):
    assert r in {row[0] for row in _switch15_jobs},r
    return _switch15_permit('ssw_jobs15_'+r)


def focus15(k,gate,d,z,b,lines):
    """Called after the emergency branches, never change a specialist planet."""
    if k not in ('capital','urban'):
        return gate
    focus=[]
    for mode,target in enumerate(('research','foundry','unity'),1):
        flag='sst_focus15_'+k+'_'+target
        # Before looking up an optional variable, require it to be present.
        # Do not copy the target designation or override a reserved specialty.
        safe=' '.join('resource_income_compare = { resource = '+r+' value >= 0 }'
                      for r in (*res[:5],'trade'))
        tr(flag[4:],'free_housing >= 0 sst_new_housing = no owner = { '
           'is_at_war = no is_variable_set = ssw_focus15 is_variable_set = ssw_plan_mode '
           'check_variable = { which = ssw_plan_mode value = '+str(mode)+' } '+safe+' }')
        _,_,_,zones,buildings=candidates(target)
        # Keep the world's district list. Native legality still filters zones and
        # buildings. Offer only core facilities before the normal fallback list.
        preferred={
            'research':('research_upkeep_1','engineering_facility_1','physics_lab_1','biolab_1'),
            'foundry':('foundry_upkeep_1','foundry_1'),
            'unity':('autochthon_monument','corporate_monument','simulation_1',
                     'sensorium_1','bureaucratic_1','temple','uplink_node','hive_node'),
        }[target]
        lead=['building_'+s for s in preferred if 'building_'+s in buildings]
        assert lead and zones
        focus.append(flag+' = yes')
        lines.append(template(flag+'_plan',gate+' '+focus[-1],d,
                              list(dict.fromkeys(zones+z)),list(dict.fromkeys(lead+b)),k))
    return gate+' NOR = { '+' '.join(focus)+' }'


def switch15_init():
    def pair(page,key,cn,en,*,opt_in=False):
        present='is_variable_set = '+key
        absent='NOT = { '+present+' }'
        put='set_variable = { which = '+key+' value = 1 }'
        clear='clear_variable = '+key
        on,off=((put,absent),(clear,present)) if opt_in else ((clear,present),(put,absent))
        return [B(page,L('sst_on_'+key,'开启 · '+cn,'Enable '+en),*on),
                B(page,L('sst_off_'+key,'关闭 · '+cn,'Disable '+en),*off)]
    labels=[('岗位恢复','Job recovery'),('建设 · 首都与服务','Capital and services'),
            ('建设 · 工业与资源','Industry and resources'),('建设 · 特殊定位','Special worlds')]
    home=nav(1501,'帝国托管权限','Automation permissions')
    options=(pair(1501,'ssw_hold15','全部增强规则','all adaptive rules')
             +pair(1501,'ssw_homes15','住房预建与环世界补位','housing assistance')
             +pair(1501,'ssw_paused','战时优先级','wartime priorities')
             +pair(1501,'ssw_focus15','按战略目标排序','goal priorities',opt_in=True)
             +[nav(i,*label) for i,label in enumerate(labels,1502)]+[B(701,'sst_joint_home'),close])
    zh=('按钮显示可执行的操作。只管使用智能模式的星球，保留单星设置。\\n'
        '关闭全部增强规则会暂停下级规则，不会清队列或关闭原版自动化。完全停建请关闭该星的原生自动化。\\n\\n'
        '战略排序默认关闭。开启后，和平时首都和都市按目标优先科研、铸造或凝聚力。均衡不改序。'
        '基础收支和贸易额须无负值，且通过住房、用工和稳定检查。战时仍按战时设置处理。')
    en=('Buttons show actions. Applies only to adaptive colonies. Local settings are retained.\\n'
        'The master switch suspends these rules without clearing orders. Turn off native automation on the planet to stop all automatic work.\\n\\n'
        'Goal priorities default off. During peace, capitals and urban colonies can prefer research, forges or unity. Balanced keeps the usual order. '
        'Requires nonnegative basic flows and trade, housing, labor and stability checks. Wartime priorities remain separate.')
    pause='is_variable_set = ssw_hold15'
    cpage(1501,'帝国托管权限','Automation permissions',
          [(pause,'§Y增强规则已暂停§!\\n'+zh,'§YAdaptive rules paused§!\\n'+en),
           ('NOT = { '+pause+' }','§G增强规则可用§!\\n'+zh,'§GAdaptive rules available§!\\n'+en)],[],options)
    for i,(cn,en) in enumerate(labels,1502):
        start=(i-1503)*6
        if i==1502:
            entries=_switch15_jobs
            prefix='ssw_jobs15_'
            text=('每类可单独禁止恢复。开启只授予权限，仍须在本星允许岗位恢复，且有待业人口和对应缺口。不会主动关闭岗位。',
                  'A permission alone cannot reopen jobs. The colony must opt in and have unemployment and a specific shortage. This never closes jobs.')
        else:
            entries=_switch15_designs[start:start+6]
            prefix='ssw_skip15_'
            text=('按当前星球定位允许建设。关闭会暂停该定位的常规、战时和目标建设，住房与岗位另设。原版独立分项仍可运行。',
                  'Disable a designation to pause its regular, wartime and goal-based construction. Housing, jobs and separate native categories remain independent.')
        controls=[button for key,a,b in entries for button in pair(i,prefix+key,a,b)]
        cpage(i,cn,en,[(pause,'§Y总开关已关闭，以下改动保留。§!\\n'+text[0],
                         '§YMaster switch off. Changes will be saved.§!\\n'+text[1]),
                       ('NOT = { '+pause+' }',*text)],[],controls+[home,close])
