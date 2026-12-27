"""Specific component choices, including empty slots. Keep all game assets on the user's machine."""
from shipdb import assess,weapons
from dataclasses import dataclass
@dataclass
class Plan:
    code:str
    label:str
    title:str
    stages:list
    zh:str
    en:str
    def __post_init__(self):
        self.scores=[assess(*x) for x in self.stages]
        self.req=sorted({k for _,_,tech in self.scores for k in tech})
        self.cost=self.scores[0][0]
        self.bio=self.stages[0][0].startswith('mauler')
        self.name='NAME_SST_'+self.code.upper()
        self.flag='sst_bp_'+self.code
        assert all(power>=0 for _,power,_ in self.scores),(self.code,self.scores)
    def ship(self):
        def body(hull,load,core):
            a=['ship_size = '+hull]
            for pos,(key,slots) in load.items():
                a.extend(['section = {',f'    template = "{key}"',f'    slot = "{pos}"'])
                a.extend(f'    component = {{ slot = "{slot}" template = "{part}" }}' for slot,part in slots.items())
                a.append('}')
            return a+[f'required_component = "{k}"' for k in core]
        out=['ship_design = {',f'    name = "{self.name}"','    use_design_name = yes']
        if len(self.stages)>1:
            out.append('    growth_stages = {')
            for stage in self.stages:out.extend(['        {']+['            '+s for s in body(*stage)]+['        }'])
            out.append('    }')
        else:out+=['    '+s for s in body(*self.stages[0])]
        return '\n'.join(out+['}'])
def utilities(size,*parts):return {size+'_UTILITY_'+str(i+1):v for i,v in enumerate(parts)}
def repeated(pre,n,k):return {pre+'_0'+str(i+1):k for i in range(n)}
plans={}
def plan(*args):
    p=Plan(*args)
    assert p.code not in plans
    plans[p.code]=p
def standard(hull,load,power,computer,thruster=1,ftl='HYPER_DRIVE_1',sensor=1):
    base='CORVETTE' if hull in ('corvette','frigate') else hull.upper()
    reactor='DESTROYER' if hull=='frigate' else base
    return hull,load,[reactor+'_'+power+'_REACTOR',ftl,('' if base=='CORVETTE' else base+'_')+'SHIP_THRUSTER_'+str(thruster),'SENSOR_'+str(sensor),'COMBAT_COMPUTER_'+computer]
def missile(tier,r):
    slots=repeated('SMALL_GUN',3,'MISSILE_'+str(tier))|utilities('SMALL','SMALL_ARMOR_1','SMALL_ARMOR_1','SMALL_SHIELD_1')
    return standard('corvette',{'mid':('CORVETTE_MID_S3',slots)},r,'SWARM_BASIC')
def volley(tier,evasion,loss):
    v=weapons['MISSILE_'+str(tier)]
    f=lambda key:float(v[key])
    hit=min(1,max(0,f('accuracy')-max(0,evasion-f('tracking'))))
    return 3*(f('min_damage')+f('max_damage'))*.5*hit*(1-loss)
for i,r in enumerate(['FISSION','FISSION','FUSION'],1):
    a,b=volley(i,.6,0),volley(i,.6,.5)
    plan('m'+str(i),'蜂拥导弹护卫 '+str(i),'Swarm '+str(i),[missile(i,r)],
         ('原图基型。' if i==1 else '推演升级。')+f'三门 {i} 级导弹、两甲一盾、蜂拥电脑。对方闪避 60% 时，假设零拦截或拦下一半，单轮基础期望分别为 {a:.1f} 和 {b:.1f}。避开密集点防、堕落帝国和天灾。',
         f'Three tier {i} missiles, two armor, one shield, swarm. At 60% evasion, estimated raw volley {a:.1f} with no losses or {b:.1f} with half intercepted. Avoid heavy PD, Fallen Empires and crises.')
def frigate(r,repair):
    slots={'TORPEDO_01':'TORPEDO_1','AUX_UTILITY_1':'CORVETTE_CLOAKING_1'}
    if repair:slots['AUX_UTILITY_2']='AUTO_REPAIR'
    return standard('frigate',{'mid':('CORVETTE_MID_M1S1',slots)},r,'TORPEDO_BASIC')
