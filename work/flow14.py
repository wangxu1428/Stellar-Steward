"""Country-scope 24-month cash ledger compiled by modbuild.py.

One initial snapshot per page. Dates are whole settlement indices: 0 now;
income and the m-th monthly order accrue in month m, then dated expenses
and quarterly replacements are paid. Orders must be funded before that
month's net income. New production starts one month after completion.
Stock caps, price movement and sales are not forecast. buy[] is a scenario
guardrail in units per month, never a claim of price stability.
"""
FLOW14_RES = tuple(tracked) + ('unity', 'influence')
FLOW14_CAP = dict(zip(res, buy))
FLOW14_REASONS = {
    0: ('可负担', 'Funded'),
    1: ('当前预付款不足', 'Upfront shortfall'),
    2: ('不可购买的资源不足', 'Nonmarket shortfall'),
    3: ('未启用月买单', 'Monthly buying disabled'),
    4: ('市场不可用或没有买价', 'No market or quote'),
    5: ('超出月购情景上限', 'Above monthly order limit'),
    6: ('月买单缺少预付贸易', 'Order needs trade in advance'),
    7: ('付款或完工时间无效', 'Invalid payment or completion time'),
    8: ('月末贸易不足', 'Trade shortfall at settlement'),
}
assert len(set(FLOW14_RES)) == len(FLOW14_RES) == 14
assert set(FLOW14_RES) == set(FLOW14_CAP) | {'trade','unity','influence'}
_Q14_DATES = ('build_m','build2_m','finish_m','finish2_m','move_m','yard_m')
_Q14_ACTION = ('build','build2','move','yard','prod','prod2','moveprod')
_Q14_FIXED = ('now','loss','net')
_Q14_OUT = ('min','end','need','buy')
_Q14_STATE = ('ok','why','resource','month','gap','bill','bestpre')
_Q14_WORK = ('balance','rate','low','first','slash','pre','order','need','cost','stock','flow',
             'price','cap','charge','idx','t','tmp','needtest','probe','trade','reason',
             'build','build2','move','yard','prod','prod2','moveprod','loss','valid',
             'ordinal','pass','quarter')
_Q14_RESET = ['q'+x for x in _Q14_DATES] + ['q'+k+'_'+r for r in FLOW14_RES for k in _Q14_ACTION]


def flow14_init():
    # Keep every declaration visible to render() so option cleanup includes
    # the scratch touched only inside the shared scripted effects.
    keys = _Q14_RESET + ['qmarket'] + ['q'+k for k in _Q14_STATE + _Q14_WORK]
    keys += ['q'+k+'_'+r for r in FLOW14_RES for k in _Q14_FIXED + _Q14_OUT]
    steps = [mathv(k,0) for k in keys]
    for r in FLOW14_RES:
        steps.extend([mathv('qstock_'+r,'value:sst_stock_'+r),
                      mathv('qflow_'+r,'value:sst_flow_'+r),mathv('qprice_'+r,0)])
        if r in FLOW14_CAP:
            steps.append(Cond('can_buy_on_market = '+r,mathv('qprice_'+r,'value:sst_quote_'+r)))
    return steps


def _f14_mark(pre):
    # First breach, not the deepest excursion. A prepayment precedes all
    # end-of-month debits even when trade is evaluated after other assets.
    return Cond(p10eq('qfirst',25),block([mathv('qfirst','sst_qt'),
            mathv('qslash','sst_qbalance',('*',-1)),mathv('qpre',int(pre))]))


