"""Private, reproducible interventions on the dedicated local lab node only."""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re

from . import program, runner
from .deficit29 import launch
from research.atlas40 import sources


def marker(name,*values):
    return ' log = "SSX42|[GetDate]|'+'|'.join((name,*map(str,values)))+'" '


def check(name,condition):
    return (' if = { limit = { '+condition+' } '+marker(name,1)+' } '
            'else = { '+marker(name,0)+' } ')


def country(number,body):
    return f"""country_event = {{
 id = ssprobe.{number} is_triggered_only = yes hide_window = yes
 trigger = {{ is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed }}
 immediate = {{ {body} }}
}}"""


@dataclass
class Study:
    months:int
    schedule:dict=field(default_factory=dict)
    events:list=field(default_factory=lambda:['namespace = ssprobe'])
    files:dict=field(default_factory=dict)
    values:dict=field(default_factory=dict)
    mods:dict=field(default_factory=dict)
    extra_loc:list=field(default_factory=list)

    def at(self,days,body):
        number=1000+len(self.events)
        for d in [days] if isinstance(days,int) else days:
            if not 2<=d<30*self.months or d in self.schedule:
                raise ValueError(f'bad schedule day {d}')
            self.schedule[d]=number
        self.events.append(country(number,marker('command',number)+'\n'+body+'\n'+marker('done',number)))

    def value(self,name,body):
        if self.values.setdefault(name,body)!=body:
            raise ValueError('duplicate value '+name)
        return '[This.GetSsx'+name+']'

    def metric(self,resource,field='net'):
        key=dict(net='resource_income_compare',stock='resource_stockpile_compare',
                 jobs='num_assigned_jobs')[field]
        arg='job' if field=='jobs' else 'resource'
        body=f'base = 0 complex_trigger_modifier = {{ trigger = {key} parameters = {{ {arg} = {resource} }} mode = add }}'
        return self.value(field+resource,body)

    def material(self):
        entries=dict(self.files)
        entries['events/ssprobe.txt']='\n'.join(self.events)
        if self.values:
            entries['common/script_values/ssx.txt']='\n'.join(
                'ssx_'+name+' = { '+body+' }' for name,body in self.values.items())
            entries['common/scripted_loc/ssx.txt']='\n'.join(
                'defined_text = { name = GetSsx'+name+' value = value:ssx_'+name+' }' for name in self.values)
        if self.mods:
            entries['common/static_modifiers/ssx.txt']='\n'.join(
                'ssx_'+k+' = { '+v+' }' for k,v in self.mods.items())
        if self.mods or self.extra_loc:
            entries['localisation/english/ssx_l_english.yml']='\ufeffl_english:\n'+'\n'.join(
                [f' ssx_{k}:0 "Lab {k}"' for k in self.mods]+self.extra_loc)
        return {k:(v+'\n').encode() for k,v in entries.items()}


def make(case):
    from . import domains42
    return domains42.make(case)


def fingerprints(files):
    return {k:sha256(v).hexdigest() for k,v in files.items()}


def manifest(game):
    h=sha256()
    for p,_ in sources(game):
        h.update((p.relative_to(game).as_posix()+'\0'+runner.digest(p)+'\n').encode())
    return h.hexdigest()


def parse(log,schedule):
    rows=[]
    for line in log.splitlines():
        if 'SSX42|' not in line:
            continue
        stamp,kind,*parts=line.split('SSX42|',1)[1].split('|')
        day=program.day(stamp)
        tick=re.search(r'\[(\d{4})\.(\d{1,2})\.(\d{1,2})\] Log effect,',line)
        if tick and list(map(int,tick.groups()))!=list(map(int,stamp.split('.'))):
            raise ValueError('effect timestamp disagrees with localization')
        if not parts or not all(parts):
            raise ValueError('blank measurement')
        if kind in ('command','done') and len(parts)!=1:
            raise ValueError('unexpected command fields')
        rows.append((day,kind,*parts))
    commands=[(day,k,int(n)) for day,k,n,*_ in rows if k in ('command','done')]
    if commands!=[(d,k,j) for d,j in sorted(schedule.items()) for k in ('command','done')]:
        raise ValueError('unexpected command order or missing interval')
    if not commands or any(b[0]<a[0] for a,b in zip(rows,rows[1:])):
        raise ValueError('missing or reversed dates')
    return [r for r in rows if r[1] not in ('command','done')]


