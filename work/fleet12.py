"""One joint scan of the reviewed mobile candidates under four package budgets."""
_f12masks=(2,3,6,7)
_f12pageids=dict(zip(_f12masks,range(811,815)))
_f12fields=('best','count','alloys','food','crystals','days','ships','price','score','lossbest','eta')
_f12pool=('poolalloys','poolfood','poolcrystals')

def _f12p(mask):
    assert mask in _f12masks
    return 'f12_'+str(mask)+'_'

def fleet12_apply(mask):
    """Use after package selection, leaving the independent research diagnostics intact."""
    p=_f12p(mask)
    return [mathv('fl'+k,'sst_'+p+k) for k in _f12fields+_f12pool]

def _f12budget():
    # Existing losses have already been charged by the shared forecast. Do not
    # charge the same monthly losses or any existing construction a second time.
    w=[mathv('f12ready',0),mathv('f12front',0),
       Cond(p10gt('jwar')+' '+p10or(p10gt('jexposed'),check('jburstdays','<',0)),mathv('f12front',1)),
       mathv('f12liquid','value:sst_stock_alloys',('-','sst_mgreserve')),
       mathv('f12monthly','sst_bill',('*','sst_plan_months')),
       mathv('f12carry','sst_overhead',('*','sst_plan_months')),
       mathv('f12trade','sst_end_trade',('-','sst_f12carry'))]
    common=' '.join([p10gt('origin'),p10eq('pissues',0),p10eq('warx',0),p10eq('flblock',0),
                     p10eq('f12front',0),p10gt('flfree'),p10gt('factor')])
    w.append(Cond(common,mathv('f12ready',1)))
    for mask in _f12masks:
        p=_f12p(mask)
        w.extend(mathv(p+k,0) for k in _f12fields+('ok','longest'))
        w.extend([mathv(p+'start','value:sst_stock_unity'),mathv(p+'end','sst_end_unity')])
        if mask&4:
            w.extend([sub(p+'start','sst_mgunity'),sub(p+'end','sst_mgunity')])
        if mask&1:
            w.extend([sub(p+'start','sst_paid'),sub(p+'end','sst_paid'),sub(p+'end','sst_f12monthly')])
        gate=[p10gt('f12ready'),check(p+'start','>=',0),check(p+'end','>=',0)]
        if mask&4:gate.extend([p10gt('mgbest'),p10gt('mgvalue')])
        if mask&1:gate.extend([p10gt('pickset'),check('overhead','<=','sst_jbudget'),check('f12trade','>=',0)])
        for k,suffix in zip(_flcostkeys,'afc'):
            key=p+'pool'+k
            if mask&1:
                # Edicts consume unity and trade, never fleet materials. Reuse the envelope.
                w.append(mathv(key,'sst_'+_f12p(mask-1)+'pool'+k))
            else:
                w.append(mathv(key,'sst_flpool'+k))
                w.append(Cond(p10gt('jwar'),_wlcap(key,'jearly'+suffix)))
                if mask&4 and k!='crystals':
                    # The extra reserve constrains starting alloys only. The
                    # war forecast already includes the subsequent replacements.
                    if k=='alloys':w.append(_wlcap(key,'f12liquid'))
                    w.append(sub(key,'sst_mg'+k))
            gate.append(check(key,'>=',0))
        w.append(Cond(' '.join(gate),mathv(p+'ok',1)))
    return w

def _f12effect():
    # The two distinct material envelopes share eligibility, price and combat score.
    w=[mathv('f12cost','sst_f12a',('*','sst_plan_price_alloys'))]
    for k,r in [('f','food'),('c','rare_crystals')]:
        w.extend([mathv('f12part','sst_f12'+k,('*','sst_plan_price_'+r)),inc('f12cost','sst_f12part')])
    w.extend([mathv('f12loss','sst_f12la',('*','sst_plan_price_alloys')),
              mathv('f12part','sst_f12lf',('*','sst_plan_price_food')),inc('f12loss','sst_f12part')])
    eligible=[Cond(check('flmode','>=',3),mathv('f12score','sst_f12base',('*',1000),('/','sst_f12cost')),
                   mathv('f12score','sst_f12base'))]
    for mask in (2,6):
        p=_f12p(mask)
        have=' '.join([p10gt(p+'ok')]+[check(p+'pool'+k,'>=','sst_f12'+s) for k,s in zip(_flcostkeys,'afc')])
        # Preserve the battle lab's ranking and stable order on exact ties.
        price=check('f12cost','<','sst_'+p+'price')
        loss=p10or(check('f12loss','<','sst_'+p+'lossbest'),
                   check('f12loss','=','sst_'+p+'lossbest')+' '+price)
        better=p10or(check('f12score','>','sst_'+p+'score'),
                     check('f12score','=','sst_'+p+'score')+' '+loss)
        save=[mathv(p+k,'sst_f12'+s) for k,s in zip(
             ('best','alloys','food','crystals','days','ships','price','score','lossbest','longest'),
             ('id','a','f','c','d','n','cost','score','loss','longest'))]
        eligible.append(Cond(have,block([inc(p+'count',1),
                    Cond(p10gt('f12score')+' '+better,block(save))])))
    w.append(Cond(p10gt('f12cost'),block(eligible)))
    return joint_effect(block(w))

