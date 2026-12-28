"""Private game telemetry. New ship orders are movement/AI events, not invoices."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import zipfile

from .panel17 import entries


def hooks(tag,rows,*,legacy=False):
    events=['namespace = ssttrace']
    actions=[]
    for i,(hook,scope,kind) in enumerate((
        ('on_pop_group_resettled','pop_group','move'),
        ('on_claim_system','country','claim'),
        ('on_policy_changed','country','policy'),
        ('on_ship_built','ship','delivery')),1):
        clauses=[]
        for key in entries(tag,rows):
            fields='|'.join('[This.scriptval__sstobs_stock_'+r+']'
                            for r in ('energy','unity','alloys','influence'))
            # 4.6.2 emits an unknown-property warning and an empty field for
            # this legacy localization. Preserve historical sources for audit.
            amount=('|[Root.local_pop_amount]' if legacy else '|') if kind=='move' else ''
            clauses.append(f'''if = {{
                limit = {{ has_country_flag = sstpanel_{key} }}
                log = "SSTTRACE|{key}|[GetDate]|{kind}|{fields}{amount}"
            }}''')
        body='\n'.join(clauses)
        if scope!='country':
            body='if = { limit = { exists = owner } owner = { '+body+' } }'
        events.append(f'''{scope}_event = {{
            id = ssttrace.{i}
            hide_window = yes
            is_triggered_only = yes
            immediate = {{ {body} }}
        }}''')
        actions.append(f'{hook} = {{ events = {{ ssttrace.{i} }} }}')
    return {'events/sst_trace19.txt':'\n'.join(events),
            'common/on_actions/sst_trace19.txt':'\n'.join(actions)}


def _shortage(resource):
    return ('AND = { resource_income_compare = { resource = '+resource+' value < 0 } '
            'check_variable_arithmetic = { which = value:sst19_buffer_'+resource+' value < 0 } }')


def _mode(key,name,industrial=False,mobilize=False):
    focus='industry' if industrial else 'balanced'
    verb=lambda enabled:'set_country_flag' if enabled else 'remove_country_flag'
    return f'''{verb(industrial)} = sst19_industry
        {verb(mobilize)} = sst19_war
        log = "SSTWAR19|{key}|[GetDate]|{focus}|{name}"'''


def _monthly(key,decision):
    from .staff19 import effect
    from .economy18 import POLICIES
    bias=decision['target']==POLICIES[decision['policy']]
    # Retain at least six months of deficit cover before mobilizing.
    danger=' '.join(_shortage(r) for r in ('minerals','energy'))
    return f'''if = {{
        limit = {{ OR = {{
            {danger}
            AND = {{ country_uses_consumer_goods = yes {_shortage("consumer_goods")} }}
            AND = {{ country_uses_food = yes {_shortage("food")} }}
        }} }}
        {_mode(key,"shortage")}
    }} else_if = {{
        limit = {{ is_at_war = yes }}
        {_mode(key,"war",True,True)}
    }} else_if = {{
        limit = {{ country_uses_consumer_goods = yes
            resource_income_compare = {{ resource = consumer_goods value < 0 }} }}
        {_mode(key,"civilian")}
    }} else_if = {{
        limit = {{ OR = {{
            resource_stockpile_compare = {{ resource = alloys value < 100 }}
            resource_income_compare = {{ resource = alloys value <= 0 }}
        }} }}
        {_mode(key,"reserve",True)}
    }} else_if = {{
        limit = {{ years_passed >= 5 used_naval_capacity_percent < 0.60 }}
        {_mode(key,"mobilize",True,True)}
    }} else = {{
        {_mode(key,"opening",bias)}
    }}
    {effect(key,'industry')}
    {effect(key,'balanced')}'''


def campaign_files(game,decisions,months=120):
    """Return isolated observer files and the post-opening country initializer."""
    from . import staff19
    from work.ai_native14 import _sources,_budget,FLAG
    entries_,_,_=_sources(game/'common')
    budget=_budget(entries_)
    if budget.count('has_country_flag = '+FLAG)!=4:
        raise ValueError('Unknown AI budget gates')
    budget=budget.replace('has_country_flag = '+FLAG,
                          'has_country_flag = sst19_war has_country_flag = sst19_managed')
    files=staff19.automation_files()
    if months==240:
        from . import invest25
        files.update(invest25.files(game))
    files['common/ai_budget/zz_sst19_budget.txt']=budget
    values=[]
    for r in ('minerals','energy','food','consumer_goods'):
        values.append(f'''sst19_buffer_{r} = {{
            base = 0
            complex_trigger_modifier = {{ trigger = resource_income_compare parameters = {{ resource = {r} }} mode = add }}
            mult = 6
            complex_trigger_modifier = {{ trigger = resource_stockpile_compare parameters = {{ resource = {r} }} mode = add }}
        }}''')
    files['common/script_values/sst19_buffers.txt']='\n'.join(values)
    startup=[]
    events=['namespace = sstmanage']
    pulse=[]
    for i,(key,decision) in enumerate(decisions.items(),1):
        event='sstmanage.'+str(i)
        gate='is_multiplayer = no is_ironman = no is_country_type = default has_country_flag = sstpanel_'+key
        startup.append(f'''every_country = {{
            limit = {{ {gate} }}
            set_country_flag = sst19_managed
            country_event = {{ id = {event} }}
        }}''')
        investment=('\n                '+invest25.pulse(key)) if months==240 else ''
        events.append(f'''country_event = {{
            id = {event}
            is_triggered_only = yes
            hide_window = yes
            trigger = {{ {gate} has_country_flag = sst19_managed days_passed < {months*30} }}
            immediate = {{
                {_monthly(key,decision)}{investment}
            }}
        }}''')
        pulse.append(event)
    files['events/sst_manage19.txt']='\n'.join(events)
    files['common/on_actions/zz_sst_manage19.txt']=(
        'on_monthly_pulse_country = { events = { '+' '.join(pulse)+' } }')
    return files,'\n'.join(startup)


def _require(ok,label):
    if not ok:
        raise ValueError('Invalid campaign: '+label)


def _number(token):
    n=float(token)
    _require(math.isfinite(n),'non-finite trace')
    return n


def summarize(text,plan):
    """Count actual hooks and paired rechecks, never infer orders from budget intent."""
    from . import economy18, program, staff19
    _require(plan['template']=='campaign','wrong experiment')
    roster=entries(plan['run_id'],plan['panel'])
    choices=plan.get('decisions',{})
    managed=plan['params']['controller'] in ('rule18','gpu18')
    _require(set(choices)==(set(roster) if managed else set()),'decision scope')
    stop=plan['params'].get('months',120)*30
    calendar=[program.date(t) for t in range(0,stop,30)]
    timeline={k:{} for k in choices}
    modes={k:Counter() for k in roster}
    events={k:Counter() for k in roster}
    for line in text.splitlines():
        if 'SSTTRACE|' in line:
            _require(line.count('SSTTRACE|')==1,'trace collision')
            key,stamp,kind,*fields=line.split('SSTTRACE|',1)[1].strip().split('|')
            _require(key in roster and 0<=program.day(stamp)<=stop+1,'trace owner/date')
            _require(kind in ('move','delivery','claim','policy')
                     and len(fields)==4+int(kind=='move'),'trace columns')
            for item in fields[:4]:_number(item)
            events[key][kind]+=1
            if kind=='move':
                if fields[4]:
                    events[key]['reported_group_size_sum']+=_number(fields[4])
                else:
                    events[key]['missing_group_sizes']+=1
        if 'SSTWAR19|' in line:
            _require(line.count('SSTWAR19|')==1,'mode collision')
            key,stamp,focus,mode=line.split('SSTWAR19|',1)[1].strip().split('|')
            _require(key in choices and stamp not in timeline[key],'mode scope or date')
            decision=choices[key]
            industry=mode in ('war','reserve','mobilize') or (
                mode=='opening' and decision['target']==economy18.POLICIES[decision['policy']])
            _require(mode in ('war','reserve','mobilize','shortage','civilian','opening')
                     and focus==('industry' if industry else 'balanced'),'unknown mode or focus')
            timeline[key][stamp]=focus
            modes[key][mode]+=1
    _require(all(list(schedule)==calendar for schedule in timeline.values()),'incomplete monthly decisions')
    staff=staff19.summarize(text,timeline)
    investments={}
    if stop==7200:
        from .invest25 import receipts
        investments=receipts(text,timeline)
    else:
        _require('SSTINV25|' not in text,'unexpected investment')
    stats={}
    for key,row in roster.items():
        modes_here=modes[key]
        actions=events[key]
        focuses=list(timeline.get(key,{}).values())
        stats[row['country_id']]=dict(
            **{name:actions[name] for name in ('move','claim','policy','delivery','missing_group_sizes')},
            reported_group_size_sum=None if actions['missing_group_sizes'] else actions['reported_group_size_sum'],
            **{name+'_months':modes_here[name] for name in (
                'war','mobilize','reserve','civilian','opening','shortage')},
            industry_months=focuses.count('industry'),balanced_months=focuses.count('balanced'),
            focus_switches=sum(a!=b for a,b in zip(focuses,focuses[1:])),
            budget_flag_months=modes_here['war']+modes_here['mobilize'],
            **staff.get(key,dict(pulses=0,reevaluations=0,changed=0,free_jobs_delta=0,idle_delta=0)))
    for key,months in investments.items():
        stats[roster[key]['country_id']]['recommendations']=dict(Counter(r[0] for r in months.values()))
    return stats


def _verify_flags(body,key,managed,focus,budget):
    from .order_save16 import _block
    flags=set(re.findall(r'^\t{3}([a-zA-Z0-9_]+)=',_block(body,'flags',2),re.M))
    _require({f for f in flags if f.startswith('sstpanel_')}=={'sstpanel_'+key},
             'wrong panel in terminal country')
    for name,value in [('managed',managed),('industry',focus=='industry'),('war',budget)]:
        _require(('sst19_'+name in flags)==value,'terminal country flag '+name)


def check_campaign(path,plan,text,source,game):
    """Check loaded scripts against the same budget sources and panel identity."""
    from . import runner
    folder=path/'mod/stellar_steward_observer'
    expected=hooks(plan['run_id'],plan['panel'],legacy='move_trace_version' not in plan)
    if plan['params']['controller']!='native':
        _require(plan.get('management')==1,'unversioned executor')
        from .program import _sprint_sources
        managed,initializer=campaign_files(_sprint_sources(game),plan['decisions'],plan['params']['months'])
        if plan.get('action_mirror')==1:
            from .invest25 import mirror,readings
            name='events/sst_manage19.txt'
            managed[name]=mirror(managed[name])
            text=readings(text,plan)
        _require(initializer in source,'wrong managed country initializer')
        expected.update(managed)
    else:
        _require('management' not in plan and 'sst19_managed' not in source and
                 not (folder/'events/sst_manage19.txt').exists(),'intervention in control')
    for name,body in expected.items():
        _require(runner.local(folder/name).read_text('utf8')==body.rstrip()+'\n','changed '+name)
    errors=runner.local(path/'logs/error.log').read_text('utf8',errors='replace')
    _require(not re.search(r'(?i)sst(?:25|inv25|job19|19_|trace|manage|_trace19|_manage19|econ)|zz_sst19',errors),
             'controller script error')
    stats=summarize(text,plan)
    # Per-country save flags independently prove that the final gate and the
    # sampling identity persisted. They are not a receipt for a ship order.
    from .order_save16 import _block,_records
    from . import program
    stop=plan['stop']
    terminal=runner.local(path/(f'monthly/autosave_{program.date(stop)}.sav' if plan.get('monthly_capture')==1
                                else f'save games/lab/autosave_{program.date(stop+1)}.sav'))
    with zipfile.ZipFile(terminal) as archive:
        countries=_records(_block(archive.read('gamestate').decode('utf8').replace('\r',''),'country',0),1)
    finish={}
    for line in text.splitlines():
        if 'SSTWAR19|' in line:
            key,stamp,focus,phase=line.split('SSTWAR19|',1)[1].strip().split('|')
            finish[key]=(focus,phase)
    for key,row in entries(plan['run_id'],plan['panel']).items():
        cid=row['country_id']
        focus,phase=finish.get(key,('native','native'))
        _verify_flags(countries[cid],key,plan['params']['controller']!='native',focus,
                      phase in ('war','mobilize'))
        stats[cid]['terminal_flags_verified']=1
    return stats


def main():
    from . import paired18, program, runner
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--node',type=Path,default=paired18.ROOT/'work/tmp/lab14')
    ap.add_argument('--output',type=Path,default=paired18.ROOT/'work/checks/joint14/paired19')
    ap.add_argument('--separate-close',action='store_true')
    ap.add_argument('--native',default='ga19n')
    ap.add_argument('--rule18',default='ga19r')
    ap.add_argument('--gpu18',default='ga19g')
    ap.add_argument('--only',choices=tuple(paired18.PROFILES))
    args=ap.parse_args()
    runs={}
    for controller in ([args.only] if args.only else paired18.PROFILES):
        tag=getattr(args,controller)
        _require(program._ID.fullmatch(tag),'profile')
        run=paired18.verify(args.node/'profiles'/tag,controller,separate_close=args.separate_close)
        _require(run['template']=='campaign','cannot use decade data')
        runs[controller]=run
    if not args.only:
        paired18.compare(runs)
    report={}
    for controller,run in runs.items():
        rows={f'C{i:02}':run['execution'][k] for i,k in enumerate(sorted(run['rows']),1)}
        totals={}
        for name in next(iter(rows.values())):
            values=[r[name] for r in rows.values()]
            totals[name]=None if None in values else sum(values)
        report[controller]=dict(totals=totals,countries=rows)
        print(controller,json.dumps(totals,allow_nan=False))
    args.output.mkdir(parents=True,exist_ok=True)
    target=runner.local(args.output,directory=True)/('actions19'+('_'+args.only if args.only else '')+'.json')
    target.write_text(json.dumps(dict(budget_spend_verified=False,actual_reassignment_verified=False,
                                    arms=report),allow_nan=False,indent=2)+'\n','utf8')


if __name__=='__main__':
    main()
