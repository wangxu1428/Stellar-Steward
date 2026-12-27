"""Offline, single-player monthly stock reconciliation of observer.parse_log frames.

Freeze one forecast at the beginning of each interval. No alternative is chosen
by looking at the closing snapshot. Observed closing flows are diagnostics only.
The run label records provenance supplied by the caller. A digest checks record
integrity, not whether a game was actually run or when a forecast was made.
"""
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json
import math
import re

if __package__:
    from .observer import RESOURCES, MARKET_RESOURCES
else:
    from observer import RESOURCES, MARKET_RESOURCES


class ReconcileError(ValueError):
    pass


def _require(test,message):
    if not test:raise ReconcileError(message)


def _encode(data):
    try:
        return json.dumps(data,sort_keys=True,allow_nan=False,ensure_ascii=True,separators=(',',':')).encode('ascii')
    except (TypeError,ValueError,OverflowError) as exc:
        raise ReconcileError('Non-finite or non-JSON data') from exc


def _digest(data):
    return sha256(_encode(data)).hexdigest()


def _number(x):
    _require(type(x) in (int,float),'Real numbers required')
    try:finite=math.isfinite(x)
    except OverflowError:finite=False
    _require(finite,'Non-finite number')
    return x


def _uint(x):
    _require(type(x) is int and x>=0,'Expected non-negative integer')
    return x


def _exact(obj,keys):
    _require(isinstance(obj,dict) and obj.keys()==set(keys),'Incomplete or unexpected fields')


def _token(text):
    _require(isinstance(text,str) and re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}',text),'Invalid run_id')
    return text


def _day(date):
    match=isinstance(date,str) and re.fullmatch(r'([0-9]{4,8})\.([0-9]{2})\.([0-9]{2})',date)
    _require(match and 1<=int(match[2])<=12 and 1<=int(match[3])<=30,'Invalid Stellaris calendar date')
    return 360*int(match[1])+30*(int(match[2])-1)+int(match[3])-1


