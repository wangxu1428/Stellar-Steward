"""Run before importing the generator. Stdlib only. Detect changes without redistributing any game file."""
from pathlib import Path
import os,re,hashlib,json,sys
home=Path(__file__).resolve().parent
game=Path(os.environ.get('STELLARIS_DIR','D:/steam/steamapps/common/Stellaris')).resolve()
ref=home/'baseline.json'
def read(f):return f.read_text('utf-8-sig')
def clean(p):return re.sub(r'#.*','',read(p))
def summary():
    c=game/'common'
    if not (game/'launcher-settings.json').is_file():raise SystemExit('Set STELLARIS_DIR to the local Stellaris game directory.')
    tracked=['colony_automation','colony_automation_exceptions','traditions','tradition_categories','ideologies/tenets','governments/authorities','governments/civics','ethics','ascension_perks','menace_perks','strategic_resources','scripted_variables','technology','defines','scripted_triggers','pop_jobs','districts','buildings','zones','inline_scripts/traditions']
    tracked+=['component_templates','section_templates','ship_sizes','ship_behaviors','global_ship_designs','policies','inline_scripts/ai','inline_scripts/ship_components']
    tracked+=['diplomacy_economy','federation_laws','agreement_term_values','council_agendas','static_modifiers','traits','starbase_modules','starbase_buildings','megastructures','edicts','leader_classes','script_values','colony_types']
    tracked+=['game_rules','pop_categories','inline_scripts/pop_categories','inline_scripts/jobs']
    files={str(f.relative_to(c).as_posix()):hashlib.sha256(' '.join(clean(f).split()).encode()).hexdigest() for d in tracked for f in sorted((c/d).rglob('*.txt'))}
    for f in (c/'component_templates').glob('*.csv'):
        files[f.relative_to(c).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
    # Catch sources introduced anywhere else in common.
    for f in sorted(c.rglob('*.txt')):
        k=f.relative_to(c).as_posix()
        if k in files:continue
        raw=f.read_bytes()
        if b'empire_size_' not in raw:continue
        files[k]=hashlib.sha256(' '.join(clean(f).split()).encode()).hexdigest()
    defs=clean(c/'defines/00_defines.txt')
    values=dict(re.findall(r'(?m)^\s*((?:EMPIRE_SIZE_|TRADITION_COST_|TENETS_|MARKET_|PRICE_CHANGE_EQ_|INTERNAL_MARKET_|PLANET_ASCENSION_|ASCENSION_PERKS_SLOTS)\w*)\s*=\s*(?:\{\s*)?(-?[\d.]+)',defs))
    return {'game':json.loads(read(game/'launcher-settings.json'))['version'],'values':values,'files':files}
def diff(a,b):
    return [k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)]
def check(mode='check'):
    now=summary()
    prev=json.loads(read(ref)) if ref.is_file() else {}
    changes={k:diff(prev.get(k,{}),now[k]) for k in ['values','files']}
    print('Game:',now['game'],'    inputs:',len(now['files']),'   previous:',prev.get('game','no baseline'))
    print('Changed values',changes['values'],'   Changed files',len(changes['files']))
    if changes['files']: print('Sample',changes['files'][:6])
    if mode=='record':
        ref.write_text(json.dumps(now,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    elif prev!=now:
        report=home/'drift.json'
        report.write_text(json.dumps({'changed':changes,'new':now,'previous':prev},ensure_ascii=False,indent=2),encoding='utf8')
        raise SystemExit('Game changed. Review drift.json, update the operators and run acceptance tests before recording a new baseline.')
    return now
if __name__=='__main__':check(sys.argv[1] if len(sys.argv)>1 else 'check')
