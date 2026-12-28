"""Synthetic population scheduling model; no game data or runtime access.

Assumptions: three abstract worlds, one-pop moves, twelve monthly steps, known
opening vacancies and resource pressure. Suitability changes output and upkeep;
housing, migration bans, source depletion, and move cost constrain transfers.
Job actions add one worker to food, industry, or research. War raises alloy value
and research targets raise science value. Rewards are relative synthetic utility.
"""
import numpy as np

DOMAIN = 'pop'
NAMES = ('move_0_to_1','move_0_to_2','move_1_to_0','move_1_to_2','move_2_to_0','move_2_to_1',
         'world_0_food','world_0_industry','world_0_research',
         'world_1_food','world_1_industry','world_1_research',
         'world_2_food','world_2_industry','world_2_research')
FEATURE_NAMES = tuple(f'world_{w}_{v}' for w in range(3) for v in
    ('population','habitability','housing_headroom','open_jobs','migration_disabled',
     'food_pressure','energy_pressure','mineral_pressure','alloy_pressure','research_capacity')) + ('war','research_target')


def sample(xp, n, seed, shift=False):
    """Return opening-state features, simulated action utilities, and a feasible heuristic.

    RNG draws use NumPy on the host; outputs are copied to xp. Each action is
    evaluated over twelve monthly steps with suitability, pressure, crowding,
    migration attrition, war demand, and a mild diminishing-return trajectory.
    """
    r = np.random.default_rng(seed)
    d = 0.18 if shift else 0.0
    pop = r.uniform(2.0, 8.0, (n,3)).astype('f')
    hab = np.clip(r.beta(4,2,(n,3)) - d, .08, .98).astype('f')
    head = r.uniform(0,5,(n,3)).astype('f')
    jobs = r.uniform(.2,5,(n,3)).astype('f')
    jobs[:,0] = np.maximum(jobs[:,0],.5)  # world 0 always has a legal open job
    disabled = (r.random((n,3)) < (.20 + .2*shift)).astype('f')
    pressure = np.clip(r.normal(0, .75, (n,3,4)) + d, -1.8, 1.8).astype('f')
    research = np.clip(r.uniform(.15,1,(n,3)) - d*.4, .05, 1).astype('f')
    war = (r.random(n) < (.35 + .15*shift)).astype('f')
    target = np.clip(r.uniform(.2,1,n) + d*.4, .05, 1).astype('f')
    feat = np.concatenate((np.stack((pop,hab,head,jobs,disabled),axis=2), pressure, research[:,:,None]),axis=2).reshape(n,-1)
    feat = np.concatenate((feat,war[:,None],target[:,None]),axis=1).astype('f')
    pop,hab,head,jobs,disabled,pressure,research,war,target = (xp.asarray(v,dtype=xp.float32) for v in
        (pop,hab,head,jobs,disabled,pressure,research,war,target))

    # Action deltas are [sample, action, world]; resource/job changes are per action.
    srcdst = ((0,1),(0,2),(1,0),(1,2),(2,0),(2,1))
    legal = xp.ones((n,15),dtype=bool)
    for a,(s,t) in enumerate(srcdst):
        legal[:,a] = (disabled[:,s] < .5) & (disabled[:,t] < .5) & (pop[:,s] > 2.2) & (head[:,t] >= .8) & (hab[:,t] > .20)
    jobkind = tuple(i%3 for i in range(9))
    jobworld = tuple(i//3 for i in range(9))
    for a in range(6,15):
        w = jobworld[a-6]
        legal[:,a] = (jobs[:,w] >= .35) & (pop[:,w] > 1.0)

    # Initial monthly utility and action-dependent output delta in four resources.
    weights = xp.stack((1.0 + pressure[:,:,0]*.7,
                        .65 + pressure[:,:,1]*.35,
                        .7 + pressure[:,:,2]*.4,
                        .35 + war[:,None]*1.25 + pressure[:,:,3]*.5),axis=2)
    weights = np.clip(weights,.08,2.8)
    delta = xp.zeros((n,15,4),dtype=xp.float32)
    for a,(s,t) in enumerate(srcdst):
        # A move shifts existing workforce; destination suitability and source loss matter.
        delta[:,a,:] = (hab[:,t,None] - hab[:,s,None])*.35 + (head[:,t,None] > 0)*.10
    for a in range(6,15):
        w = jobworld[a-6]; kind = jobkind[a-6]
        if kind < 2:
            delta[:,a,kind] = hab[:,w]*(.75 + .12*research[:,w])
            delta[:,a,3] = -.08
        else:
            delta[:,a,:3] = -.09
    # Explicit time axis: monthly returns saturate, and migration has a one-month delay/cost.
    base = xp.sum(weights * (pop[:,:,None]*.10),axis=(1,2))
    vals = xp.zeros((n,15),dtype=xp.float32)
    for month in range(12):
        ramp = 1.0 - .025*month
        vals += ramp * xp.sum(delta * xp.mean(weights,axis=1)[:,None,:],axis=2)
    # Research is a separate target; overcrowding and low habitability reduce all gains.
    research_bonus = xp.zeros((n,15),dtype=xp.float32)
    for a in range(6,15):
        if jobkind[a-6] == 2:
            w=jobworld[a-6]
            research_bonus[:,a] = 1.5*target*research[:,w]*hab[:,w]
    crowd = xp.maximum(0, pop-head*0.35)
    vals += 12*(research_bonus - .055*xp.sum(crowd,axis=1)[:,None])
    vals -= xp.asarray([.55]*6 + [.12]*9,dtype=xp.float32)[None,:]
    vals[:, :6] -= .35 + .35*xp.mean(hab,axis=1)[:,None]
    vals[:, 6:] += 12*base[:,None]*0.0
    # Resource deficits and wartime alloy pressure make a one-worker assignment useful.
    for a in range(6,15):
        kind=jobkind[a-6]; w=jobworld[a-6]
        if kind < 2:
            vals[:,a] += 8*pressure[:,w,kind]*hab[:,w]
            vals[:,a] += 1.1*war*(kind==1)
    vals = xp.where(legal, vals, -xp.inf)

    # Strong, interpretable baseline: choose the feasible local job with largest
    # opening deficit value, or a migration into a better and emptier world.
    heur = xp.full((n,15),-1e6,dtype=xp.float32)
    for a in range(6,15):
        k=jobkind[a-6]; w=jobworld[a-6]
        heur[:,a] = (pressure[:,w,k]*hab[:,w] if k<2 else target*research[:,w]*hab[:,w])
        if k==1: heur[:,a] += war*1.1
    for a,(s,t) in enumerate(srcdst):
        heur[:,a] = (head[:,t]*hab[:,t] - head[:,s]*.15 + (hab[:,t]-hab[:,s])*2.0 - .3)
    heur = xp.where(legal,heur,-1e6)
    baseline = xp.argmax(heur,axis=1).astype(xp.int32)
    return xp.asarray(feat,dtype=xp.float32), vals.astype(xp.float32), baseline
