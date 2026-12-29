"""Scenario capacity planning with conserved employees and competing order books."""
from types import SimpleNamespace
import torch
from .production56 import S
from .markets56 import settle
from .cost55 import tradition_cost

# A single site can produce ordinary jobs or add research/industry capacity.
# The scenario schedules aggregate projects, not a reconstruction of in-game AI.
LANES=6
ROLES=8
BILLS=('surface','fleet','colony','support','outpost','station','base','army','tradition','leader')
SWITCHES=('processing','households','research_cost','upkeep','trade','market','fleet',
          'colonies','frontier','sites','technology','growth','tradition','support','stance')
SCENARIOS=('full',)+tuple('fixed_'+x for x in SWITCHES)+('cautious','urgent')


def init(b,scenarios):
    x=b.stock
    n=x.size(0)
    if len(scenarios)!=n or any(k not in SCENARIOS for k in scenarios):
        raise ValueError('one valid scenario per row')
    def zeros(*shape):
        return x.new_zeros((n,*shape))
    def values(v):
        return x.new_tensor(v)[None,:]
    f=SimpleNamespace(**{k:torch.tensor([v=='fixed_'+k for v in scenarios],device=x.device)
                         for k in SWITCHES})
    s=SimpleNamespace()
    for k in ('productivity ships support in_transit naval_gain outposts network bases power colonies '
              'leaders developing influence_spent outpost_wait station_wait base_wait claim_start '
              'base_start network_start surface_start finished colony_start fleet_start support_start '
              'techs growth_carry transit_wait develop_wait army army_wait stress latest').split():
        setattr(s,k,zeros())
    s.stock=x.clone()
    s.unpaid=zeros(8)
    s.consecutive=zeros(8)
    s.net=b.net[:,:8].clone()
    s.jobs=b.jobs.clone()
    s.population=b.population.clone()
    s.size=b.initial[:,2].clone()
    s.picks=b.traditions.clone()
    s.slots=b.jobs[:,:8]+b.vacancies
    s.worlds=b.worlds.clone()
    s.claim_price=b.outpost.clone()
    s.development=b.development
    s.research=zeros(3)
    s.tech_level=zeros(3)
    s.elapsed=0
    s.urgency=x.new_tensor([{'urgent':135,'cautious':75}.get(k,100) for k in scenarios])
    s.lanes=values(range(LANES))
    s.site_clock=zeros(LANES)
    s.site_work=zeros(LANES)
    s.ship_clock=zeros(LANES)
    s.ship_work=zeros(LANES)
    s.goods=values(range(5))
    s.lots=values([100,100,100,50,25])*S
    s.reserve=values([300,160,300,140,100])*S
    s.book=10000+torch.div(b.depth,1000,rounding_mode='trunc')
    s.cooldown=zeros(5)
    s.candidates=values(range(1,11))[:,:,None]
    s.ship_need=zeros()
    s.colony_need=zeros(2)
    s.site_need=zeros()
    s.roles=values(range(ROLES))
    s.enabled=(b.jobs[:,:8]>0)|(s.roles==7)
    s.enabled[:,3]&=~b.hive
    s.units=values([200,200,200,150,150,150,120,200])
    s.costs=values([300,300,300,500,500,400,400,500])*S
    s.days=values([8,8,8,16,16,12,12,16])
    s.maintenance=values([1,1,1,2,2,2,2,2])
    # Mid-term staffing shares are scenario targets in thousandths.
    s.shares=values([92,105,100,94,78,150,49,55])+b.hive[:,None]*values(
        [0,50,20,-94,10,35,65,22])
    s.inventory=values([0,1,2,3,4,7,7,6])
    s.site_gate=b.site_wait.clone()
    s.ship_gate=b.ship_wait.clone()
    s.support_goal=b.shipyards+3
    return s,f


def admit(free,kind,duration,clock,tasks):
    # Exactly one new job per month per order book, in an actually idle lane.
    first=free&(free.long().cumsum(1)==1)&(kind>0)[:,None]
    return torch.where(first,duration[:,None],clock),torch.where(first,kind[:,None],tasks)


