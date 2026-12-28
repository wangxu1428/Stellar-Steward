"""Read-only trajectories of distinct empires in one experimental galaxy."""
from collections import Counter
import json
import re
from . import country17, observer, reconcile, drift17
from .runner import local, digest


def mirror(body):
    """Take a second reading inside the same trigger before advancing time."""
    return re.sub(r'log = "SSTROW\|[^"]+"',
                  lambda m:m[0]+' '+m[0].replace('SSTROW|','SSTALT|'),body)


_CHANNELS=r'(?:_PROGRESS|_FLEET|_PARITY|_CIVIL|OBS)\|'
_TELEMETRY=re.compile(r'(SST|R25)('+_CHANNELS+r'.*)$')


def protect(body):
    return re.sub(r'log = "SST'+_CHANNELS+r'[^"]+"',
                  lambda m:m[0]+' '+m[0].replace('"SST','"R25'),body)


class Checkpoints:
    """Deduplicate adjacent primaries and their second in-event readings."""
    def __init__(self):
        self.previous=None
        self.recovered=0

    def merge(self,lines):
        for line in lines:
            found=_TELEMETRY.search(line)
            if not found:
                yield line
                continue
            if found[1]=='SST':
                self.previous=found[2]
                yield line
                continue
            primary,self.previous=self.previous,None
            if primary!=found[2]:
                self.recovered+=1
                yield line[:found.start()]+'SST'+found[2]


class Copies:
    def __init__(self):
        self.pending=None
        self.secondary=0

    def merge(self, lines):
        for line in lines:
            if 'SSTALT|' in line:
                if 'SSTROW|' in line or line.count('SSTALT|')!=1:
                    raise ValueError('Mixed mirror records')
                value=line.split('SSTALT|',1)[1]
                previous,self.pending=self.pending,None
                if previous==value:
                    continue
                # Distinct values for the same field cannot be reconciled.
                def field(s):
                    x=s.split('|')
                    return x[:5] if x[3] in ('R','P') else x[:4]
                if previous and field(value)==field(previous):
                    raise ValueError('Conflicting mirror readings')
                self.secondary+=1
                yield line.replace('SSTALT|','SSTROW|')
            elif 'SSTROW|' in line:
                if line.count('SSTROW|')!=1:
                    raise ValueError('Merged panel records')
                self.pending=line.split('SSTROW|',1)[1]
                yield line


class LivePanel:
    """Append the forecast after each complete report, keeping per-country history."""
    def __init__(self,profile,plan):
        self.file=profile/'panel_forecasts.jsonl'
        self.trend='trend_rule' in plan
        self.file.touch(exist_ok=False)
        self.stop=plan['stop']
        self.history={key:[] for key in entries(plan['run_id'],plan['panel'])}
        self.pending={key:[] for key in self.history}
        self.copies=Copies() if plan.get('panel_mirror')==1 else None

    def consume(self,lines):
        if self.copies:
            lines=self.copies.merge(lines)
        rows=[s.split('SSTROW|',1)[1] for s in lines if 'SSTROW|' in s]
        left=Counter(s.split('|')[1] for s in rows if '|BEGIN|' in s)
        for s in rows:
            key=s.split('|')[1]
            left[key]-=int('|BEGIN|' in s)
            self.pending[key].append('SSTOBS|'+s)
            if not s.rstrip().endswith('|END'):
                continue
            frame,=observer.parse_log('\n'.join(self.pending[key]),key)
            self.pending[key].clear()
            history=self.history[key]
            history.append(frame)
            if frame['days_passed']>=self.stop:
                continue
            base=reconcile.freeze_prediction(frame,run_id=key)
            row=dict(forecast=drift17.forecast(history,base),late=left[key]>0)
            if self.trend:
                from . import forecast18
                row['trend']=forecast18.forecast(history,base)
            with self.file.open('a',encoding='utf8') as f:
                f.write(json.dumps(row,allow_nan=False)+'\n')


def entries(tag,rows):
    return {tag+'_c'+str(i):row for i,row in enumerate(rows) if row['unique']}


