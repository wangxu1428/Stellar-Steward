"""Best and runner-up starting with distinct research cards, per department."""
_rfields13=('id','first','tier','points','n','eta','m1')
def routes13_init():
    return [mathv('rc'+str(a)+b+k,0) for a in range(3) for b in 'xy' for k in _rfields13]
def _rc13_effect(a):
    x='rc'+str(a)+'x';y='rc'+str(a)+'y'
    def beats(prefix):
        better=check('rtelapsed','<','sst_'+prefix+'eta')
        for k,ref in [('n','rtn'),('points','rtpoints'),('tier','rttier')]:
            better=p10or(check(ref,'>','sst_'+prefix+k),check(ref,'=','sst_'+prefix+k)+' '+better)
        return p10or(p10eq(prefix+'id',0),better)
    def save(p):
        return block([mathv(p+k,'sst_'+v) for k,v in zip(_rfields13,('rcid','rcfirst','rttier','rtpoints','rtn','rtelapsed','rtdate1'))])
    diff='NOT = { '+check('rcfirst','=','sst_'+x+'first')+' }'
    shift=block([mathv(y+k,'sst_'+x+k) for k in _rfields13])
    return joint_effect(Cond(beats(x),block([Cond(diff,shift),save(x)]),Cond(diff+' '+beats(y),save(y))))
def routes13_record(idx,path):
    row=tech11_rows[path[0]-1]
    return [mathv('rcid',idx),mathv('rcfirst',path[0]),_rc13_effect(subjects09.index(row['area']))]
def route13_steps():
    return joint11_inputs()+tech11_calc(True)
def _rc13_pages():
    links=[nav(951,'科研 · 三系先点什么？','Three research queues')]
    for j in range(3):
        links.append(nav(952+j,tri09[j]+' · 首选与备选',subjects09[j].title()+' · first and backup'))
    home=B(901,'sst_long_home')
    routes=route13_steps()
    short=B(721,'sst_nav_721')
    odds=B(921,'sst_nav_921')
    deep=B(821,'sst_nav_821')
    rr=[rd('rc'+str(a)+b+'points',1) for a in range(3) for b in 'xy']
    d=[(p10eq('rtbest',0),'当前没有合适的短路线。检查研究产出、岗位与科技门槛，或在深层前置中选长期目标。','No fitting short route. Review output, slots, prerequisites or choose a deep target.')]
    for i,t in enumerate(tech11_rows,1):
        key='§Y$'+t['label']+'$§!'
        d.append((p10eq('rtfirst',i),'全局先看 '+key+'，第一步约 [Root.sst_rtm1] 个月。\\n'+t['zh']+'\\n\\n三系可并行研究。分别点下方学科看首选链和不同起点的备选。先补瓶颈，再比较提速收益、关键节点数、工期。若卡面没有首选，按备选推进，别为排名打断已有研究。\\n只估研究时间。概率页另算抽卡，未抽到的后续科技不保证解锁。',
        'Review '+key+' first, ~[Root.sst_rtm1] months.\\n'+t['en']+'\\n\\nOpen each parallel queue for the first choice and a different backup. Compare urgency, speed gain, key steps and time. Draws and future gates are conditional.'))
    cpage(951,'科研 · 三系并行','Parallel research',d,routes,links[1:]+[short,odds,deep,home,home11,close])
    for a in range(3):
        p='rc'+str(a)
        def title(i):return '$'+tech11_rows[i-1]['label']+'$'
        desc=[(p10eq(p+'xid',0),'没有满足条件且在期限内完成的候选。试着延长期限，或检查岗位、前置和深层目标。','No eligible route within the horizon. Check staffing, prerequisites and longer goals.')]
        # Backups are shown on the button to avoid a quadratic Cartesian
        # product in localization. Each links to its direct benefit page.
        options=[]
        for i,t in enumerate(tech11_rows,1):
            if subjects09.index(t['area'])!=a:continue
            options.append(B(955+a,L('sst_rc13_alt_'+str(i),'备选　'+title(i)+' · [Root.sst_'+p+'ym1] 月','Backup  '+title(i)+' · [Root.sst_'+p+'ym1] mo'),when=p10eq(p+'yfirst',i)))
        for idx,seq in enumerate(tech11_paths,1):
            first=tech11_rows[seq[0]-1]
            if subjects09.index(first['area'])!=a:continue
            head='§Y'+' → '.join(title(i) for i in seq)+'§!'
            gain='[Root.sst_'+p+'xpoints]'
            m1='[Root.sst_'+p+'xm1]'
            months='[Root.sst_'+p+'xeta]'
            desc.append((p10eq(p+'xid',idx),head+'\\n首项 '+m1+' 月，逐项串行 '+months+' 月。\\n'+first['zh']+'\\n末项　'+tech11_rows[seq[-1]-1]['zh']+'\\n提速额外约 '+gain+' 科研点。\\n\\n若没抽到，下面列出另一张起点卡和研究耗时，点击查看备选路线。未列备选则没有第二张符合条件的起点。未计等卡、已有进度与学科专项加成。',
                head+'\\nFirst '+m1+' mo, chain '+months+' mo.\\n'+first['en']+'\\nLast step · '+tech11_rows[seq[-1]-1]['en']+'\\nBonus from speed ~'+gain+' points.\\n\\nThe optional backup button shows a different starting card and duration, and opens its route. No wait, progress or category bonuses.'))
        cpage(952+a,tri09[a]+' · 条件路线',subjects09[a].title()+' · routes',desc,routes+rr,
            options+[nav(961+a,'全目录 · 拓宽后续选择','Catalog · gateways'),links[0],*links[1:1+a],*links[2+a:],odds,deep,home,close])
        alt=[(p10eq(p+'yid',0),'暂无另一条可行起点。','No different starting card.')]
        for idx,seq in enumerate(tech11_paths,1):
            first=tech11_rows[seq[0]-1]
            if subjects09.index(first['area'])!=a:continue
            title13='§Y'+' → '.join(title(i) for i in seq)+'§!'
            alt.append((p10eq(p+'yid',idx),title13+'\\n首项约 [Root.sst_'+p+'ym1] 个月，整条路线约 [Root.sst_'+p+'yeta] 个月。\\n'+first['zh']+'\\n\\n首选未抽到时，先核对这张卡。后续分支按已满足解锁和抽卡条件估算。',
                 title13+'\\nFirst ~[Root.sst_'+p+'ym1] months, total ~[Root.sst_'+p+'yeta].\\n'+first['en']+'\\nUse if the first choice was not drawn. Later gates and draws are conditional.'))
        cpage(955+a,tri09[a]+' · 备选路线',subjects09[a].title()+' · backup',alt,routes+rr,
              [links[1+a],links[0],odds,deep,home,close])
_rc13_pages()