def priorities(b,s):
    current=s.population[:,None]
    goal=current*s.shares//1000
    pending=((s.site_work[:,:,None]==s.roles[:,None,:]+1).sum(1)*s.units)
    room=goal-s.slots-pending
    # Raise priority for a genuine shortage under the current production mix.
    need=(s.stock+6*s.net).gather(1,s.inventory.expand_as(room))
    short=(need<0)*700
    short[:,5]=0
    short[:,6]=0
    short[:,1]+=(s.net[:,1]<20*S)*120
    short[:,3]+=(s.net[:,3]<3*S)*110
    short[:,4]+=(s.net[:,4]<12*S)*150
    short[:,7]+=(s.net[:,6]<15*S)*120
    return (room+short).masked_fill(~s.enabled,-10**8)


def site_plan(b,s,f):
    weight=priorities(b,s)
    free=(s.site_clock==0)&(s.lanes<s.worlds[:,None])&(s.site_gate==0)[:,None]
    pick=s.roles==weight.argmax(1,keepdim=True)
    # New specialized zones add a periodic infrastructure bill. Its estimate
    # is paid together with the site, never again on completion.
    expansion=((s.surface_start+1)%6==0)
    price=((pick*s.costs).sum(1)+expansion*850*S)*b.construction//100
    spare=s.jobs[:,8]-s.population*(8-4*b.hive.long())//100
    need=(weight.amax(1)>0)&(spare>=0)&~f.sites
    return need,price,free,pick,expansion


