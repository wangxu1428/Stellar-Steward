"""Valuation of two first-stage bioship templates at reviewed base prices."""
from shipdb import stats,var,c,clean,braces,field
from collections import Counter
import re
def price(keys):
    cost=Counter()
    def unit(key):
        if key=='SMALL_BIO_ARMOR_2':
            src=clean(c/'inline_scripts/ship_components/bio_ship_armor.txt')
            assert '@armor_' in src
            return {'alloys':float(var['@armor_s_t2_cost'])}
        if key=='WEAVER_STAGE_1_buffer':
            src=clean(c/'section_templates/biogenesis_weaver.txt')
            block=next(braces(t,'ship_section_template') for t in re.split(r'(?m)(?=^ship_section_template\s*=)',src) if key in t)
            cost=braces(braces(block,'resources'),'cost')
            return {'food':float(var[field(cost,'food')])*float(var[field(cost,'mult')])}
        if key in ('EVASION_GUN_1','ANTI_EVASION_GUN_1'):
            stem='anti_' if key.startswith('ANTI') else ''
            src=clean(c/f'inline_scripts/ship_components/bio_weaver_{stem}evasion_weapons.txt').replace('$TIER$','1')
            raw=[braces(x,'cost') for x in re.split(r'(?m)(?=^\s*cost\s*=)',src) if re.search(r'^\s*cost\s*=',x)]
            assert len(raw)>=2
            out={}
            for x in raw[:2]:
                r='food' if field(x,'food') else 'alloys'
                m=field(x,'mult','1')
                out[r]=float(var[field(x,r)])*float(var.get(m,m))
            return out
        return stats(key)[0]
    for k in keys:cost.update(unit(k))
    return dict(cost)
def baseline():
    common='BIO_HYPER_DRIVE_1 BIOSHIP_SENSOR_1 BIO_COMBAT_COMPUTER_DEFAULT'.split()
    armor='SMALL_BIO_SHIELD_1 SMALL_BIO_ARMOR_2'.split()
    ant=price(common+armor+'MAULER_STAGE_1_swarm MANDIBLE_1 SMALL_BIO_MASS_DRIVER_1 REACTOR_BOOSTER_1 CORVETTE_BIO_FUSION_REACTOR BIO_SHIP_THRUSTER_1 MAULER_STAGE_1_GROWTH_1'.split())
    spider=price(common+armor*3+'WEAVER_STAGE_1_buffer MEDIUM_BIO_MASS_DRIVER_1 MEDIUM_BIO_MASS_DRIVER_1 EVASION_GUN_1 ANTI_EVASION_GUN_1 REACTOR_BOOSTER_1 REACTOR_BOOSTER_1 DESTROYER_BIO_FUSION_REACTOR DESTROYER_BIO_SHIP_THRUSTER_1 WEAVER_STAGE_1_GROWTH_1'.split())
    return ant,spider
if __name__=='__main__':print(baseline())
