from modbuild import db,bracket,buy,sell,lots,res,game
from versioncheck import summary
import re
ds=summary()
v={k:float(x) for k,x in ds['values'].items()}
def expected(k,val):
    assert v[k]==val,(k,val,v[k])
for k,x in dict(BASE=100,FLOOR=50,FROM_DISTRICTS=.5,FROM_SYSTEMS=1,FROM_COLONIES=20,FROM_BRANCH_OFFICES=5,FROM_POPS=.005,TECH_COST_PENALTY=.002,TRADITION_COST_PENALTY=.002,COUNCIL_AGENDA_COST_PENALTY=.001).items():
    expected('EMPIRE_SIZE_'+k,x)
for k,x in dict(ASCENSION_PERKS_SLOTS=8,TENETS_TIER_MAX=3,TRADITION_COST_AMOUNTS=300,TRADITION_COST_TRADITION=8,TRADITION_COST_TRADITION_EXP=1.8,TRADITION_COST_MULT_TRADITION_GROUP=0,PLANET_ASCENSION_HARD_CAP=10,PLANET_ASCENSION_STARTING_POINT=3,PLANET_ASCENSION_COMPLETION_BONUS=4,PLANET_ASCENSION_SPRAWL_SCALE=10,PLANET_ASCENSION_SUM_SCALE=.6,PLANET_ASCENSION_SPRAWL_MODIFIER=-.05).items():expected(k,x)
checks=[
('ethics/00_ethics.txt','ethic_absolute_pacifist',[-.30]),
('menace_perks/00_menace_perks.txt','menp_force_of_will_dominion',[-.25]),
('traditions/00_domination.txt','tr_domination_finish',[-.05,-.05]),
('traditions/00_harmony.txt','tr_harmony_kinship',[-.05,-.05]),
('traditions/00_synchronicity.txt','tr_synchronicity_kinship_gestalt',[-.05]),
('technology/00_soc_tech.txt','tech_psionic_theory',[-.05]),
('ideologies/tenets/00_tenets.txt','tenet_civility',[-.025,-.05,-.1]),
('ideologies/tenets/00_tenets.txt','tenet_pluralism',[-.07,-.15,-.30]),
('traditions/01_virtuality.txt','tr_virtuality_2',[-.1]),
('governments/authorities/00_authorities.txt','auth_democratic',[-.1,-.1,-.1])]
for filename,source,vals in checks:
    got=[float(n) for n in re.findall(r'\bempire_size_pops_mult\s*=\s*(-?[\d.]+)',bracket(db(filename),source))]
    assert got==vals,(filename,source,got,vals)
assert re.search(r'@genomic_purity_pop_size\s*=\s*-0\.10?\s',db('scripted_variables/08_scripted_variables_biogenesis.txt'))
# Recompute the largest integer trade that is back at baseline after 30 ticks, from neutral.
U=100000
def div(a,b):return (-1 if (a<0) != (b<0) else 1)*(abs(a)//abs(b))
def drift(q,lot,negative):
    s='NEG' if negative else 'POS'
    step=lambda k:round(v['PRICE_CHANGE_EQ_'+s+'_'+k]*U)
    c,d,x=step('C'),step('D'),step('X0')
    mult=v['MARKET_FLUCTUATION_'+('BELOW' if negative else 'ABOVE')+'_BASE_PRICE']*v['INTERNAL_MARKET_FLUCTUATION_MULT']
    f=(-1 if negative else 1)*div(div(q*U,lot)*round(mult*U),U)
    for _ in range(30):
        if abs(f)<round(v['MARKET_FLUCTUATION_EPSILON']*U):return 0
        t=div(c*U+x*(f-d),f-d)
        f=d+div(c*U,t+div(U,int(v['INTERNAL_MARKET_DAYS_TO_BASE_PRICE']))-x)
    return f
for i,r in enumerate(res):
    data=bracket(db('strategic_resources/00_strategic_resources.txt'),r)
    lot=int(re.search(r'market_amount\s*=\s*(\d+)',data)[1])
    assert lot==lots[i]
    for side,limit in [(False,buy[i]),(True,sell[i])]:
        assert all(drift(k,lot,side)==0 for k in range(limit+1)),(r,side,limit)
        assert drift(limit+1,lot,side)!=0,(r,side,limit+1)
print('Versioned coefficients and 22 domestic trade boundaries passed')
