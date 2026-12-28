"""Local disposable experiment. Uses only a fresh copy of the dedicated lab seed."""
import argparse
import re
from pathlib import Path

from . import runner as r,program as p

def event(i,body):
 return f"""country_event = {{
 id = ssprobe.{i}
 is_triggered_only = yes
 hide_window = yes
 trigger = {{ is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed }}
 immediate = {{ {body} }}
}}"""

def go(node,key,tag,branch):
 if not (p._ID.fullmatch(tag) and tag.startswith('def29') and re.fullmatch('[0-9a-f]{64}',key)):
  raise ValueError('Invalid dedicated run ID or seed hash')
 if branch not in ('net','stock','none','float','liquid'):
  raise ValueError('Select a known intervention')
 node,game,exe,build=r.installed(node.resolve())
 with r._exclusive(node):
  r._ensure_idle()
  seed=r.local(node/'seeds'/(key+'.sav'))
  profile=node/'profiles'/tag
  plan=p.prepare(profile,seed,tag,'steady',dict(baseline=key,months=20,replicate=0,controller='passive',random='saved'),game=game)
  mod=profile/'mod/stellar_steward_observer'
  mc=mod/'common/static_modifiers/sst29.txt'
  mc.parent.mkdir(exist_ok=True)
  mc.write_text('sst29_burden = { country_base_alloys_produces_add = -18 }\n','utf8')
  e=['namespace = ssprobe',event(1,'''add_modifier = { modifier = sst29_burden days = -1 }
      add_resource = { alloys = -10000 }
      log = "SS29|[GetDate]|shock"''')]
  e.append(event(2,'''export_resource_stockpile_to_variable = { resource = alloys variable = ssstock }
   export_modifier_to_variable = { modifier = planet_metallurgists_produces_mult variable = ssprod }
   export_modifier_to_variable = { modifier = planet_metallurgists_upkeep_mult variable = sscost }
   log = "SS29|[GetDate]|stock|[This.ssstock]|[This.ssprod]|[This.sscost]"
   if = { limit = { resource_income_compare = { resource = alloys value < 0 } } log = "SS29|[GetDate]|negative" }
   every_situation = {
    limit = { is_situation_type = situation_alloys_deficit }
    export_trigger_value_to_variable = { trigger = situation_progress variable = ssprog }
    log = "SS29|[GetDate]|progress|[This.ssprog]"
    if = { limit = { current_situation_approach = deficit_approach_invest_in_alloys_production } log = "SS29|[GetDate]|invest" }
    if = { limit = { current_stage = deficit_first } log = "SS29|[GetDate]|first" }
   }'''))
  e.append(event(3,'''every_situation = {
    limit = { is_situation_type = situation_alloys_deficit }
    set_situation_approach = deficit_approach_invest_in_alloys_production
    log = "SS29|[GetDate]|select"
   }'''))
  e.append(event(4,'''remove_modifier = sst29_burden log = "SS29|[GetDate]|recover"'''))
  e.append(event(5,'''add_resource = { alloys = 500 } log = "SS29|[GetDate]|restock"'''))
  (mod/'events/ssprobe.txt').write_text('\n'.join(e),'utf8')
  c=profile/'commands_at_date.txt'
  lines=c.read_text('utf8').splitlines()
  def add(t,n):lines.append(f'{p.date(t)} = "event ssprobe.{n}"')
  add(2,2);add(4,1)
  for t in [6,31,32,36,39,48,62,65,70,82,*range(95,598,30)]:add(t,2)
  if branch=='liquid':add(5,5)
  if branch not in ('none','liquid'):
   add(34,3)
   add(64,3)
  if branch in ('net','none'):add(67,4)
  if branch=='stock':add(67,5)
  if branch=='float':add(67,5);add(156,4)
  c.write_text('\n'.join(sorted(lines,key=lambda x:x[:10]))+'\n','utf8')
  launch(node,game,exe,build,profile,plan,branch,key,seed)

def launch(node,game,exe,build,profile,plan,branch,key,seed):
  """Called with a dedicated node lease, after preparing a new profile."""
  tag=profile.name
  flags=p.arguments(plan)
  journal=r.Journal(profile,plan)
  marker=game/'userdir.txt'
  dest=profile.as_posix().encode('ascii')
  r.write(profile/'probe29.json',dict(branch=branch,source=key,build=build))
  with marker.open('xb') as f:f.write(dest)
  proc=None
  try:
   proc=r._start(exe,flags)
   r.write(profile/'child.json',dict(pid=proc.pid,launch=r.utc()))
   journal.wait(proc,boot=160,idle=100,total=240)
  finally:
   if proc is not None:r._stop(proc)
   if r.local(marker).read_bytes()!=dest:raise RuntimeError('marker')
   marker.unlink()
  if r.digest(seed)!=key or not journal.done:raise RuntimeError('Incomplete or changed baseline')
  print(tag,journal.done,flush=True)
  for f in ('game','error'):
   lines=(profile/f'logs/{f}.log').read_text('utf8',errors='replace').splitlines()
   print('\n'.join(x.split('SS29|')[-1] for x in lines if 'SS29|' in x or 'ssprobe' in x or 'sst29' in x)[:1900],flush=True)
if __name__=='__main__':
 cli=argparse.ArgumentParser()
 cli.add_argument('node',type=Path)
 for name in ('key','tag','branch'):cli.add_argument(name)
 go(**vars(cli.parse_args()))