rejected=[assess(*missile(3,'FISSION'))]
assert rejected[0][1]==-5 and assess(*frigate('FUSION',True))[1]==75
for restore in (False,True):
    plan('f'+str(int(restore)),('再生' if restore else '轻型')+'隐身雷击',('Repair' if restore else 'Light')+' ambush',
        [frigate('FUSION' if restore else 'FISSION',restore)],
        ('图示聚变堆与再生组件。' if restore else '换裂变堆、去掉再生，省 30 合金。')+'雷击舰用驱逐级反应堆。鱼雷电脑、隐形装置、单发鱼雷，S 槽留空。伏击大型目标，别拿去正面消耗。先确认敌方探测。',
        ('Fusion with repair.' if restore else 'Fission without repair saves 30 alloys.')+' Destroyer reactor, torpedo computer, cloak and one torpedo. Empty S. Check detection before ambushing large targets.')
def cruiser(crystal):
    tank='MEDIUM_CRYSTAL_ARMOR_1' if crystal else 'MEDIUM_ARMOR_1'
    def protection():return utilities('MEDIUM',*([tank]*4))
    stern=utilities('AUX','AFTERBURNER_1','FIRE_CONTROL_1','AUTO_REPAIR') if crystal else {}
    load={'bow':('CRUISER_BOW_L1',{'LARGE_GUN_01':'LARGE_MASS_DRIVER_1'}|protection()),
        'mid':('CRUISER_MID_S2HB',repeated('PD',2,'FLAK_BATTERY_1')|{'STRIKE_CRAFT_01':'LARGE_SCOUT_HANGAR_1'}|protection()),
        'stern':('CRUISER_STERN_S2',stern)}
    return standard('cruiser',load,'FUSION' if crystal else 'FISSION','CARRIER_ADVANCED',3 if crystal else 1,'HYPER_DRIVE_3' if crystal else 'HYPER_DRIVE_1',3 if crystal else 1)
for crystal in (False,True):
    plan('c'+str(int(crystal)),('水晶' if crystal else '常规甲')+'动能航母巡洋',('Crystal' if crystal else 'Armored')+' carrier',[cruiser(crystal)],
       ('按图装八水晶甲、加力、火控和再生。' if crystal else '缺水晶时改用八块普通甲，降低引擎与传感器等级并空出辅助槽。')+'保留先进航母电脑、质量加速炮、两门高射炮和侦察机。尾部 S 留空，适合中期拉开距离。',
       ('Crystal plating, afterburner, fire control, repair.' if crystal else 'Armor fallback with basic engines, sensors and no auxiliaries.')+' Advanced carrier computer, mass driver, double flak and scouts. Empty stern guns. Kite midgame opponents.')
station=('military_station_small',{
    'west':('LIGHT_MILITARY_STATION_SECTION',repeated('SMALL_GUN',4,'SMALL_RED_LASER')|utilities('MEDIUM',*(['MEDIUM_ARMOR_1']*3))),
    'east':('PD_MILITARY_STATION_SECTION',repeated('SMALL_GUN',4,'FLAK_BATTERY_1')|utilities('MEDIUM',*(['MEDIUM_SHIELD_1']*3)))},
    ['PLATFORM_FISSION_REACTOR','SENSOR_1','COMBAT_COMPUTER_PLATFORM_DEFAULT'])
plan('pd','激光高射防御平台','Flak platform',[station],
    '四门红激光配四门高射炮，补早期据点防空。原图防护格标 S，本版两个区段实际使用 M，已按三甲三盾换算。对方用远程重炮时优先保舰队。',
    'Four red lasers and four flak batteries. Sections in this build use medium defenses, three armor and three shields. Reconsider fixed defenses against long-range artillery.')
def battleship(chip):
    defense=utilities('LARGE',*(['LARGE_CRYSTAL_ARMOR_1']*3))
    load={'bow':('BATTLESHIP_BOW_M2S4',{'EXTRA_LARGE_01':'ARC_EMITTER_2'}|defense),
        'mid':('BATTLESHIP_MID_S4LHB',{'SMALL_GUN_03':'POINT_DEFENCE_3','SMALL_GUN_04':'POINT_DEFENCE_3'}|repeated('STRIKE_CRAFT',2,'STRIKE_CRAFT_HANGAR_3')|defense),
        'stern':('BATTLESHIP_STERN_M2',utilities('AUX','AFTERBURNER_2','AUTO_REPAIR','AUTO_REPAIR'))}
    return standard('battleship',load,'FUSION',chip,4,'JUMP_DRIVE_1',4)
for sapient in (False,True):
    plan('b'+str(int(sapient)),('智能' if sapient else '先进')+'电弧航母战列',('Sapient' if sapient else 'Advanced')+' arc carrier',
      [battleship('CARRIER_SAPIENT' if sapient else 'CARRIER_ADVANCED')],
      ('智能航母电脑。若有幽灵信号，改看先进版。' if sapient else '降为先进航母电脑，避开智能电脑依赖。')+'聚能电弧、两组高级舰载机、双点防，S 和 M 留空。穿透易受硬化克制。先对比现有船改装费用。',
      ('Sapient control. Switch to advanced under Ghost Signal.' if sapient else 'Advanced computer removes sapient dependency.')+' Focused arc, advanced wings and two PD. Empty S and M. Hardening hurts bypass. Check refit cost first.')