def _f14_settle():
    # With a constant integer buy b, balance at t gains exactly b*t.
    # Only a new negative minimum can raise max_t ceil(-balance(t)/t).
    # Verify the product after division to guard against fixed-point truncation.
    increase = block([mathv('qneed','sst_qbalance',('*',-1),('/','sst_qt')),ceil('qneed'),
                      mathv('qneedtest','sst_qneed',('*','sst_qt'),('+','sst_qbalance')),
                      Cond(check('qneedtest','<',0),inc('qneed',1))])
    need = block([mathv('qneedtest','sst_qneed',('*','sst_qt'),('+','sst_qbalance')),
                  Cond(check('qneedtest','<',0),increase)])
    breach = block([_f14_mark(False),Cond(p10gt('qprobe')+' '+p10gt('qt')+' '+p10gt('qfirst'),need)])
    w = [Cond(p10eq('qt','sst_q'+k+'_m'),sub('qbalance','sst_q'+k))
         for k in ('build','build2','move','yard')]
    w.append(Cond(check('qbalance','<=','sst_qlow'),block([
        mathv('qlow','sst_qbalance'),Cond(check('qbalance','<',0),breach)])))
    for trigger,source in [('finish','prod'),('finish2','prod2'),('move','moveprod')]:
        w.append(Cond(p10eq('qt','sst_q'+trigger+'_m'),inc('qrate','sst_q'+source)))
    return block(w)


def _f14_loop(count, steps):
    # Native fixed-count loops do not inline a scripted effect per callsite.
    return 'while = { count = '+str(count)+'\n'+block(steps)+'\n}'


def _f14_path():
    pre = Cond(p10gt('qcharge'),block([
        sub('qbalance','sst_qcharge'),
        Cond(check('qbalance','<','sst_qlow'),block([
            mathv('qlow','sst_qbalance'),Cond(check('qbalance','<',0),_f14_mark(True))]))]))
    settle = _f14_settle()
    quarter = Cond(p10eq('qquarter',3),block([sub('qbalance','sst_qloss'),mathv('qquarter',0)]))
    month = [inc('qt',1),inc('qquarter',1),pre,inc('qbalance','sst_qrate'),quarter,settle]
    start = [mathv('qt',0),mathv('qquarter',0),mathv('qbalance','sst_qstock'),mathv('qlow','sst_qstock'),
             mathv('qrate','sst_qflow',('+','sst_qorder')),mathv('qfirst',25),
             mathv('qslash',0),mathv('qpre',0),settle]
    return block(start+[_f14_loop(24,month)])


def _f14_solve(path):
    # Flat and solvent assets need no monthly loop. This is common for the
    # strategic resources. Never skip prepayment, delayed output or debits.
    flat=' '.join(p10eq('q'+k,0) for k in _Q14_ACTION+('loss','charge'))
    quick=flat+' '+check('qstock','>=',0)+' '+check('qbalance','>=',0)
    fast=block([mathv('qlow','sst_qstock'),Cond(check('qbalance','<','sst_qlow'),mathv('qlow','sst_qbalance'))])
    quote=block([mathv('qorder','sst_qneed'),
                 Cond(check('qorder','>','sst_qcap'),mathv('qorder','sst_qcap')),
                 mathv('qcost','sst_qorder',('*','sst_qprice')),inc('qbill','sst_qcost'),
                 mathv('qprobe',0)])
    # First pass computes the minimum fixed order. Only funded market
    # candidates have a second path; never add their monthly bill twice.
    purchasable=p10eq('qpass',0)+' '+' '.join(p10gt(k) for k in ('qmarket','qneed','qprice','qcap'))
    run=Cond(p10or(p10eq('qpass',0),p10gt('qorder')),block([path,Cond(purchasable,quote)]))
    replay=block([mathv('qpass',0),_f14_loop(2,[run,inc('qpass',1)])])
    # The trade ledger is always last. Never treat a shortfall of the
    # settlement currency itself as a market order.
    why=Cond(p10eq('qfirst',0),mathv('qreason',1),
          Cond(p10gt('qtrade'),Cond(p10gt('qpre'),mathv('qreason',6),mathv('qreason',8)),
          Cond(p10eq('qcap',0),mathv('qreason',2),
          Cond(check('qmarket','<=',0),mathv('qreason',3),
          Cond(check('qprice','<=',0),mathv('qreason',4),mathv('qreason',5))))))
    wins=p10or(p10gt('qok'),check('qfirst','<','sst_qmonth'),
               p10eq('qfirst','sst_qmonth')+' '+check('qpre','>','sst_qbestpre'))
    mark=Cond(check('qfirst','<=',24)+' '+wins,block([
        why,mathv('qok',0),mathv('qmonth','sst_qfirst'),mathv('qgap','sst_qslash'),
        mathv('qwhy','sst_qreason'),mathv('qresource','sst_qidx'),mathv('qbestpre','sst_qpre')]))
    return block([mathv('qorder',0),mathv('qneed',0),mathv('qfirst',25),
        mathv('qpre',0),mathv('qprobe','sst_qcap'),
        mathv('qbalance','sst_qflow',('*',24),('+','sst_qstock')),Cond(quick,fast,replay),mark])