def read(profile):
    meta=json.loads((profile/'study.json').read_bytes())
    plan=make(meta['case'])
    files=plan.material()
    run=json.loads((profile/'probe29.json').read_bytes())
    source=json.loads((profile/'plan.json').read_bytes())
    expected=dict(baseline=meta['seed'],months=plan.months,replicate=0,controller='passive',random='saved')
    if (source['params']!=expected or source['run_id']!=profile.name or source['start']!=0 or
            source['stop']!=30*plan.months or source['template']!='steady'):
        raise ValueError('mismatched plan')
    if any(run[k]!=meta[v] for k,v in [('source','seed'),('build','build'),('branch','case')]):
        raise ValueError('wrong run')
    if fingerprints(files)!=meta['files'] or sorted(map(tuple,meta['days']))!=sorted(plan.schedule.items()):
        raise ValueError('plan definition changed')
    mod=profile/'mod/stellar_steward_observer'
    for k,v in files.items():
        if (mod/k).read_bytes()!=v:
            raise ValueError('changed source: '+k)
    if runner.digest(profile/'commands_at_date.txt')!=meta['commands']:
        raise ValueError('changed schedule')
    log=profile/'logs/game.log'
    errors=(profile/'logs/error.log').read_text('utf8',errors='replace').splitlines()
    related=[s for s in errors if not background(s)]
    text=log.read_text('utf8',errors='replace')
    endings=[s.partition('SSTLAB|')[2].strip() for s in text.splitlines() if 'SSTLAB|' in s and '|END|' in s]
    if endings!=[f'1|{profile.name}|END|{program.date(source["stop"])}']:
        raise ValueError('incomplete game journal')
    rows=parse(text,plan.schedule)
    return dict(meta=meta,rows=rows,errors=related,other_errors=len(errors)-len(related),
                log=runner.digest(log))


def background(line):
    # Also present in the untreated control. Preserve counts in the receipt.
    if re.search('ssprobe|ssx|ss42',line,re.I):
        return False
    return bool(re.search(
        r'\[dlc.cpp:(?:1847|346)\]: (?:Could not find files for mod: .*?281990[\\/]\d+|'
        r'Invalid supported_version in  file:  line: 7)$|'
        r'\[eventtarget.cpp:4139\]: Undefined event target: shroud_country, location:  '
        r'file: events/nemesis_crisis_endgame.txt line: 1045$',line))


def run(node,seed,tag,case):
    if not re.fullmatch('[a-f0-9]{64}',seed) or not re.fullmatch('env4[2-9][a-z0-9]{1,20}',tag):
        raise ValueError('expected prepared lab seed and fresh profile name')
    study=make(case)
    node,game,exe,build=runner.installed(node.resolve())
    with runner._exclusive(node):
        runner._ensure_idle()
        baseline=runner.local(node/'seeds'/(seed+'.sav'))
        profile=node/'profiles'/tag
        if profile.exists() or runner.digest(baseline)!=seed:
            raise ValueError('changed baseline or existing profile')
        params=dict(baseline=seed,months=study.months,replicate=0,controller='passive',random='saved')
        plan=program.prepare(profile,baseline,tag,'steady',params,game=game)
        files=study.material()
        for k,v in files.items():
            dest=profile/'mod/stellar_steward_observer'/k
            dest.parent.mkdir(exist_ok=True,parents=True)
            with dest.open('xb') as fp:
                fp.write(v)
        commands=profile/'commands_at_date.txt'
        lines=commands.read_text('utf8').splitlines()
        lines.extend(f'{program.date(d)} = "event ssprobe.{n}"' for d,n in study.schedule.items())
        commands.write_text('\n'.join(sorted(lines,key=lambda x:x[:10]))+'\n','utf8')
        meta=dict(seed=seed,case=case,build=build,manifest=manifest(game),days=sorted(study.schedule.items()),
                  files=fingerprints(files),commands=runner.digest(commands))
        runner.write(profile/'study.json',meta)
        launch(node,game,exe,build,profile,plan,case,seed,baseline)
        result=read(profile)
        print('records',len(result['rows']),'related errors',len(result['errors']),result['log'])
        if result['errors']:
            raise ValueError('review probe errors before use')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('node',type=Path)
    p.add_argument('seed')
    p.add_argument('tag')
    p.add_argument('case')
    run(**vars(p.parse_args()))
