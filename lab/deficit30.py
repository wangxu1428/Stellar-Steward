"""Sequential interventions in a dedicated, single-player lab seed only."""
import argparse
from pathlib import Path
import re
from . import runner as r,program as p
from .deficit29 import event,launch

CASES=(
 ('alloys',18,'invest_in_alloys_production','planet_metallurgists_produces_mult'),
 ('food',180,'invest_in_farmers','planet_farmers_food_produces_add'),
 ('minerals',180,'cut_investment','planet_metallurgists_upkeep_mult'),
 ('consumer_goods',100,'cut_investment','planet_pops_consumer_goods_upkeep_mult'),
 ('energy',250,'cut_science_investment','planet_buildings_energy_upkeep_mult'),
 ('volatile_motes',10,'invest_in_mote_producers','planet_chemists_volatile_motes_produces_mult'),
 ('exotic_gases',10,'invest_in_gas_producers','planet_refiners_exotic_gases_produces_mult'),
 ('rare_crystals',10,'invest_in_crystal_producers','planet_translucers_rare_crystals_produces_mult'))


SPECIAL=(('sr_dark_matter',5,None,'ship_speed_reduction'),
         ('sr_zro',5,None,'psionic_pop_bonus_workforce_mult'),
         ('sr_living_metal',5,None,'planet_jobs_produces_mult'))


def cases(mode):
    if mode=='swing':
        return CASES[:1]
    return CASES[5:]+SPECIAL if mode.startswith('upkeep') else CASES


def install(profile,mode):
    mod=profile/'mod/stellar_steward_observer'
    mc=mod/'common/static_modifiers/sst30.txt'
    mc.parent.mkdir(exist_ok=True)
    commands=profile/'commands_at_date.txt'
    lines=commands.read_text('utf8').splitlines()
    modifiers=[]
    events=['namespace = ssprobe']
    loc=['l_english:']
    for i,(resource,drain,approach,measure) in enumerate(cases(mode)):
        base=300*i
        key='sst30_'+resource
        sit='situation_'+('mineral' if resource=='minerals' else resource)+'_deficit'
        act='deficit_approach_'+(approach or 'do_nothing')
        def push(body,days):
            j=len(events)
            events.append(event(j,body))
            lines.extend(f'{p.date(base+t)} = "event ssprobe.{j}"' for t in days)
        if mode=='swing':
            # Inventory/settlement interventions at frozen quotes, never an actual market fill.
            modifiers.append(f'{key} = {{ country_civics_alloys_upkeep_add = 40 }}')
            push('add_resource = { trade = 1500 }',[3])
        elif mode.startswith('upkeep'):
            tech=resource.removeprefix('sr_')
            modifiers.append(f'{key} = {{ country_civics_{resource}_upkeep_add = {drain} }}')
            modifiers.append(f'{key}_income = {{ country_base_{resource}_produces_add = 1 }}')
            loc.append(f' {key}_income:0 "Test supply {resource}"')
            push(f'''give_technology = {{ tech = tech_mine_{tech} message = no }}
                  add_modifier = {{ modifier = {key}_income days = -1 }}''',[1])
        else:
            modifiers.append(f'{key} = {{ country_base_{resource}_produces_add = -{drain} }}')
        loc.append(f' {key}:0 "Test {resource}"')
        push(f'add_modifier = {{ modifier = {key} days = -1 }} add_resource = {{ {resource} = -50000 }}',[4])
        if approach and mode in ('invest','upkeep','swing'):
            push(f'''every_situation = {{
              limit = {{ is_situation_type = {sit} NOT = {{ current_situation_approach = {act} }} }}
              set_situation_approach = {act}
            }}''',[34,64])
        if mode=='swing':
            push('add_resource = { alloys = 125 trade = -650 }',[67,127])
            push('add_resource = { alloys = -75 trade = 210 }',[97])
            push(f'remove_modifier = {key}',[157])
        else:
            push(f'''remove_modifier = {key} add_resource = {{ {resource} = 300 }}''',[67])
        check=f'''every_situation = {{
             limit = {{ is_situation_type = {sit} }}
             export_trigger_value_to_variable = {{ trigger = situation_progress variable = ssprog }}
             log = "D30|{resource}|[GetDate]|progress|[This.ssprog]"
             if = {{ limit = {{ current_situation_approach = {act} }} log = "D30|{resource}|[GetDate]|selected|1" }}
           }}''' if approach else ''
        push(f'''export_modifier_to_variable = {{ modifier = {measure} variable = ssprod }}
           log = "D30|{resource}|[GetDate]|effect|[This.ssprod]"
           if = {{ limit = {{ has_deficit = {resource} }} log = "D30|{resource}|[GetDate]|deficit|1" }}
           {check}''',[2,32,36,62,65,95,125,155,185,215,245,275])
    mc.write_text('\n'.join(modifiers),'utf8')
    locfile=mod/'localisation/english/sst30_l_english.yml'
    locfile.parent.mkdir(parents=True,exist_ok=True)
    locfile.write_text('\n'.join(loc)+'\n','utf-8-sig')
    (mod/'events/ssprobe.txt').write_text('\n'.join(events),'utf8')
    commands.write_text('\n'.join(sorted(lines,key=lambda x:x[:10]))+'\n','utf8')


def go(node,key,tag,mode):
    if mode not in ('control','invest','upkeep','upkeep_control','swing') or not (p._ID.fullmatch(tag) and tag.startswith('def30')
       and re.fullmatch('[0-9a-f]{64}',key)):
        raise ValueError('Invalid isolated test')
    node,game,exe,build=r.installed(node.resolve())
    with r._exclusive(node):
        r._ensure_idle()
        seed=r.local(node/'seeds'/(key+'.sav'))
        profile=node/'profiles'/tag
        plan=p.prepare(profile,seed,tag,'steady',dict(baseline=key,months=len(cases(mode))*10,
           replicate=0,controller='passive',random='saved'),game=game)
        install(profile,mode)
        launch(node,game,exe,build,profile,plan,mode,key,seed)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('node',type=Path)
    for name in ('key','tag','mode'):
        cli.add_argument(name)
    go(**vars(cli.parse_args()))