def _f14_dates():
    tests=[]
    for key in _Q14_DATES:
        k='q'+key
        bad=[check(k,'<',0),check(k,'>','sst_qtmp')]
        if not key.startswith('finish'):
            bad.append(check(k,'>',24))
        tests.extend([mathv('qtmp','sst_'+k),floor('qtmp'),Cond(p10or(*bad),mathv('qvalid',0))])
    for suffix in ('','2'):
        # Completion 0 is allowed for a payment-only reservation. Production
        # cannot start before the paid construction month.
        has_output=p10or(*(p10or(check('qprod'+suffix+'_'+r,'>',0),check('qprod'+suffix+'_'+r,'<',0))
                           for r in FLOW14_RES))
        tests.append(Cond(check('qfinish'+suffix+'_m','<','sst_qbuild'+suffix+'_m')+' '+
                          p10or(p10gt('qfinish'+suffix+'_m'),has_output),mathv('qvalid',0)))
    return tests


def _f14_program():
    solve=_f14_solve(_f14_path())
    w=[mathv('q'+key,0) for key in _Q14_STATE]+[mathv('qok',1),mathv('qmonth',-1),mathv('qvalid',1)]
    w+=_f14_dates()
    # Map each resource to scalar registers, run exactly one inline solver
    # body, then store the result. Ordinal is not the public resource index:
    # trade has to run last, once every market order is known.
    load,store=[],[]
    for ordinal,r in enumerate([x for x in FLOW14_RES if x!='trade']+['trade'],1):
        select=p10eq('qordinal',ordinal)
        read=[mathv('qidx',FLOW14_RES.index(r)+1),mathv('qtrade',int(r=='trade')),
             mathv('qstock','sst_qstock_'+r,('-','sst_qnow_'+r)),
             mathv('qflow','sst_qflow_'+r,('+','sst_qnet_'+r)),
             mathv('qcharge','sst_qbill' if r=='trade' else 0),
             mathv('qcap',FLOW14_CAP.get(r,0)),mathv('qprice','sst_qprice_'+r)]
        read.extend(mathv('q'+k,'sst_q'+k+'_'+r) for k in _Q14_ACTION+('loss',))
        load.append(Cond(select,block(read)))
        store.append(Cond(select,block([mathv('q'+k+'_'+r,'sst_q'+source) for k,source in (
            ('min','low'),('end','balance'),('need','need'),('buy','order'))])))
    w.extend([mathv('qordinal',0),_f14_loop(len(FLOW14_RES),[inc('qordinal',1)]+load+[solve]+store)])
    w.append(Cond(p10eq('qvalid',0),block([mathv('qok',0),mathv('qwhy',7),mathv('qmonth',-1),
                                          mathv('qresource',0),mathv('qgap',0)])))
    return joint_effect(block(w))


_Q14_RESET_CALL = joint_effect(block([mathv(k,0) for k in _Q14_RESET]))
_Q14_CALC_CALL = _f14_program()


def flow14_reset():
    """Clear candidate actions only. Keep stock, income, prices and fixed commitments."""
    return [_Q14_RESET_CALL]


def flow14_calc():
    """Return one reusable country effect call. flow14_init must be on the page."""
    return [_Q14_CALC_CALL]
