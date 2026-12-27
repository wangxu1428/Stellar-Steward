"""Check the entire native technology catalog for an optional next gateway in each subject.
The score counts DIRECT prerequisite completions per unit research time, never guesses draw eligibility for the child."""
def fp13_children(i):
    key=tech12_rows[i]['key']
    out=[]
    for row in tech12_rows:
        if key not in row['pre'] and not any(key in g for g in row['anypre']):continue
        gate=['NOT = { has_technology = '+row['key']+' }']
        gate.extend('has_technology = '+k for k in row['pre'] if k!=key)
        for g in row['anypre']:
            gate.append(('NOR' if key in g else 'OR')+' = { '+' '.join('has_technology = '+k for k in g)+' }')
        out.append(' '.join(gate))
    return out

def fp13_pool(a):
    return [(i,t) for i,t in enumerate(draw13_rows) if a==t['area'] or (a==1 and t['shift'])]

def fp13_calc(a):
    w=[mathv('fp'+k,0) for k in ('best','opened','months','count','score','unknown','current','seen','id','span','gain','value')]
    w.extend([mathv('fprate','sst_ttmonthly'+str(a)),mathv('drworlds','trigger:num_owned_planets')])
    update=joint_effect(block([inc('fpcount',1),
        mathv('fpspan','sst_fpspan',('*','sst_ttscale'),('/','sst_fprate')),ceil('fpspan'),low('fpspan',1),
        mathv('fpvalue','sst_fpgain',('+',1),('*',1000),('/','sst_fpspan')),
        Cond(p10or(check('fpvalue','>','sst_fpscore'),check('fpvalue','=','sst_fpscore')+' '+check('fpgain','>','sst_fpopened')),
             block([mathv('fpbest','sst_fpid'),mathv('fpopened','sst_fpgain'),mathv('fpmonths','sst_fpspan'),mathv('fpscore','sst_fpvalue')]))]))
    for i,t in fp13_pool(a):
        row=tech12_rows[i]
        gate=('country_uses_bio_ships = '+('yes' if a==1 else 'no')+' ') if t['shift'] else ''
        w.append(Cond(gate+'is_researching_technology = '+t['key'],mathv('fpcurrent',i+1)))
        if t['weight']==0 or row['flags']&1:continue
        gate+=t['gate']+' NOT = { is_researching_technology = '+t['key']+' }'
        if t['zeros']:gate+=' NOR = { '+' '.join('AND = { '+q+' }' for q in t['zeros'])+' }'
        if row['cost']<=0 or t['weight']<0 or row['flags']&2:
            w.append(Cond(gate,inc('fpunknown',1)))
            continue
        substeps=[mathv('fpid',i+1),mathv('fpspan',int(row['cost'])),mathv('fpgain',0)]
        substeps.extend(Cond(test,inc('fpgain',1)) for test in fp13_children(i))
        w.append(Cond(p10gt('fprate')+' '+gate,block(substeps+[update])))
    return w

def fp13_pages():
    for a in range(3):
        d=[(p10eq('fpbest',0),'没有可比较的新候选。请检查当前研究、卡面和特殊解锁。','No comparable new option. Check current research, offers and special unlocks.')]
        for i,t in fp13_pool(a):
            row=tech12_rows[i]
            if t['weight']<=0 or row['cost']<=0 or row['flags']&3:continue
            title='§Y$'+t['key']+'$§!'
            d.append((p10eq('fpbest',i+1),title+'\\n从零约 [Root.sst_fpmonths] 个月。可补齐 [Root.sst_fpopened] 项直接后继的显式前置。\\n\\n比较 [Root.sst_fpcount] 项，按「补齐数加一」除以月数排序。只供下一轮找路，不建议打断已有研究。\\n仅在卡面出现时考虑。后继另受文明、层级、资源与事件限制。动态费用、重复项目等未计 [Root.sst_fpunknown] 项。',
                title+'\\n~[Root.sst_fpmonths] months from zero. Completes explicit dependencies for [Root.sst_fpopened] direct successors.\\n\\n[Root.sst_fpcount] candidates, ranked by (successors + 1) per month. Next round only. Keep current research. Pick only if offered. Tiers and special gates still apply. [Root.sst_fpunknown] unpriced or repeatable entries excluded.'))
        cpage(961+a,tri09[a]+' · 拓宽后续选择',subjects09[a].title()+' · gateways',d,joint11_inputs()+fp13_calc(a),
             [B(952+a,'sst_nav_'+str(952+a)),B(951,'sst_nav_951'),B(821,'sst_nav_821'),B(901,'sst_long_home'),close])
fp13_pages()
