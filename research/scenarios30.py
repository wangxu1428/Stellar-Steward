"""Construct reproducible marginal-value scenarios without exporting game scripts."""
import json
from pathlib import Path
import argparse
from .rules30 import compile_rules,typical
from .economy30 import price_changes


def production_example(strategic):
    original=dict(size=100,used=90,cap=100,stability=55,science=160,unity=90,agenda=10,
                  fleet_value=90,ship_upkeep=40,exposed_output=100)
    change=dict(original,size=120,used=120,stability=46,science=190,unity=95,
                fleet_value=120,ship_upkeep=53,exposed_output=110)
    return price_changes(original,change,strategic)


def scenarios(game,quotes):
    table=compile_rules(game,typical())
    cases={}
    for resource,row in table.items():
        ask,bid=quotes[resource]['last']
        cases[resource]=[]
        for name,option in row['options'].items():
            # Three hypothetical distributions of exposed jobs and strategic demand.
            # The accounting unit is a fraction of the replacement ask. Positive
            # and negative coefficients are signed sensitivities, not forecasts.
            for scarcity,war in [(1,1),(6,.3),(2,4)]:
                def price(field):
                    if 'upkeep' in field or 'cost' in field or 'reduction' in field:
                        return -ask*(4 if 'upkeep' in field else 1)
                    if 'ship_' in field or 'weapon_' in field:
                        return ask*war
                    if 'stability' in field:
                        return 0.  # This fixture has no habitat.
                    if field in ('planet_metallurgists_produces_mult','planet_farmers_food_produces_add',
                       'planet_translucers_rare_crystals_produces_mult','planet_chemists_volatile_motes_produces_mult',
                       'planet_refiners_exotic_gases_produces_mult'):
                        return ask*scarcity*2
                    return ask
                def total(effects):
                    return sum(price(k)*v for k,v in effects.items())
                cases[resource].append([ask,bid,total(option),*[total(z) for _,z in row['stages']]])
    return cases


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('game',type=Path)
    cli.add_argument('evidence',type=Path)
    args=cli.parse_args()
    print(json.dumps(scenarios(args.game,json.loads(args.evidence.read_text())['quotes'])))