def ship_plan(b,s,f):
    # Market demand and admission share the same actual lanes and priorities.
    lanes=getattr(s,"yard_lanes",s.lanes)
    free=(s.ship_clock==0)&(lanes<(b.shipyards+s.bases)[:,None])&(s.ship_gate==0)[:,None]
    available=free.any(1)
    active=(s.transit_wait==0)&(s.develop_wait==0)&(s.ship_work!=2).all(1)
    colony=available&(s.colony_start<(s.outposts+3)//5)&~f.colonies&active
    support_target=(s.outposts//3+1).minimum(s.support_goal+s.bases)
    support=available&~colony&(s.support_start<support_target)&~f.support
    target=(s.elapsed+12)*s.urgency//480
    capacity=35+30*s.worlds+25*(s.bases+b.starbases)+s.outposts*3
    wants=(s.fleet_start<target)&(b.naval+s.naval_gain<capacity*(1+b.bonus))
    if hasattr(s,"navy"):
        wants=s.navy.request(b,s,wants)
    fleet=available&~colony&~support&wants&~f.fleet
    return free,colony,support,fleet


def preview(b,s,f):
    need,price,free,_,_=site_plan(b,s,f)
    s.site_need=price*(need&free.any(1))
    _,colony,support,fleet=ship_plan(b,s,f)
    s.ship_need=2*b.colonizer*S*colony+b.hull*S*support+115*b.hull*S//100*fleet
    s.colony_need[:,0]=(2+3*b.hive.long())*b.colonizer*S*colony
    s.colony_need[:,1]=2*(~b.hive)*b.colonizer*S*colony


def start_surface(b,s,f,stock):
    need,price,free,pick,expansion=site_plan(b,s,f)
    reserve=(-s.net[:,1]).clamp_min(0)
    start=need&free.any(1)&(stock[:,1]>=price+reserve)
    role=(pick*(s.roles+1)).sum(1)*start
    duration=(pick*s.days).sum(1)+expansion*4
    if hasattr(s,"realm"):
        duration=s.realm.duration(duration,24)
    s.site_clock,s.site_work=admit(free,role,duration,s.site_clock,s.site_work)
    s.surface_start+=start
    return price*start


def start_space(b,s,f,stock):
    # Survey pace, deposit density and accessible sites are declared assumptions.
    # A survey does not award a planet. Claims, extraction and founding are separate.
    a=~f.frontier
    open_now=(s.outpost_wait==0)&(s.elapsed>=5)
    desired=(s.elapsed+6)*s.urgency//1200
    # Scenario for AI-controlled major powers. Reprice the expansionist
    # stance after ten years, independently of observed changes in the logs.
    shifted=b.expansionist&~f.stance&(s.elapsed>120)
    s.claim_price=b.outpost+shifted*10*S
    claim=a&open_now&(s.claim_start<desired)&(stock[:,5]>=b.adjacent)&(stock[:,4]>=s.claim_price)
    s.outpost_wait+=claim.long()*8
    s.claim_start+=claim
    stock[:,4]-=claim*s.claim_price
    stock[:,5]-=claim*b.adjacent
    s.influence_spent+=claim*b.adjacent
    grant=(s.network_start<s.outposts+1)
    station=a&grant&(s.station_wait==0)&(stock[:,1]>=270*S+(-s.net[:,1]).clamp_min(0))
    s.station_wait+=station.long()*7
    s.network_start+=station
    stock[:,1]-=station*270*S
    basis=b.starbases+s.base_start
    allow=b.base_limit+s.outposts//7
    base=a&(s.base_wait==0)&(basis<allow)&(s.base_start<s.outposts//5)&(stock[:,4]>=430*S)
    s.base_start+=base
    s.base_wait+=base*14
    stock[:,4]-=base*350*S
    return claim.long(),station.long(),base.long()


def start_ships(b,s,f,stock):
    free,need,service,requested=ship_plan(b,s,f)
    # Colony ships take a specific adjustment on top of general hull prices.
    colony=torch.zeros_like(stock)
    colony[:,2]=(2+3*b.hive.long())*b.colonizer*S
    colony[:,3]=2*(~b.hive)*b.colonizer*S
    colony[:,4]=2*b.colonizer*S
    after,ok,price=settle(stock,colony*need[:,None])
    launch=ok&need
    stock.copy_(after)
    # Service vessels and combat ships share lanes and compete with colony ships.
    reserve=(-s.net[:,4]).clamp_min(0)
    attendant=service&(stock[:,4]>=b.hull*S+reserve)
    stock[:,4]-=attendant*b.hull*S
    rate=115*b.hull*S//100
    fleet=requested&(stock[:,4]>=rate+reserve)
    yard=getattr(s,"yard",None)
    if yard is not None:
        upgraded=yard.order(s,stock,free,requested,reserve)
        fleet &= ~upgraded
    stock[:,4]-=rate*fleet
    tag=launch.long()*2+attendant.long()*3+fleet.long()
    duration=2+10*launch.long()
    if yard is not None:
        tag+=upgraded.long()
        duration=torch.where(upgraded,yard.duration,duration)
    if hasattr(s,"realm"):
        duration=s.realm.duration(duration,9)
    s.ship_clock,s.ship_work=admit(free,tag,duration,s.ship_clock,s.ship_work)
    s.fleet_start+=tag==1
    s.support_start+=attendant
    s.colony_start+=launch
    if hasattr(s,"realm"):
        extra=s.realm.reinforce(s,stock,free,fleet,rate,reserve,duration)
        return rate*fleet+extra,price,attendant*b.hull*S
    return rate*fleet,price,attendant*b.hull*S


def pay(b,s,f,stock):
    bills=stock.new_zeros((len(stock),len(BILLS),8))
    # Finish the payment transaction before calculating current-period output.
    surface=start_surface(b,s,f,stock)
    stock[:,1]-=surface
    bills[:,0,1]=surface
    claim,network,base=start_space(b,s,f,stock)
    bills[:,4,4],bills[:,4,5]=claim*s.claim_price,claim*b.adjacent
    bills[:,5,1],bills[:,6,4]=network*270*S,base*350*S
    fleet,colony,support=start_ships(b,s,f,stock)
    bills[:,1,4],bills[:,2],bills[:,3,4]=fleet,colony,support
    if hasattr(s,"yard"):
        bills[:,1,:]+=s.yard.debit
    army=((s.army_wait==0)&(s.army<s.outposts)&(stock[:,1]>=450*S)&~f.fleet)
    bills[:,7,1]=army*100*S
    stock[:,1]-=bills[:,7,1]
    s.army_wait+=army*3
    s.army+=army
    fee=tradition_cost(s.picks,torch.ones_like(s.picks),s.size)
    adopt=(stock[:,7]>=fee)&~f.tradition&(s.picks<42)
    if hasattr(s,"realm"):
        adopt &= (s.picks!=18)|s.realm.ascend
    bills[:,8,7]=adopt*fee
    s.picks+=adopt
    stock[:,7]-=bills[:,8,7]
    hire=(s.leaders<s.bases+1)&(stock[:,7]>=400*S)&~f.support
    bills[:,9,7]=hire*200*S
    s.leaders+=hire
    stock[:,7]-=bills[:,9,7]
    return stock,bills


def progress(s):
    # Book completions only after the settlement that consumed their last month.
    done=(s.site_clock==1)
    active=done[:,:,None]&(s.site_work[:,:,None]==s.roles[:,None,:]+1)
    slots=active.sum(1)
    s.slots+=slots*s.units
    s.power+=(slots*s.maintenance).sum(1)
    s.latest=done.sum(1)
    s.finished+=s.latest
    s.site_work.masked_fill_(done,0)
    s.site_clock=(s.site_clock-1).clamp_min(0)
    s.site_gate=(s.site_gate-1).clamp_min(0)
    arrived=s.develop_wait==1
    s.colonies+=arrived
    s.worlds+=arrived
    s.develop_wait=(s.develop_wait-1).clamp_min(0)+(s.transit_wait==1)*s.development
    s.developing=(s.develop_wait>0).long()
    done=s.ship_clock==1
    s.transit_wait=(s.transit_wait-1).clamp_min(0)+(done&(s.ship_work==2)).sum(1)*6
    s.in_transit=(s.transit_wait>0).long()
    s.ships+=(done&(s.ship_work==1)).sum(1)
    s.support+=(done&(s.ship_work==3)).sum(1)
    s.naval_gain=s.ships*5
    if hasattr(s,"yard"):
        s.yard.finish(s,done)
    s.ship_work.masked_fill_(done,0)
    s.ship_clock=(s.ship_clock-1).clamp_min(0)
    s.ship_gate=(s.ship_gate-1).clamp_min(0)
    for attr,wait in (('outposts','outpost_wait'),('network','station_wait'),('bases','base_wait')):
        timer=getattr(s,wait)
        setattr(s,attr,getattr(s,attr)+(timer==1))
        setattr(s,wait,(timer-1).clamp_min(0))
    s.army_wait=(s.army_wait-1).clamp_min(0)
    return arrived


def staff(b,s,f,arrived,net,missing):
    # Growth and productivity are structural scenarios, with integer carry, not
    # imported population outcomes. Moving to a new world creates no employees.
    # This is an exposure ledger, not negative inventory. A shortage affects
    # growth while active and leaves an auditable record after recovery.
    s.unpaid+=missing
    s.consecutive=(s.consecutive+1)*(missing>0)
    shortage=(s.consecutive[:,:5]>0).any(1)
    s.stress=(s.stress+shortage*2-(~shortage).long()).clamp(0,12)
    growth=s.population*(105+30*b.hive.long())+s.worlds*120000+b.machine_origin*120000
    if hasattr(s,"realm"):
        growth=growth*(1000+s.realm.fx[:,25])//1000
    s.growth_carry+=growth*(24-s.stress)*(~f.growth)//24
    new=s.growth_carry//S
    s.growth_carry%=S
    s.population+=new
    s.jobs[:,8]+=new
    # Existing spare civilians or maintenance drones can be reassigned. A new
    # settlement moves some into government and services, never into two roles.
    floor=s.population*(8-4*b.hive.long())//100
    available=(s.jobs[:,8]-floor).clamp(0,100)
    staff_target=arrived*100+20*s.latest
    allocate=available.minimum(staff_target)
    s.jobs[:,9]+=allocate
    s.jobs[:,8]-=allocate
    available-=allocate
    empty=(s.slots-s.jobs[:,:8]).clamp_min(0)*s.enabled
    priority=priorities(b,s).masked_fill(empty==0,-10**9)
    index=priority.argmax(1,keepdim=True)
    hires=(available[:,None].minimum(empty))*(s.roles==index)
    s.jobs[:,:8]+=hires
    s.jobs[:,8]-=hires.sum(1)
    s.size=b.initial[:,2]+(s.population-b.population)//200+10*s.colonies+s.outposts+s.finished//2
    points=net[:,8:].clamp_min(0)
    if hasattr(s,"realm"):
        s.size=s.realm.size(b,s)
        s.research+=s.yard.research(points*(1000+s.realm.fx[:,0,None])//1000,f.technology)
        s.techs=s.tech_level.sum(1)+s.yard.completed
        return
    if hasattr(s,"yard"):
        points=s.yard.research(points,f.technology)
    s.research+=points
    price=(2200+550*s.tech_level)*(1000+2*(s.size[:,None]-100).clamp_min(0))*100
    done=(s.research>=price)&(~f.technology)[:,None]
    s.research-=done*price
    s.tech_level+=done
    s.techs=s.tech_level.sum(1)
    if hasattr(s,"yard"):
        s.techs+=s.yard.completed
    s.productivity=(s.techs*900).clamp_max(30000)