def compile_panel(tag,save):
    rows=country17.countries(save)
    ids=entries(tag,rows)
    if len(ids)<2 or not any(r['player'] for r in ids.values()):
        raise ValueError('Need two distinct countries including the original player')
    events=['namespace = sstpanel']
    pulses=[]
    opening=[]
    for i,(key,row) in enumerate(ids.items()):
        flag='sstpanel_'+key
        condition=country17.identity_trigger(row)
        opening.append('every_country = { limit = { '+condition+' } set_country_flag = '+flag+
                       ' country_event = { id = sstpanel.'+str(2*i+1)+' } }')
        for j,source in enumerate(('manual','pulse')):
            n=2*i+j+1
            gate='is_multiplayer = no is_ironman = no has_country_flag = '+flag
            event=observer._event(n,source,key,False,True)
            events.append(event.replace('sstobs.', 'sstpanel.').replace('is_ai = no',gate)
                          .replace('SSTOBS|','SSTROW|'))
            if j:
                pulses.append('sstpanel.'+str(n))
    files={'events/sstlab_panel.txt':'\n'.join(events),
           'common/on_actions/sstlab_panel.txt':'on_monthly_pulse_country = { events = { '+' '.join(pulses)+' } }'}
    return files,'\n'.join(opening),rows


def read(text,plan):
    roster=entries(plan['run_id'],plan['panel'])
    lines={key:[] for key in roster}
    source=text.splitlines()
    if plan.get('panel_mirror')==1:
        source=Copies().merge(source)
    for line in source:
        if 'SSTROW|' not in line:
            continue
        parts=line.split('SSTROW|',1)[1].split('|')
        if len(parts)<4 or parts[1] not in lines or line.count('SSTROW|')!=1:
            raise ValueError('Unknown national ledger')
        lines[parts[1]].append(line.replace('SSTROW|','SSTOBS|'))
    result={}
    for key,row in roster.items():
        if not lines[key]:
            raise ValueError('Missing country '+key)
        frames=reconcile.validate_snapshots(observer.parse_log('\n'.join(lines[key]),key),key)
        if (frames[0]['source']!='manual' or frames[0]['days_passed']!=plan['start']
                or frames[-1]['days_passed']!=plan['stop']
                or frames[0]['meta']['colonies']!=row['colonies']
                or any(f['source']!='pulse' for f in frames[1:])):
            raise ValueError('Wrong calendar or initial identity: '+key)
        result[key]=(row,frames)
    return result


def evaluate(text,plan,meta,primary,profile):
    panel=read(text,plan)
    result=[]
    saved={k:[] for k in panel}
    if 'panel_rule' in plan:
        if digest(drift17.__file__)!=plan['panel_rule']:
            raise ValueError('Panel predictor changed')
        for line in local(profile/'panel_forecasts.jsonl').read_text('utf8').splitlines():
            record=json.loads(line)
            if type(record['late']) is not bool:
                raise ValueError('Invalid panel timing flag')
            saved[record['forecast']['run_id']].append(record)
    for key,(country,frames) in panel.items():
        if country['player'] and frames!=primary:
            raise ValueError('Independent primary observer mismatch')
        report=reconcile.reconcile(frames,dict(meta,run_id=key))
        summary=dict(country=country,observations=len(frames),compared=report['compared'],
                     failed=report['failed'],ledger_mismatches=report['ledger_mismatches'])
        if 'panel_rule' in plan:
            expected=[drift17.forecast(frames[:i+1],reconcile.freeze_prediction(f,run_id=key))
                      for i,f in enumerate(frames[:-1])]
            if expected!=[r['forecast'] for r in saved[key]]:
                raise ValueError('Panel forecast mismatch')
            scored=reconcile.reconcile(frames,dict(meta,run_id=key),predictions=expected)
            pairs=list(zip(report['rows'],scored['rows'],strict=True))
            summary.update(corrected=scored['failed'],late=sum(r['late'] for r in saved[key]),
                           fixed=sum(not a['ok'] and b['ok'] for a,b in pairs),
                           worse=sum(a['ok'] and not b['ok'] for a,b in pairs))
        if 'trend_rule' in plan:
            from . import forecast18
            if digest(forecast18.__file__)!=plan['trend_rule']:
                raise ValueError('Trend predictor changed')
            trend=[forecast18.forecast(frames[:i+1],reconcile.freeze_prediction(f,run_id=key))
                   for i,f in enumerate(frames[:-1])]
            if trend!=[r['trend'] for r in saved[key]]:
                raise ValueError('Trend forecast mismatch')
            summary['trend_failed']=reconcile.reconcile(frames,dict(meta,run_id=key),predictions=trend)['failed']
        result.append(summary)
    return result
