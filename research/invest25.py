"""One marginal 100-pop tranche. Prices in quarter energy equivalents.

The payoff is a scenario, not a claim about hidden game weights. The same
integer formula drives the event compiler and the batch counterfactuals.
"""
# Net of civilian opportunity and input costs, before building upkeep.
# Lab produces four points at a scenario price of 2.5, costs 3 in inputs
# and one in lost civilian output. War values alloys above research.
JOBS = {'lab':('physicist','calculator_physicist'),
        'forge':('foundry','fabricator'), 'mine':('miner','mining_drone'),
        'power':('technician','technician_drone')}
BUILD = {'lab':'building_physics_lab_1','forge':'building_foundry_1'}
RATES = {'peace':(24,20,16,18), 'industry':(16,32,20,18)}
ROLES = tuple(JOBS)
# Each feasible alternative spends its own capital exactly once. Migration
# delay and opportunity fee are estimates. No automatic remote new build.
OPTIONS = tuple((k,a) for k in ROLES for a in ('local','cross','build')
                if a!='build' or k in BUILD)


def terms(role,action,mode):
    if (role,action) not in OPTIONS:
        raise ValueError('Unsupported plan')
    gain=RATES[mode][ROLES.index(role)]
    if action=='build':
        return 12,400*4,gain-2*4
    if action=='cross':
        return 2,150*4,gain
    return 0,0,gain


def rank(months,mode):
    if type(months) is not int or not 1<=months<=240:
        raise ValueError('Invalid forecast horizon')
    result=[]
    for role,action in OPTIONS:
        delay,cost,gain=terms(role,action,mode)
        score=max(months-delay,0)*gain-cost
        if score>0:
            result.append((role,action,score,delay+(cost+gain-1)//gain))
    return sorted(result,key=lambda r:-r[2])


def calendar(mode):
    # Compile exact change points of the positive plan order, no lookahead
    # into played outcomes. Inclusive start, exclusive stop in game days.
    spans=[]
    for m in range(240):
        order=[(r,a) for r,a,_,_ in rank(240-m,mode)]
        if not spans or spans[-1][2]!=order:
            spans.append([30*m,30*m,order])
        spans[-1][1]+=30
    return spans


def batch(xp,months,industry,allowed):
    """Columns correspond to OPTIONS, with hold (0) winning zero-profit ties."""
    d,c,g=xp.asarray([[terms(r,a,m) for r,a in OPTIONS]
                      for m in RATES],dtype=xp.int64)[industry].transpose(2,0,1)
    values=xp.maximum(months[:,None]-d,0)*g-c
    scores=xp.where(allowed,values,0)
    return xp.where(scores.max(axis=1)>0,scores.argmax(axis=1),-1),values