def mauler(stage,screen=False):
    weapons=repeated('TORPEDO',1+(stage==3),'MANDIBLE_1')|repeated('SMALL_GUN',1+(stage>1),'BIO_POINT_DEFENCE_1' if screen else 'BIO_FLAK_BATTERY_1')
    tank=utilities('SMALL',*(['SMALL_BIO_ARMOR_1','SMALL_BIO_SHIELD_1']*stage))
    growth=f'MAULER_STAGE_{stage}_GROWTH_EMPTY' if stage<3 else 'GROWTH_EMPTY'
    core=['CORVETTE_BIO_'+['FISSION','FUSION','COLD_FUSION'][stage-1]+'_REACTOR','BIO_HYPER_DRIVE_1','BIO_SHIP_THRUSTER_1','BIOSHIP_SENSOR_1','BIO_COMBAT_COMPUTER_PICKET_DEFAULT',growth]
    if screen:core[-2]='BIO_COMBAT_COMPUTER_PICKET_BASIC'
    return 'mauler_stage_'+str(stage),{'mid':(f'MAULER_STAGE_{stage}_picket',weapons|tank)},core
plan('bio','哨戒颚蚁','Picket mauler',[mauler(j) for j in range(1,4)],
     '成长体按图用咬颚、倒刺炮和一甲一盾。后两阶段按同思路扩到两门防空、两对或三对防护，不加催熟组件。独立编队。预算只算成长体，导入需要三阶段科技。',
     'Initial mandible, barb, armor and shield. Later stages extrapolate with extra flak and defenses, no growth boosters. Keep separate. Budget covers stage one. Import requires all stages.')
def escort(key,label,title,arms,chip,reason,en):
    picket=arms[0].startswith('POINT_DEFENCE')
    load={f'SMALL_GUN_0{i}':wp for i,wp in enumerate(arms,1)}
    load.update(utilities('SMALL','SMALL_ARMOR_1','SMALL_ARMOR_1','SMALL_SHIELD_1'))
    ship=standard('corvette',{'mid':('CORVETTE_MID_S2PD1' if picket else 'CORVETTE_MID_S3',load)},'FUSION' if key=='phase' else 'FISSION',chip+'_BASIC')
    plan(key,label,title,[ship],reason,en)
escort('screen','哨戒截弹护卫','Interceptor',['POINT_DEFENCE_1','SMALL_MASS_DRIVER_1','SMALL_RED_LASER'],'PICKET',
    '一门点防加一动一能。优先截弹，牺牲一门主炮。敌人只打直射时，换成炮艇。','One point defense, one mass driver, one laser. Trade a gun for missile coverage.')
escort('gun','近程直射护卫','Gunboat',['SMALL_MASS_DRIVER_1','SMALL_RED_LASER','SMALL_RED_LASER'],'PICKET',
    '质量加速炮破盾，双红激光压甲。哨戒电脑增加追踪。适合近身攻击，接敌前会先挨打。','One driver, two lasers, picket tracking. Close the distance against long range opponents.')
escort('phase','穿透护卫','Disruptor',['SMALL_DISRUPTOR_1']*3,'PICKET',
    '三门裂解炮和聚变堆。先查目标硬化。低硬化时能绕过部分盾甲，但射程只有 30。','Three disruptors with fusion. Partial bypass loses value against hardening. Range 30.')
escort('kite','炮击导弹护卫','Kiting missiles',['MISSILE_1']*3,'ARTILLERY',
    '保留基型三导弹，改用炮击电脑。延长射程，失去蜂拥闪避。是否能拉开距离还取决于双方航速和接敌位置。','Three missiles with artillery control. More reach, less evasion. Speed and opening range matter.')
plan('biop','截弹颚蚁','Anti-missile mauler',[mauler(j,True) for j in range(1,4)],
     '咬颚不变，改用点防和初级哨戒电脑，优先处理导弹。对舰载机考虑原版倒刺炮。预算按成长体，导入检查全部阶段。',
     'Keep mandibles and switch to point defense and basic picket control. Prefer barbs against fighters. Stage-one cost, all stages required.')
if __name__=='__main__':
    for k,p in plans.items():print(k,p.cost,[v[1] for v in p.scores],p.req)