def _metadata(data):
    keys=('run_id','kind','build','seed','deps','time')
    _require(isinstance(data,dict) and all(k in data for k in keys),'Run metadata is incomplete')
    meta={k:data[k] for k in keys}
    _token(meta['run_id'])
    _require(meta['kind'] in ('synthetic','game'),'Explicit synthetic or game provenance required')
    _require(isinstance(meta['build'],str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._()+ -]{0,95}',meta['build']),'Invalid build')
    _require(meta['seed'] is None or type(meta['seed']) in (int,str),'Invalid seed')
    _require(isinstance(meta['deps'],(str,list,dict)),'Invalid dependency manifest')
    try:stamp=datetime.fromisoformat(meta['time'].replace('Z','+00:00'))
    except (AttributeError,ValueError,TypeError) as exc:raise ReconcileError('Expected ISO run time') from exc
    _require(stamp.utcoffset() is not None,'Run time requires a UTC offset')
    return json.loads(_encode(meta))


_BUDGET=('stock','net','revenue','expenses')


def _budget(item):
    _exact(item,_BUDGET)
    for x in item.values():_number(x)


def _frame(frame,run_id):
    needed={'date','days_passed','source','resources','prices','meta'}
    _require(isinstance(frame,dict) and needed<=frame.keys(),'Incomplete snapshot')
    if 'run_id' in frame:
        _require(_token(frame['run_id'])==run_id,'Mixed run IDs')
    _day(frame['date'])
    _uint(frame['days_passed'])
    _require(frame['source'] in ('start','pulse','manual'),'Unknown snapshot source')
    _exact(frame['resources'],RESOURCES)
    for budget in frame['resources'].values():_budget(budget)
    _exact(frame['prices'],MARKET_RESOURCES)
    for pair in frame['prices'].values():
        _exact(pair,('buy','sell'))
        for price in pair.values():
            _require(price is None or _number(price)>0,'Prices must be positive or missing')
    _exact(frame['meta'],('size','colonies'))
    _require(_number(frame['meta']['size'])>=0,'Negative empire size')
    _uint(frame['meta']['colonies'])
    return {k:frame[k] for k in needed}


def validate_snapshots(frames,run_id=None):
    """Validate the entire run without sorting, repairing, or dropping observations."""
    _require(isinstance(frames,(list,tuple)) and len(frames)>=2,'Need at least two snapshots')
    if run_id is None and isinstance(frames[0],dict):run_id=frames[0].get('run_id')
    if run_id is not None:_token(run_id)
    stamped=isinstance(frames[0],dict) and 'run_id' in frames[0]
    checked=[]
    for i,raw in enumerate(frames):
        f=_frame(raw,run_id)
        _require(('run_id' in raw)==stamped,'Partially tagged snapshot run')
        if i:
            prev=checked[-1]
            gap=f['days_passed']-prev['days_passed']
            _require(_day(f['date'])-_day(prev['date'])==gap,'Calendar and elapsed days differ')
            _require(gap==30 or i==1 and 0<gap<30,'Duplicate, missing, or misaligned monthly sample')
            _require(f['source']!='start' and (i==1 or f['source']==prev['source']),'Inconsistent monthly sampling phase')
        checked.append(f)
    return json.loads(_encode(checked))


def _model(budget,model):
    _require(model in ('net','ledger'),'Use a fixed net or ledger forecast')
    return _number(budget['net'] if model=='net' else budget['revenue']-budget['expenses'])


def freeze_prediction(frame,*,run_id,model='net',deltas=None):
    """Return a detached JSON record for one full month. deltas replaces named forecasts."""
    f=_frame(frame,_token(run_id))
    overrides={} if deltas is None else deltas
    _require(isinstance(overrides,dict) and overrides.keys()<=set(RESOURCES),'Unknown forecast resource')
    expected={r:_number(overrides.get(r,_model(f['resources'][r],model))) for r in RESOURCES}
    data=dict(run_id=run_id,date=f['date'],days_passed=f['days_passed'],model=model,
              start_digest=_digest(f),deltas=overrides,expected=expected)
    return json.loads(_encode(dict(data,seal=_digest(data))))


def _prepare(frames,metadata,model,forecasts):
    meta=_metadata(metadata)
    rid=meta['run_id']
    frames=validate_snapshots(frames,rid)
    if forecasts is not None:
        _require(isinstance(forecasts,(list,tuple)) and len(forecasts)==len(frames)-1,'Forecast count does not match intervals')
    frozen=[]
    for i,start in enumerate(frames[:-1]):
        saved=None if forecasts is None else forecasts[i]
        _require(forecasts is None or isinstance(saved,dict),'Missing frozen forecast')
        row=freeze_prediction(start,run_id=rid,model=model,deltas=None if saved is None else saved.get('deltas'))
        if saved is not None:
            _require(_encode(saved)==_encode(row),'Forecast, starting snapshot or run was changed')
        frozen.append(row)
    return meta,frames,frozen


def _tolerances(abs_tol,rel_tol):
    _require(_number(abs_tol)>=0 and 0<=_number(rel_tol)<1,'Invalid absolute or relative tolerance')


def _errors(actual,expected,atol,rtol):
    residual=_number(actual-expected)
    absolute=abs(residual)
    scale=max(abs(actual),abs(expected))
    relative=_number(absolute/scale) if scale else 0.0
    a,r=absolute<=atol,relative<=rtol
    label=('both' if r else 'absolute_only') if a else ('relative_only' if r else 'outside')
    return dict(actual=actual,predicted=expected,residual=residual,abs_error=absolute,rel_error=relative,
                abs_ok=a,rel_ok=r,classification=label,ok=a or r)


def _evaluate(case):
    _exact(case,('resource','start','end','model','abs_tol','rel_tol','inputs'))
    _require(case['resource'] in RESOURCES and _day(case['end'])-_day(case['start'])==30,'Invalid regression interval')
    atol,rtol=case['abs_tol'],case['rel_tol']
    _tolerances(atol,rtol)
    _require(isinstance(case['inputs'],list) and len(case['inputs']) in (1,2),'Invalid input count')
    legs=[]
    for record in case['inputs']:
        _exact(record,('before','after','override'))
        before,after=record['before'],record['after']
        _budget(before)
        _budget(after)
        base=_model(before,case['model'])
        prediction=base if record['override'] is None else _number(record['override'])
        actual=_number(after['stock']-before['stock'])
        # Closing net can reveal a one-cycle reporting lag. It cannot win
        # a forecast comparison by fitting the observed outcome afterwards.
        diagnostic={}
        for phase,budget in (('open',before),('close',after)):
            diagnostic[phase]=_errors(_model(budget,'ledger'),budget['net'],atol,rtol)
        legs.append(dict(actual=actual,predicted=prediction,ledger=diagnostic,
                         closing_net_residual=_number(actual-after['net'])))
    def difference(key):
        return legs[0][key] if len(legs)==1 else _number(legs[1][key]-legs[0][key])
    return dict(resource=case['resource'],start=case['start'],end=case['end'],legs=legs,
                **_errors(difference('actual'),difference('predicted'),atol,rtol))


def _anonymous(meta):
    # No player/empire names, original log, mod paths, or unredacted run labels.
    seed=meta['seed']
    if isinstance(seed,str) and not re.fullmatch(r'[0-9]{1,24}',seed):seed=_digest(seed)
    return dict(run_id=_digest(meta['run_id']),kind=meta['kind'],build=meta['build'],
                seed=seed,deps=_digest(meta['deps']),time=meta['time'])


def _identity(case,metadata):
    # Repeat captures of the same defect retain the first record and timestamp.
    provenance=[{k:v for k,v in m.items() if k not in ('run_id','time')} for m in metadata]
    return _digest([case,provenance])


def _save_failure(folder,case,metadata):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    anonymous=[_anonymous(m) for m in metadata]
    key=_identity(case,anonymous)
    content=dict(schema='sst-reconcile-1',case_id=key,case=case,metadata=anonymous)
    path=folder/(key+'.json')
    payload=_encode(dict(content,seal=_digest(content)))+b'\n'
    try:
        with path.open('xb') as out:out.write(payload)
    except FileExistsError:
        _require(not path.is_symlink() and replay_fixture(path)['case_id']==key,'Existing fixture conflicts')
    return path.name


def _unique(items):
    result={}
    for k,v in items:
        _require(k not in result,'Duplicate fixture field')
        result[k]=v
    return result


def replay_fixture(path):
    """Re-evaluate a single failing resource. reproduced=True means it still fails."""
    try:doc=json.loads(Path(path).read_text('utf-8'),object_pairs_hook=_unique)
    except (UnicodeError,json.JSONDecodeError) as exc:raise ReconcileError('Unreadable fixture') from exc
    _exact(doc,('schema','case_id','case','metadata','seal'))
    seal=doc.pop('seal')
    _require(doc['schema']=='sst-reconcile-1' and seal==_digest(doc),'Damaged fixture')
    row=_evaluate(doc['case'])
    meta=doc['metadata']
    _require(isinstance(meta,list) and len(meta)==len(row['legs']),'Bad provenance count')
    for item in meta:
        _metadata(item)
        _require(all(isinstance(item[k],str) and re.fullmatch('[0-9a-f]{64}',item[k]) for k in ('run_id','deps')),'Missing anonymized provenance')
    _require(doc['case_id']==_identity(doc['case'],meta),'Wrong regression case')
    return dict(case_id=doc['case_id'],metadata=meta,ok=row['ok'],reproduced=not row['ok'],row=row)


def _report(runs,model,abs_tol,rel_tol,fixture_dir):
    _tolerances(abs_tol,rel_tol)
    meta=[run[0] for run in runs]
    frames=runs[0][1]
    rows,short,failures=[],[],[]
    for i,(first,last) in enumerate(zip(frames,frames[1:])):
        days=last['days_passed']-first['days_passed']
        seals=[frozen[i]['seal'] for _,_,frozen in runs]
        if days!=30:
            short.append(dict(start=first['date'],end=last['date'],days=days,
                              stock_changes=[{r:_number(f[i+1]['resources'][r]['stock']-f[i]['resources'][r]['stock'])
                                              for r in RESOURCES} for _,f,_ in runs]))
            continue
        for resource in RESOURCES:
            inputs=[dict(before=f[i]['resources'][resource],after=f[i+1]['resources'][resource],
                         override=predictions[i]['deltas'].get(resource)) for _,f,predictions in runs]
            case=dict(start=first['date'],end=last['date'],resource=resource,model=model,
                      abs_tol=abs_tol,rel_tol=rel_tol,inputs=inputs)
            row=_evaluate(case)
            for j,(_,_,forecasts) in enumerate(runs):
                _require(row['legs'][j]['predicted']==forecasts[i]['expected'][resource],'Frozen prediction mismatch')
            rows.append(dict(row,forecast_seals=seals))
            if not row['ok']:failures.append(case)
    fixtures=[] if fixture_dir is None else [_save_failure(fixture_dir,case,meta) for case in failures]
    ledger_mismatches=sum(not d['ok'] for row in rows for leg in row['legs'] for d in leg['ledger'].values())
    return dict(ok=bool(rows) and not failures,kind=meta[0]['kind'],mode='single' if len(runs)==1 else 'B-A',
                metadata=meta[0] if len(meta)==1 else meta,model=model,abs_tol=abs_tol,rel_tol=rel_tol,
                compared=len(rows),failed=len(failures),months=len(rows)//len(RESOURCES),rows=rows,short=short,
                ledger_mismatches=ledger_mismatches,fixtures=fixtures)


def reconcile(frames,metadata,*,model='net',predictions=None,abs_tol=0.05,rel_tol=0.001,fixture_dir=None):
    """Report all resources for each full month. The opening short period is unscored."""
    return _report([_prepare(frames,metadata,model,predictions)],model,abs_tol,rel_tol,fixture_dir)


def compare_ab(frames_a,frames_b,meta_a,meta_b,*,model='net',predictions_a=None,predictions_b=None,
               abs_tol=0.05,rel_tol=0.001,fixture_dir=None):
    """B minus A on matched monthly stock differences, never on end balances."""
    a=_prepare(frames_a,meta_a,model,predictions_a)
    b=_prepare(frames_b,meta_b,model,predictions_b)
    _require(a[0]['run_id']!=b[0]['run_id'],'A/B needs distinct runs')
    _require(str(a[0]['seed']).strip().lower() not in ('','none','unknown','na','n/a','null','?'),'A/B needs a known seed')
    for k in ('kind','seed','build','deps'):
        _require(a[0][k]==b[0][k],'A/B mismatch in '+k)
    def phase(run):return [(f['date'],f['days_passed'],f['source']) for f in run[1]]
    _require(phase(a)==phase(b),'A/B calendars or sampling phases differ')
    _require(a[1][0]['meta']==b[1][0]['meta'],'A/B initial empire size or colonies differ')
    return _report([a,b],model,abs_tol,rel_tol,fixture_dir)
