# The remaining improvements form seven independent source classes after scope/slot checks.
# Use the largest reductions first. For equal amounts prefer existing progress over a new tree.
comb=candidates9.copy()+next_tenet()
comb.extend([mathv('leftgap','sst_gap'),mathv('plan',0),mathv('gainc','sst_roomc'),mathv('gainp','sst_roomp'),
             mathv('bondadd','sst_availkin',('+','sst_availsync')),
             mathv('reform','sst_availlib',('+','sst_availcivic'),('+','sst_availota')),
             Cond(check('gainp','>',0),mathv('gainc',0)),
             Cond(own('num_tradition_categories >= 6 NOR = { has_tradition = tr_domination_adopt has_tradition = tr_harmony_adopt has_tradition = tr_synchronicity_adopt }')+' '+check('bondadd','>',0),mathv('availdom',0))])
def take(bit,k,extra=''):
    # Keep any excess for display. Never count more than the original gap as useful.
    return Cond(check('leftgap','>',0)+' '+check(k,'>',0)+' '+extra,
                block([mathv('leftgap','sst_leftgap',('-','sst_'+k)),mathv('plan','sst_plan',('+',2**bit))]))
comb.extend([take(1,'gainp',check('gainp','>',25)),take(0,'availwill'),take(1,'gainp',check('gainp','=',15)),take(2,'gainc',check('gainc','=',10)),
             take(3,'reform'),take(1,'gainp',check('gainp','=',7)),take(4,'availpsi'),take(2,'gainc',check('gainc','=',5)),
             take(6,'availdom',own('has_tradition = tr_domination_adopt')),
             take(5,'bondadd'),take(6,'availdom',own('NOT = { has_tradition = tr_domination_adopt }')),take(2,'gainc',check('gainc','=',2.5)),
             mathv('overflow',0,('-','sst_leftgap')),low('overflow'),low('leftgap'),
             mathv('used','sst_gap',('-','sst_leftgap')),mathv('popsave','sst_used',('*','sst_rawpop'),('/',100)),
             *limit_savings('popsave'),mathv('postsize','sst_size',('-','sst_popsave')),rd('postsize',2)])
labels=[('意志之力五阶段·威名统御','Dominion V'),('多元主义（[Root.sst_roomp] 点）','Pluralism [Root.sst_roomp] pp'),('文明守序（[Root.sst_roomc] 点）','Civility [Root.sst_roomc] pp'),
        ('本政体减负理念','civic reform'),('灵能理论','Psionic Theory'),('和谐·亲子联系或同调·同步代理','Kinship / Synchronicity'),('完成支配','finish Domination')]
planrows=[
 (check('plan','=',0)+' '+check('gap','=',0),'§G人口项已归零。§! 继续叠加对这一项的收益为零。请看本局优先方案，转查星系、殖民地和区划。','Already at zero. Consider other sources of size.'),
 (check('plan','=',0)+' '+check('gap','>',0),'距离人口零规模还差 [Root.sst_gap] 点。当前筛选范围没有新增人口减免。先比较其他来源和扩张门槛，保留现有槽位。','Gap [Root.sst_gap] pp. No compatible extra reduction found. Compare alternatives before using slots.')]
for mask in range(1,128):
    if mask&6==6:continue
    cn='、'.join(a for j,(a,b) in enumerate(labels) if mask>>j&1)
    eng=', '.join(b for j,(a,b) in enumerate(labels) if mask>>j&1)
    notes='信条须在下一槽出现。' if mask&6 else ''
    if mask&8:notes+='理念名称见当前文明候选。'
    planrows.append((check('plan','=',mask),
        '§Y优先核实这套方案§!\\n'+cn+'。\\n\\n当前距零 [Root.sst_gap] 点，组合有效减免 [Root.sst_used] 点，溢出 [Root.sst_overflow] 点。§G还差 [Root.sst_leftgap] 点§!。单算人口项，规模约省 [Root.sst_popsave]，降至 [Root.sst_postsize]。\\n\\n'+notes+'按减免从高到低选取，已排除现有信条。未计改制损失、局部修正及剧情限制。仍有差额时先查其他规模来源。',
        'Check '+eng+'. Gap [Root.sst_gap] pp, effective [Root.sst_used] pp, excess [Root.sst_overflow], remaining [Root.sst_leftgap]. Pops alone save ~[Root.sst_popsave] size. Check slots, reforms and prerequisites. No local effects.'))
render(14,'人口零规模 · 组合推演','Population size planner',planrows,comb,[B(12,'sst_rank'),link_choices,link_tenet,link13,ret,close])
