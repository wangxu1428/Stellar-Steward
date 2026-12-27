"""Country effect after jsteps, before cash scheduling. No ship orders.

Fixed yards and country speed only. Reserve whole lanes for sustained replacement
load, not a promise to finish each quarter's losses in that same quarter.
Arrival = common queue wait + a feasible lane schedule + assumed transit.
An order paid in month m shifts finish/arrival by 30*m days; start is the
latest admissible payment month. -1 dates mean no usable lane or no design.
The settings supply fleet room; naval capacity is a separate soft warning.
"""
YR14_REASONS={
    0:('符合排产条件','Schedule feasible'),
    1:('没有候选图纸','No candidate design'),
    2:('科技或舰型政策不符','Technology or hull policy mismatch'),
    3:('战损工时未明','Unpriced replacement work'),
    4:('没有已建船坞','No built shipyards'),
    5:('建造速度不可用','Build speed unavailable'),
    6:('补损预留占满船坞','All lanes reserved for replacements'),
    7:('舰队指挥余量不足','Insufficient command room'),
    8:('赶不上归队期限','Arrival after deadline'),
}

def _yr14_reserve(days):
    # Known presets are homogeneous except 8 (two maulers and one weaver).
    # For anonymous hulls, sum(ceil(t_i)) <= ceil(sum(t_i)) + n - 1.
    # Battle means can be fractional. Allow a full extra day per mean loss
    # there rather than assuming the sum corresponds to an integer manifest.
    dur=[]
    for d in days:
        dur.extend([mathv('yrd'+str(d),d,('/','sst_factor')),ceil('yrd'+str(d)),low('yrd'+str(d),1)])
    exact=block([mathv('yrunit','sst_yrwork',('/','sst_warn'),('/','sst_factor')),
                 ceil('yrunit'),low('yrunit',1),mathv('yrreservedays','sst_yrunit',('*','sst_warn'))])
    mixed=block([mathv('yrreservedays','sst_yrd'+str(mauler['d']),('*',2),('+','sst_yrd'+str(weaver['d']))),
                 mathv('yrunknown',1)])
    estimate=block([mathv('yrreservedays','sst_yrwork',('/','sst_factor')),ceil('yrreservedays'),
                    inc('yrreservedays','sst_warn'),Cond(p10eq('origin',5),sub('yrreservedays',1)),
                    mathv('yrunknown',1)])
    same=p10or(*(p10eq('origin',x) for x in (1,2,3,6,7)))
    pair=p10eq('origin',8)+' '+p10eq('warn',3)+' '+p10eq('yrwork',2*mauler['d']+weaver['d'])
    reserve=Cond(p10gt('yrwork')+' '+p10gt('warn'),block([
        Cond(same,exact,Cond(pair,mixed,estimate)),
        mathv('yrreserved','sst_yrreservedays',('/',90)),ceil('yrreserved'),
        mathv('yrshortdays','sst_yrreservedays',('-','sst_yrdays')),low('yrshortdays')]))
    return [
        mathv('yrslots','sst_yards'),floor('yrslots'),low('yrslots'),
        mathv('yrused','trigger:used_naval_capacity_integer'),mathv('yrcap','trigger:max_naval_capacity'),
        mathv('yrroomunknown',0),Cond(check('hzroom','<=',0),mathv('yrroomunknown',1)),
        mathv('yrcapunknown',0),Cond(check('yrcap','<=',0),mathv('yrcapunknown',1)),
        mathv('yrwork','sst_ward'),mathv('yrunpriced','sst_warx'),
        Cond(p10eq('origin',9),block([mathv('yrwork',0),mathv('yrunpriced',0)])),
        Cond(p10gt('yrwork')+' '+check('warn','<=',0),mathv('yrunpriced',1)),
        mathv('yrunknown',0),Cond(p10gt('yrunpriced'),mathv('yrunknown',1)),
        mathv('yrdays','sst_yrslots',('*',90)),
        mathv('yrthrough','sst_yrdays',('*','sst_factor')),
        mathv('yrshort','sst_yrwork',('-','sst_yrthrough')),low('yrshort'),
        mathv('yrreservedays',0),mathv('yrreserved',0),mathv('yrshortdays',0),
        mathv('yrfree',0),
        Cond(p10gt('factor'),block(dur+[reserve,mathv('yrfree','sst_yrslots',('-','sst_yrreserved')),low('yrfree')]))]

