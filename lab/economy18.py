"""One opening industrial policy per eligible country. All later play is vanilla AI."""
import re
import zipfile
from .ends18 import snapshot
from .order_save16 import _block, _records
from .panel17 import entries

POLICIES={'economic_policy':'economic_policy_military','drone_policy':'drone_policy_thinker'}

# L4 fit from research.industry18.train(cupy,131072,180884).
# Frozen before the GPU trial. Inference requires neither CUDA nor NumPy.
WEIGHTS=(-0.17947459091110804,0.5670745357731777,-0.5615057102776101,
         -0.40215020046396904,0.3768254689869842,0.03569571413416411,
         0.5140307985004278,-0.07196439001817995,0.47505470692321466,
         -0.08731252795636897)


def advantage(x):
    from research.industry18 import basis
    return sum(v*w for v,w in zip(basis(x),WEIGHTS,strict=True))


def current(save):
    with zipfile.ZipFile(save) as archive:
        text=archive.read('gamestate').decode().replace('\r','')
    result={}
    for cid,b in _records(_block(text,'country',0),1).items():
        options=re.findall(r'policy="(economic_policy|drone_policy)"\s+selected="(\w+)"',b)
        if len(options)==1:
            result[int(cid)]=options[0]
    return result


def pressure(row,policy):
    """Opening monthly buffer for the most exposed input. Gross income is a proxy
    for job income. Keep a separate stock reserve and the fractional policy cost."""
    hive=policy=='drone_policy'
    rate=.20 if hive else .25
    limits=[]
    for resource in (('energy','food','minerals') if hive else ('consumer_goods',)):
        gross=row['income'].get(resource,0)
        cost=row['expenses'].get(resource,0)
        stock=row['stock'].get(resource,0)
        if gross<=0:
            raise ValueError('Unsupported missing input')
        limits.append((gross-cost-rate*gross+stock/24,gross,cost,stock))
    _,gross,cost,stock=min(limits)
    return [gross,cost,stock,rate,row['income']['alloys'],row['net']['alloys']]


def choose(x,controller):
    income,cost,stock,rate,_,_=x
    if controller=='rule18':
        return income*(1-rate)-cost+stock/24>=0
    if controller=='gpu18':
        return advantage(x)>0
    raise ValueError('Unknown trial')


def compile_trial(tag,save,rows,controller):
    states=current(save)
    source={r['country_id']:r for r in snapshot(save)['countries']}
    effects=[]
    decisions={}
    for key,row in entries(tag,rows).items():
        cid=row['country_id']
        policy,before=states[cid]
        if before not in (policy+'_balanced',POLICIES[policy]):
            raise ValueError('Unsupported day-zero policy')
        x=pressure(source[cid],policy)
        request=before!=POLICIES[policy] and choose(x,controller)
        option=POLICIES[policy] if request else before
        decisions[key]=dict(country_id=cid,policy=policy,before=before,target=option,features=x)
        def marker(phase):
            return f'log = "SSTECON|{key}|[GetDate]|{option}|{phase}"'
        action=marker('keep')
        if request:
            action=f'''if = {{
                limit = {{ can_change_policy = {policy}
                    can_set_policy = {{ policy = {policy} option = {option} }} }}
                set_policy = {{ policy = {policy} option = {option} cooldown = yes }}
                if = {{ limit = {{ can_change_policy = {policy} }} {marker('unconfirmed')} }}
                else = {{ {marker('locked')} }}
            }} else = {{ {marker('blocked')} }}'''
        effects.append(f'''every_country = {{
            limit = {{ is_multiplayer = no is_ironman = no is_country_type = default
                      has_country_flag = sstpanel_{key} }}
            {action}
        }}''')
    return '\n'.join(effects),decisions
