"""Optional full vanilla tech observer for a private 4.6.2 single-player lab.

technology_files(tag, game) returns observer-relative files and an archive
spec. Place technology_effect(tag) at start, annual and final checkpoints.
Only a technology-increased action is hooked. An increase can be a grant or
a repeat. It is neither proof of research spending nor proof of a draw.

The roster is sorted by vanilla definition ID, not UI name. This deliberately
keeps special, starting and zero-weight entries. No localization, game file,
player name, save contents or private directory is included in the archive.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from .progress import ProgressError, _HEADER, _date
else:
    from progress import ProgressError, _HEADER, _date


class TechnologyError(ValueError):
    pass


_GATE = ('is_multiplayer = no is_ironman = no is_country_type = default '
         'has_country_flag = sstlab_observed')
_AREAS = ('physics','engineering','society')
_STATUS = {'researched':'has_technology','offered':'has_tech_option',
           'researching':'is_researching_technology','eligible':'can_research_technology'}
_FLAGS = {'bio_ships':'country_uses_bio_ships = yes','standard_sizes':'uses_standard_ship_sizes = yes',
          'researching_any':'is_researching_any_technology = yes','at_war':'is_at_war = yes',
          'gestalt':'is_gestalt = yes','machine_empire':'is_machine_empire = yes',
          'supremacy':'has_tradition = tr_supremacy_adopt'}
_FLAGS.update({f'{a}_tier_{t}':f'can_research_tier = {{ area = {a} tier = {t} }}'
               for a in _AREAS for t in range(1,6)})
_WIDTH = 10
_EVENT = 'events/sstlab_technology.txt'
_BITS = ('area','bio_area','tier','base_cost','levels','cost_per_level','start')
_ID = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,95}')


def _check(condition,reason):
    if not condition:
        raise TechnologyError(reason)


def _marker(tag):
    _check(isinstance(tag,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',tag),
           'Invalid technology tag')
    return 'SST_TECH|1|'+tag+'|'


def _counters():
    # Precision gates travel through the same script_value and localization
    # path as the metrics. Send rounded integer milli values, not floats.
    out={'cal_pos':'add = 1.125','cal_neg':'add = -0.125'}
    out.update({k:'add = trigger:'+k for k in
                ('days_passed','num_researched_techs','num_repeatable_techs','empire_size')})
    out['tech_costs_scale_milli']=('complex_trigger_modifier = { trigger = check_galaxy_setup_value '
                                   'parameters = { setting = tech_costs_scale } mode = add }')
    for a in _AREAS:
        out['options_'+a]=('complex_trigger_modifier = { trigger = count_tech_options '
                           'parameters = { area = '+a+' } mode = add }')
        out[a+'_research_milli']=('complex_trigger_modifier = { trigger = resource_income_compare '
                                  'parameters = { resource = '+a+'_research } mode = add }')
    for k in ('all_technology_research_speed','empire_size_penalty_mult',
              *('country_'+a+'_tech_research_speed' for a in _AREAS),
              *(a+'_tech_cost_mult' for a in _AREAS)):
        out[k+'_milli']='add = modifier:'+k
    for k in list(out):
        if k.endswith('_milli') or k.startswith('cal_'):
            out[k]+=' mult = 1000'
        out[k]+=' round = yes'
    return out


_COUNTERS = _counters()


def _digest(spec):
    raw=json.dumps({k:v for k,v in spec.items() if k not in ('digest','overhead')},
                   sort_keys=True,separators=(',',':'),ensure_ascii=True)
    return sha256(raw.encode('ascii')).hexdigest()


def _validate(spec,tag):
    _marker(tag)
    _check(isinstance(spec,dict) and spec.get('version')==1 and spec.get('game_version')=='4.6.2'
           and spec.get('tag')==tag and spec.get('width')==_WIDTH
           and spec.get('columns')==list(_BITS) and spec.get('channels')==list(_STATUS)
           and spec.get('counters')==list(_COUNTERS) and spec.get('flags')==list(_FLAGS),
           'Unexpected technology schema')
    keys=spec.get('roster')
    rows=spec.get('metadata')
    _check(isinstance(keys,list) and 0<len(keys)<=2048 and
           all(isinstance(x,str) and _ID.fullmatch(x) and x!='other' for x in keys)
           and keys==sorted(set(keys)) and isinstance(rows,list) and len(rows)==len(keys),
           'Invalid technology roster')
    for row in rows:
        _check(isinstance(row,list) and len(row)==len(_BITS) and row[0] in _AREAS and row[1] in _AREAS
               and type(row[2]) is int and row[2] in range(6)
               and (row[3] is None or type(row[3]) is int and row[3]>=0)
               and type(row[4]) is int and (row[4]==-1 or row[4]>0)
               and type(row[5]) is int and row[5]>=0 and type(row[6]) is bool,
               'Bad technology cost metadata')
    _check(spec.get('digest')==_digest(spec),'Technology roster changed')
    return keys


def _fingerprint(spec):
    # Two literal unsigned integers, not evaluated through game fixed point.
    h=spec['digest']
    return str(int(h[:8],16))+'|'+str(int(h[8:16],16))


def _loc(i):
    return 'GetSsttc'+''.join(chr(97+(i//k)%26) for k in (676,26,1))


def _chunks(items,n):
    return [(i,items[i:i+n]) for i in range(0,len(items),n)]


def _spec(tag,table):
    keys=sorted(table)
    rows=[[t.area,t.bio_area,t.tier,t.cost,t.levels,t.step,t.start]
          for t in (table[k] for k in keys)]
    summary=dict(count=len(rows),start=sum(r[6] for r in rows),repeatable=sum(r[4]!=1 for r in rows),
                 unknown_cost=sum(r[3] is None for r in rows),area_swaps=sum(r[0]!=r[1] for r in rows),
                 by_area={a:dict(count=sum(r[0]==a for r in rows),
                                 known_base_sum=sum(r[3] or 0 for r in rows if r[0]==a))
                          for a in _AREAS})
    result=dict(version=1,game_version='4.6.2',tag=tag,roster=keys,metadata=rows,
                columns=list(_BITS),width=_WIDTH,channels=list(_STATUS),
                flags=list(_FLAGS),counters=list(_COUNTERS),summary=summary)
    result['digest']=_digest(result)
    _validate(result,tag)
    return result


def _generate(tag,table):
    prefix=_marker(tag)
    spec=_spec(tag,table)
    keys=spec['roster']
    script=[]
    loc=[]
    def number(body):
        i=len(loc)
        key='ssttc_value_'+str(i)
        script.append(key+' = { '+body+' }')
        loc.append('defined_text = { name = '+_loc(i)+' value = value:'+key+' }')
        return '[This.'+_loc(i)+']'
    def mask(tests):
        chunks=['base = '+str(1<<len(tests))]
        chunks.extend('modifier = { '+test+' add = '+str(1<<j)+' }' for j,test in enumerate(tests))
        return number('\n    '.join(chunks))
    def log(data):
        return 'log = "'+prefix+data+'"'
    lines=[log('BEGIN|[GetDate]|'+_fingerprint(spec))]
    for start,names in _chunks(keys,_WIDTH):
        values=[mask([trigger+' = '+name for name in names]) for trigger in _STATUS.values()]
        lines.append(log('M|'+str(start)+'|'+'|'.join(values)))
    for start,checks in _chunks(list(_FLAGS.values()),_WIDTH):
        lines.append(log('F|'+str(start)+'|'+mask(checks)))
    for start,checks in _chunks(list(_COUNTERS.values()),4):
        lines.append(log('N|'+str(start)+'|'+'|'.join(number('base = 0 '+v) for v in checks)))
    lines.append(log('END|[GetDate]'))
    # Direct else_if chain, no scripted-effect recursion or state writes.
    actions=[]
    for key in keys:
        actions.append(('else_if' if actions else 'if')+
            ' = { limit = { last_increased_tech = '+key+' }\n            '+log('UP|[GetDate]|'+key)+'\n        }')
    actions.append('else = { '+log('UP|[GetDate]|other')+' }')
    def event(n,body):
        return ('country_event = {\n    id = ssttech.'+str(n)+'\n    is_triggered_only = yes\n'
                '    hide_window = yes\n    trigger = { '+_GATE+' }\n'
                '    immediate = {\n        '+'\n        '.join(body)+'\n    }\n}')
    files={'common/script_values/sstlab_technology.txt':'\n'.join(script)+'\n',
           'common/scripted_loc/sstlab_technology.txt':'\n'.join(loc)+'\n',
           'common/on_actions/sstlab_technology.txt':'on_tech_increased = { events = { ssttech.2 } }\n',
           _EVENT:'namespace = ssttech\n\n'+event(1,lines)+'\n\n'+event(2,actions)+'\n'}
    max_log=max(map(len,re.findall(r'log = "([^"]+)"',files[_EVENT])))
    _check(max_log<=240,'Technology log payload too long')
    spec['overhead']=dict(bytes=sum(len(v.encode('utf8')) for v in files.values()),
        checkpoint_lines=len(lines),script_values=len(script),tech_checks=4*len(keys),
        flag_checks=len(_FLAGS),counters=len(_COUNTERS),max_payload_template=max_log,
        increase_checks_max=len(keys),increase_lines=1)
    return files,spec


def technology_files(tag,game):
    """Archive this exact spec with the private plan. No file writes here."""
    _marker(tag)
    from research.tech_race14 import Catalog
    game=Path(game).resolve(strict=True)
    settings=game/'launcher-settings.json'
    _check(settings.is_file() and not settings.is_symlink() and
           json.loads(settings.read_text(encoding='utf-8-sig')).get('rawVersion')=='v4.6.2',
           'Unsupported installation for technology observer')
    for name in ('technology','scripted_variables','defines'):
        directory=game/'common'/name
        _check(directory.resolve(strict=True)==directory and
               all(p.resolve()==p for p in directory.rglob('*.txt')),'Linked technology source')
    return _generate(tag,Catalog(game).rows)


def technology_effect(tag):
    """Insert only at chosen annual boundaries, never inside a monthly hook."""
    _marker(tag)
    return 'if = { limit = { '+_GATE+' } country_event = { id = ssttech.1 } }'


def _integer(text):
    _check(re.fullmatch(r'[+-]?[0-9]{1,12}(?:\.0{1,10})?',text),'Invalid technology integer')
    return int(text.split('.')[0])


def _unpack(text,names):
    mask=_integer(text)
    _check(mask>>len(names)==1,'Bad technology sentinel')
    return [key for i,key in enumerate(names) if mask&(1<<i)]


def _report(tag,date,spec,groups,flags,counts,events):
    _check(counts.pop('cal_pos')==1125 and counts.pop('cal_neg')==-125,
           'Technology number calibration failed')
    _check(all(v>=0 for k,v in counts.items() if not k.endswith('_milli')),
           'Negative technology count')
    tiers={a:[t for t in range(1,6) if f'{a}_tier_{t}' in flags] for a in _AREAS}
    keys=spec['roster']
    bio='bio_ships' in flags
    owned=set(groups['researched'])
    offered=set(groups['offered'])
    total=0
    starting=repeatable=0
    gaps=[]
    hand=Counter()
    for key,row in zip(keys,spec['metadata']):
        if key in owned:
            starting+=int(row[6])
            repeatable+=int(row[4]!=1)
            if row[3] is None:
                gaps.append(key)
            else:
                total+=row[3]
        if key in offered:
            hand[row[int(bio)]]+=1
    warnings=[]
    diff=counts['num_researched_techs']-len(owned)
    if diff:
        warnings.append('native_count_differs_from_distinct_researched_ids')
    if 'researching_any' in flags and not groups['researching']:
        warnings.append('active_research_not_identified')
    if any(e['subject']=='other' for e in events):
        warnings.append('unrecognized_technology_increase')
    if counts['tech_costs_scale_milli']<=0:
        warnings.append('check_galaxy_cost_scale')
    for a in _AREAS:
        if hand[a]!=counts['options_'+a]:
            warnings.append('option_count_difference:'+a)
    return dict(tag=tag,date=date,watched=list(keys),flags=flags,tiers=tiers,values=counts,
                traditions=['tr_supremacy_adopt'] if 'supremacy' in flags else [],
                researching_any='researching_any' in flags,tech_fraction=None,events=events,
                event_counts=dict(Counter(e['kind'] for e in events)),warnings=warnings,
                native_minus_distinct=diff,distinct_base_cost=total,missing_cost_ids=gaps,
                distinct_start_ids=starting,distinct_nonstart_ids=len(owned)-starting,
                distinct_repeatable_ids=repeatable,
                observed_options={a:hand[a] for a in _AREAS},roster_digest=spec['digest'],
                **groups)


def parse_technology(text,tag,spec,*,allow_partial=False):
    """Return discrete checkpoints usable by race_report(snapshot=record).

    'eligible' is only potential. Only has_tech_option populates 'offered'.
    'events' are increases observed since the previous checkpoint. Increases
    beyond the last checkpoint are kept separately, never credited backwards.
    By default missing masks are errors. Only the explicit audit mode may
    quarantine an interior checkpoint with one missing interior mask and
    exact native source addresses. Never pass that row to race_report.
    A count discrepancy is evidence to investigate,
    not permission to invent IDs, levels, hand timing or a completion rate.
    """
    _check(isinstance(text,str),'Expected decoded technology log')
    keys=_validate(spec,tag)
    prefix=_marker(tag)
    order=[('M',i,names) for i,names in _chunks(keys,_WIDTH)]
    order.extend(('F',i,part) for i,part in _chunks(list(_FLAGS),_WIDTH))
    order.extend(('N',i,part) for i,part in _chunks(list(_COUNTERS),4))
    # The v1 event writes BEGIN on line 9, then one line per channel.
    def sourced(n):
        return bool(match[1] and header.strip().endswith(f'file: {_EVENT} line: {n}.'))
    series=[]
    pending=[]
    current=last=None
    for line in text.lstrip('\ufeff').splitlines():
        if 'SST_TECH|' not in line:
            continue
        header,sep,raw=line.partition(prefix)
        _check(sep and len(header)<=700 and len(raw)<=256 and line.count('SST_TECH|')==1,
               'Mixed or malformed technology telemetry')
        match=_HEADER.fullmatch(header.strip())
        _check(match,'Invalid technology header')
        kind,*data=raw.strip().split('|')
        try:
            if kind in ('BEGIN','UP'):
                _check(current is None and data,'Interrupted technology frame')
                stamp=_date(data[0])
                _check(not last or stamp>=last,'Reversed technology date')
                last=stamp
            else:
                _check(current is not None,'Technology frame missing')
                stamp=current
            _check(not match[1] or _date(match[1])==stamp,'Mismatched technology date')
            if kind=='END':
                _check(len(data)==1 and _date(data[0])==current and idx==len(order),
                       'Incomplete technology frame')
                record=_report(tag,current,spec,groups,flags,counts,pending)
                if gap is None:
                    record['complete']=True
                else:
                    _check(addresses_ok and sourced(idx+10),'Misaligned partial technology frame')
                    offset,missing=gap
                    record['watched']=[name for name in keys if name not in missing]
                    record=dict(date=current,complete=False,missing_mask_offset=offset,
                                missing_ids=missing,partial_observations=record,
                                warnings=['technology_checkpoint_quarantined'])
                series.append(record)
                pending=[]
                current=None
                continue
        except ProgressError as e:
            raise TechnologyError('Invalid technology date') from e
        if kind=='UP':
            _check(len(data)==2 and (data[1]=='other' or data[1] in keys),'Unknown increased technology')
            pending.append(dict(date=stamp,kind='tech_increased',subject=data[1]))
        elif kind=='BEGIN':
            _check(len(data)==3 and '|'.join(data[1:])==_fingerprint(spec)
                   and (not series or series[-1]['date']<stamp),'Duplicate or wrong technology frame')
            current,idx=stamp,0
            gap=None
            addresses_ok=sourced(9)
            groups,flags,counts={k:[] for k in _STATUS},[],{}
        else:
            _check(kind in ('M','F','N') and idx<len(order) and data,'Unknown technology field')
            code,offset,names=order[idx]
            if (allow_partial and series and series[-1]['complete'] and gap is None and idx>0
                    and kind==code=='M' and data[0]==str(offset+_WIDTH)
                    and order[idx+1][0]=='M'):
                gap=(offset,names)
                idx+=1
                code,offset,names=order[idx]
            _check(kind==code and data[0]==str(offset),'Unexpected technology channel')
            addresses_ok=addresses_ok and sourced(idx+10)
            nums=data[1:]
            if kind=='M':
                _check(len(nums)==len(_STATUS),'Incomplete technology masks')
                for group,bits in zip(_STATUS,nums):
                    groups[group].extend(_unpack(bits,names))
            elif kind=='F':
                _check(len(nums)==1,'Invalid technology flags')
                flags.extend(_unpack(nums[0],names))
            else:
                _check(len(nums)==len(names),'Incomplete technology counters')
                counts.update(zip(names,map(_integer,nums)))
            idx+=1
    _check(current is None,'Truncated technology frame')
    _check(not series or series[-1]['complete'],'Final technology checkpoint incomplete')
    if pending:
        _check(series,'Increases without a technology checkpoint')
        series[-1]['after_checkpoint']=pending
        series[-1]['warnings'].append('increases_after_last_checkpoint')
    return series