def _f12row(row,effect):
    i,bio,n,a,f,c,d,nt,shield,armor,hull,minimum,avg,la,lf=row
    team=fleet11_groups[i]
    longest=max(int(_flframe(k).build) for k in team)
    gate=' '.join([_flmodegate(i),check('flroom','>=',d),check('fllimit','>=',longest),teamtech(team)])
    values=[mathv('f12'+k,v) for k,v in zip(('id','a','f','c','d','n','longest','la','lf'),
                                            (i,a,f,c,d,n,longest,max(0,la),max(0,lf)))]
    if i<=17:values.append(mathv('f12base',round(minimum*33+avg,4)))
    else:
        s,b,g=fleet11_profiles[i]
        values.extend([mathv('f12base',g),Cond(p10eq('flmode',3),mathv('f12base',s)),
                       Cond(p10eq('flmode',4),mathv('f12base',b))])
    return Cond(gate,block(values+[effect]))

def fleet12_calc():
    """After joint11_inputs() + fleet11_calc(). Does not overwrite the original winner."""
    w=_f12budget()
    # Declare effect-local variables in the outer program so render() clears
    # them when the player navigates away, including when no row is eligible.
    w.extend(mathv('f12'+k,0) for k in ('cost','part','loss','score'))
    effect=_f12effect()
    w.append(Cond(p10gt('f12_2_ok'),block([_f12row(row,effect) for row in fleet11_rows])))
    for mask in (2,6):
        p=_f12p(mask)
        w.append(Cond(p10gt(p+'best'),block([
            mathv(p+'eta','sst_'+p+'days',('*',3),('/','sst_flfree')),ceil(p+'eta'),
            mathv('f12single','sst_'+p+'longest',('/','sst_factor'),('/',30)),ceil('f12single'),
            Cond(check('f12single','>','sst_'+p+'eta'),mathv(p+'eta','sst_f12single'))])))
        other=_f12p(mask+1)
        w.append(Cond(p10gt(other+'ok'),block([mathv(other+k,'sst_'+p+k) for k in _f12fields+('longest',)])))
    return w

def _f12pages():
    titles={2:('仅增援','Fleet only'),3:('增援与法令','Fleet and edicts'),
            6:('增援与巨构','Fleet and megaproject'),7:('增援、法令与巨构','Fleet, edicts and megaproject')}
    links={m:nav(_f12pageids[m],*titles[m]) for m in _f12masks}
    home12=B(801,'sst_advanced_home')
    steps=joint11_inputs()+fleet11_calc()+fleet12_calc()
    for m in _f12masks:
        p=_f12p(m)
        def val(k):return '[Root.sst_'+p+k+']'
        available=('\\n预算上限　合金 '+val('poolalloys')+'　食物 '+val('poolfood')+'　水晶 '+val('poolcrystals')+'。共 '+val('count')+' 组可负担。',
                   '\\nBudget · alloys '+val('poolalloys')+', food '+val('poolfood')+', crystals '+val('poolcrystals')+'. Affordable groups '+val('count')+'.')
        note=('\\n按库存与期末余额取低，战时还查前半程。造价按图纸基础值，不计队列、维护与指挥上限。',
              '\\nLower of stock and end balance, also early losses in war. Base cost only. No queues, upkeep or command limits.')
        cost=('\\n需合金 '+val('alloys')+'、食物 '+val('food')+'、水晶 '+val('crystals')+'，占 '+val('days')+' 槽日，至少 '+val('eta')+' 个月。\\n原单独推荐折价 [Root.sst_flprice]，本组 '+val('price')+' 贸易等值。',
              '\\nAlloys '+val('alloys')+', food '+val('food')+', crystals '+val('crystals')+'. '+val('days')+' slot-days, at least '+val('eta')+' months.\\nTrade equivalent [Root.sst_flprice] standalone → '+val('price')+' here.')
        desc=[(p10eq('f12ready',0),
               '暂缓增援。请先核对战损估价、主方案收支和船坞排期。战时还要能承受前半程集中补舰。',
               'Hold reinforcements. Review loss prices, budget and shipyards. Wartime forecasts must also cover concentrated early losses.'),
              (p10gt('f12ready')+' '+p10eq(p+'ok',0),
               '当前组合不成立。请核对所选法令、能回本的巨构及其启动和维护资金。巨构开工还需保留六个月合金缺口。',
               'Unavailable combination. Check edicts, a profitable project and funding. Megaprojects require six months of alloy shortfall in reserve.'),
              (p10gt(p+'ok')+' '+p10eq(p+'best',0),
               '当前任务没有满足科技、造价、槽日且有效的编队。'+available[0]+note[0],
               'No positive result fits the mission, technology, budget and yard time.'+available[1]+note[1])]
        for row in fleet11_rows:
            i=row[0]
            group=fleet11_groups[i]
            if i<=17:
                z=f'\\n六组交战样本，最低清场 {row[11]}/32，平均 {row[12]:.1f}/32。'
                e=f'\\nSix trial sets. Min {row[11]}/32 clears, mean {row[12]:.1f}/32.'
            else:
                z='\\n按单位造价比较重盾、重甲或均衡靶的有效伤害。'
                e='\\nEffective damage per cost against the selected target.'
            desc.append((p10eq(p+'best',i),labelteam(group)+z+cost[0]+available[0]+note[0],
                         labelteam(group,True)+e+cost[1]+available[1]+note[1]))
        opts=[]
        for k in plans:
            ids=[i for i,t in fleet11_groups.items() if k in t]
            if ids:opts.append(B(preview[k],'sst_view_'+k,when=p10or(*[p10eq(p+'best',i) for i in ids])))
        opts.extend(links[k] for k in _f12masks if k!=m)
        cn,en=titles[m]
        cpage(_f12pageids[m],'联合预算 · '+cn,'Joint budget · '+en,desc,steps,opts+[B(713,'sst_nav_713'),home12,close])
_f12pages()