def _yr14_mixed(prefix,days):
    # Emit an explicit, achievable longest-first distribution. Re-evaluate
    # each lane with independently rounded hull times at the current speed.
    out=[]
    for k in range(1,len(days)+1):
        lanes=[[] for _ in range(k)]
        for d in sorted(days,reverse=True):
            min(lanes,key=sum).append(d)
        body=[]
        for lane in sorted(set(tuple(x) for x in lanes)):
            body.extend([mathv('yrlane','sst_yrd'+str(lane[0]),*(('+','sst_yrd'+str(d)) for d in lane[1:])),
                         Cond(check(prefix+'duration','<','sst_yrlane'),mathv(prefix+'duration','sst_yrlane'))])
        out.append(Cond(check('yrfree','>=' if k==len(days) else '=',k),block(body)))
    return block(out)

def _yr14_timing(p,mixed):
    # Constant size rows use integer waves. Do not pool partial days across lanes.
    timing=[mathv(p+'waves','sst_'+p+'n',('/','sst_yrfree')),ceil(p+'waves'),low(p+'waves',1),
            mathv(p+'duration','sst_'+p+'waves',('*','sst_'+p+'longest'))]
    for i,days in mixed.items():
        timing.append(Cond(p10eq(p+'id',i),block([mathv(p+'duration',0),_yr14_mixed(p,days)])))
    timing.extend([mathv(p+'finish','sst_'+p+'duration',('+','sst_hzqueue')),
                   mathv(p+'arrive','sst_'+p+'finish',('+','sst_hztravel')),
                   mathv(p+'start','sst_hzdeadline',('*',30),('-','sst_'+p+'arrive'),('/',30)),floor(p+'start')])
    gates=[p10eq(p+'id',0),p10eq(p+'tech',0),p10gt('yrunpriced'),
           p10eq('yrslots',0),check('factor','<=',0),p10eq('yrfree',0),
           p10gt('hzroom')+' '+check(p+'need','>','sst_hzroom'),check(p+'start','<',0)]
    assert len(gates)+1==len(YR14_REASONS)
    reason=mathv(p+'ok',1)
    for n,test in reversed(list(enumerate(gates,1))):
        reason=Cond(test,mathv(p+'why',n),reason)
    return [Cond(p10gt(p+'id')+' '+p10gt('yrcap'),block([
                mathv(p+'over','sst_yrused',('+','sst_'+p+'need'),('-','sst_yrcap')),low(p+'over')])),
            Cond(p10gt(p+'id')+' '+p10gt('yrfree'),block(timing)),reason]

def yard14_calc():
    groups=fleet11_groups
    days={i:[int(_flframe(k).build) for k in g] for i,g in groups.items()}
    mixed={i:ds for i,ds in days.items() if len(set(ds))>1}
    singles={g[0]:i for i,g in groups.items() if len(g)==1}
    durations=sorted({d for ds in days.values() for d in ds}|{mauler['d'],weaver['d']})
    result=_yr14_reserve(durations)
    # Ensure zero-speed scenarios never read an uninitialised hull duration.
    result[:0]=[mathv('yrd'+str(d),0) for d in durations]
    for p in ('yr1_','yr2_'):
        result.extend(mathv(p+k,0) for k in ('id','n','a','f','c','need','over','ok','why','tech','longest','duration','waves'))
        result.extend(mathv(p+k,-1) for k in ('start','finish','arrive'))
    result.extend([mathv('yrpick','sst_flbest'),Cond(p10gt('jflbest'),mathv('yrpick','sst_jflbest')),
                   mathv('yrprice',0)])
    for i,bio,n,a,f,c,d,*rest in fleet11_rows:
        group=groups[i]
        need=sum(_flframe(k).size for k in group)
        assert int(need)==need>0 and d==sum(days[i]) and n==len(group)
        def assign(p):
            return [mathv(p+k,v) for k,v in zip(('id','n','a','f','c','need','longest'),
                        (i,n,a,f,c,int(need),'sst_yrd'+str(max(days[i]))))]
        result.append(Cond(p10eq('yrpick',i),block(assign('yr1_')+[Cond(teamtech(group),mathv('yr1_tech',1))])))
        if i not in singles.values():continue
        compare=[mathv('yrquote',a,('*','sst_plan_price_alloys'))]
        for r,q in (('food',f),('rare_crystals',c)):
            if q:compare.extend([mathv('yrpart',q,('*','sst_plan_price_'+r)),inc('yrquote','sst_yrpart')])
        better=p10or(p10eq('yr2_id',0),check('yrquote','<','sst_yrprice'))
        compare.append(Cond(better,block(assign('yr2_')+[mathv('yr2_tech',1),mathv('yrprice','sst_yrquote')])))
        result.append(Cond(teamtech(group),block(compare)))
    result+=_yr14_timing('yr1_',mixed)+_yr14_timing('yr2_',{})
    result.extend([mathv('yrduplicate',0),Cond(p10gt('yr1_id')+' '+p10eq('yr1_id','sst_yr2_id'),mathv('yrduplicate',1))])
    return result
