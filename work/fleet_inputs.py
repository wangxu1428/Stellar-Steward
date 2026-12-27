"""Read the current local weapon tables and check a few reference matchups."""
from versioncheck import game
import csv,re
from collections import Counter
from pathlib import Path
root=game/'common'
def rows(name):
    f=root/'component_templates'/name
    with f.open(encoding='utf-8-sig',newline='') as fp:
        result=[r for r in csv.DictReader((line for line in fp if line.strip() and not line.lstrip().startswith('#')),delimiter=';') if r['key'].strip()]
    for r in result:assert all(k in r for k in ('accuracy','tracking','cooldown','range','shield_penetration','min_damage','max_damage','shield_damage'))
    return result
weapon_rows=rows('weapon_components.csv')
mutation_rows=rows('mutation_weapon_components.csv')
def compare_direct(key,defense):
    items=[r for r in weapon_rows if r['key']==key]
    assert len(items)==1
    w=items[0]
    assert float(w['shield_penetration'])==float(w['armor_penetration'])==float(w['size_damage_factor'])==0
    return .5*(float(w['min_damage'])+float(w['max_damage']))*float(w[defense+'_damage'])
plain=['SMALL_MASS_DRIVER_1','SMALL_RED_LASER']
example={k:[compare_direct(k,layer) for layer in ('shield','armor','hull')] for k in plain}
assert example[plain[0]]==[15.75,5.25,10.5] and example[plain[1]]==[5.5,16.5,13.75],example
data=(root/'global_ship_designs/extra_dimensional_ship_designs.txt').read_text('utf-8-sig')
data=re.sub(r'#.*','',data)
crisis={}
for entry in re.split(r'(?m)^\s*ship_design\s*=\s*\{',data):
    name=re.search(r'\bname\s*=\s*"(\w+)"',entry)
    if name and re.search(r'ship_size\s*=\s*(small|medium|large)_ship_ed',entry):
        eq=re.findall(r'template\s*=\s*"(\w+)"',entry)
        crisis[name[1]]=[sum(k.endswith('_PSI_SHIELD') for k in eq),sum('ARMOR' in k for k in eq)]
assert all(crisis.get('NAME_'+k)==[5,0] for k in ('Revenant','Phantom','Wraith')),crisis
print('Local weapon and mutation rows',len(weapon_rows),len(mutation_rows))
print('Base mean damage per landed hit [shield, armor, hull]',example)
print('Extra-dimensional component example [psi shields, armor]',list(crisis.items())[:3])
