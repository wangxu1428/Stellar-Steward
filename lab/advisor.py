"""One-shot checks of the copied player mod for the private advisor controller.

Generate only in the disposable observer. Never load a builder, touch saves,
select a UI option or schedule a recurring callback. The probe duplicates the
entry and close *calls*, not the implementation of the recommendation.
"""
from __future__ import annotations

from hashlib import sha256
import math
from pathlib import Path
import re

if __package__:
    from .progress import _date, _HEADER, ProgressError
else:
    from progress import _date, _HEADER, ProgressError

FIELDS = {
    1001: 'hztry hzok hzrole hzbuild hzyard hzbill hzblock hzresource hzmonth',
    1101: 'cqphase cqfocus cqfit cqroom',
    1201: 'cvheld cvnew cvcontrolled cvlow cvtimers cvlive cvkind cvdiststate cvcrackstate',
    1401: 'hcpcount hcpid hcpscore hcpalt hcpnext hcscount hcsid hcsscore hcsalt hcsnext hcecount hceid hcescore hcealt hcenext',
    1601: 'cgmode cgage cggap cgstep',
    1301: 'ardead arwhy arbio arslots arroom arlower arupper arprice ardays',
    701: 'jact plan_months end_alloys jpaid rtcount jfits',
    901: 'lgact mvpair bdcount rtcount',
    921: 'rtfirst drslots drsvalid drsprob drsmulti drswait',
    922: 'dtnext drslots drdvalid drdprob drdmulti drdwait',
    923: 'drsn drssum drsunknown drszero drsunc drdn drdsum drdunknown drdzero drdunc',
}
_REQUIRED = {701,901,921,922,923}
_GATE = ('is_multiplayer = no is_ironman = no is_ai = no '
         'is_country_type = default has_country_flag = sstlab_observed')
_EVENT = 'events/sstadv_events.txt'
_NAME = re.compile(r'sst_[A-Za-z0-9_]+')
_CALL = re.compile(r'sst_joint_calc_[0-9]+')
_ASSIGN = re.compile(r'\s*([\w:.]+)\s*=\s*(\{|[\w:.\-+@]+)')
_BRACE = re.compile('[{}]')
_SCOPE = {'if','else','else_if','while','root','owner','prev','federation','every_situation','target',
          'every_owned_planet','every_owned_pop_group','every_owned_megastructure',
          'every_owned_leader','every_owned_starbase','every_relation','every_subject'}
_MATH = {'set_variable','multiply_variable','divide_variable','change_variable','subtract_variable'}
_ROUND = {'floor_variable','round_variable','ceiling_variable'}
_FLOAT = {'hzbill','end_alloys','jpaid','drsprob','drsmulti','drswait','drdprob','drdmulti',
          'drdwait','drssum','drdsum','cqroom'}
_PREFIX = 'SSTADV|1|'


class AdvisorError(ValueError):
    pass


def _require(cond,why):
    if not cond:
        raise AdvisorError(why)


def check_hand(pages,science,spec):
    """Match the advisor's two recommendations to a separate native census."""
    _require(science['complete'],'No reliable technology hand at this checkpoint')
    roster=spec['roster']
    groups={'p':set(),'s':set(),'e':set()}
    bio=int('bio_ships' in science['flags'])
    for key in set(science['offered'])-set(science['researching']):
        idx=roster.index(key)
        meta=spec['metadata'][idx]
        if meta[4]!=1 or key not in science['researched']:
            groups[meta[bio][0]].add(idx+1)
    values=pages['1401']
    result={}
    for area,options in groups.items():
        count,first,score,second,other=(values['hc'+area+k] for k in ('count','id','score','alt','next'))
        _require(count==len(options) and score>=other>=0 and
                 all(float(v).is_integer() for v in (first,second,score,other)) and
                 (first in options and score>0 if count else first==score==0) and
                 (second in options and first!=second and other>0 if count>1 else second==other==0),
                 'Mismatched advisor offer or discipline')
        result[area]=[roster[int(i)-1] for i in (first,second) if i]
    return result


def _marker(tag):
    _require(isinstance(tag,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',tag),
             'Invalid advisor tag')
    return _PREFIX+tag+'|'


def _pairs(src):
    """Yield immediate assignments, preserving raw inner blocks byte for byte.

    Accept only the builder's unquoted, comment-free effect and event grammar.
    A nested option must never be mistaken for a top-level close control.
    """
    pos=0
    while pos<len(src):
        match=_ASSIGN.match(src,pos)
        if not match:
            _require(not src[pos:].strip(),'Malformed advisor source')
            return
        key,value=match.groups()
        pos=match.end()
        if value!='{':
            yield key,value,None
            continue
        depth=1
        for brace in _BRACE.finditer(src,pos):
            depth+=1 if brace[0]=='{' else -1
            if not depth:
                yield key,None,src[pos:brace.start()]
                pos=brace.end()
                break
        else:
            raise AdvisorError('Unclosed advisor block')


def _one(items,key,*,block=False):
    matches=[v if block else s for k,s,v in items if k==key]
    _require(len(matches)==1 and matches[0] is not None,'Missing or ambiguous '+key)
    return matches[0]


def _extract(events,effects):
    _require(not any(x in events or x in effects for x in ('"','#','$','\\')),
             'Unexpected source grammar')
    scripts={}
    for key,s,v in _pairs(effects):
        _require(v is not None and _CALL.fullmatch(key) and key not in scripts,'Bad scripted effect definition')
        scripts[key]=v
    found={}
    namespace=[]
    for kind,scalar,body in _pairs(events):
        if kind=='namespace':
            namespace.append(scalar)
            continue
        _require(kind in ('country_event','carrier_event') and body is not None,'Unexpected event type')
        event=list(_pairs(body))
        ident=_one(event,'id')
        _require(re.fullmatch(r'sstew\.\d+',ident),'Unexpected event ID')
        num=int(ident[6:])
        if num not in FIELDS:
            continue
        _require(kind=='country_event' and num not in found,'Not a unique country page')
        _require(_one(event,'is_triggered_only')=='yes' and
                 _one(event,'trigger',block=True).split()==['is_ai','=','no'],'Unexpected player gate')
        close=[]
        for key,s,v in event:
            if key!='option':
                continue
            _require(v is not None,'Bad option')
            opt=list(_pairs(v))
            if _one(opt,'name')=='sst_close':
                _require(len(opt)==2,'Unexpected close option')
                close.append(_one(opt,'hidden_effect',block=True))
        _require(len(close)==1,'Missing or duplicate close')
        found[num]=(_one(event,'immediate',block=True),close[0])
    _require(namespace==['sstew'] and _REQUIRED<=found.keys(),'Missing mandatory player pages')
    return found,scripts


def _audit(scripts):
    """Transitively check effect-side statements. Limits are trigger-only."""
    cache={}
    def walk(text,cleanup=False,stack=(),scope=''):
        names,depth=set(),0
        for key,v,body in _pairs(text):
            if _CALL.fullmatch(key):
                _require(v=='yes' and key in scripts and key not in stack,'Bad effect reference')
                slot=(key,cleanup)
                if slot not in cache:
                    cache[slot]=walk(scripts[key],cleanup,stack+(key,))
                other,child=cache[slot]
                names.update(other)
                depth=max(depth,child+1)
                continue
            if cleanup:
                _require(key=='clear_variable' and v and _NAME.fullmatch(v),'Unsafe close action')
                names.add(v)
            elif key in _MATH:
                _require(body is not None,'Missing numeric body')
                fields=list(_pairs(body))
                name=_one(fields,'which')
                _require(len(fields)==2 and _NAME.fullmatch(name) and _one(fields,'value'),
                         'Unsafe arithmetic')
                names.add(name)
            elif key in _ROUND or key=='save_event_target_as':
                _require(v and _NAME.fullmatch(v),'Unexpected scratch name')
                if key in _ROUND:
                    names.add(v)
            elif key in _SCOPE or re.fullmatch(r'event_target:sst_\w+',key):
                _require(body is not None,'Invalid scope')
                if key=='while':
                    n=_one(list(_pairs(body)),'count')
                    _require(n.isdigit() and 0<int(n)<=100,'Unbounded while')
                other,child=walk(body,False,stack,key)
                names.update(other)
                depth=max(depth,child)
            elif key=='limit':
                _require(body is not None and scope in _SCOPE and scope!='while','Unexpected limit')
            elif key=='count':
                _require(scope=='while','Unexpected count')
            else:
                raise AdvisorError('Unexpected page effect '+key)
        return names,depth
    return walk


def advisor_effect():
    """Embed in a guarded, observed, single-player country checkpoint only."""
    return 'country_event = { id = sstadv.1 }'


def build_advisor(steward:Path,tag:str):
    """Read the copied, trusted mod only. Return (observer files, JSON spec)."""
    _marker(tag)
    base=Path(steward)
    _require(base.name=='stellar_steward' and not base.is_symlink(),'Expected copied advisor directory')
    base=base.resolve(strict=True)
    def source(name):
        p=base/name
        _require(not p.is_symlink() and p.resolve(strict=True)==p and p.is_file(),'Unexpected advisor path')
        return p.read_text(encoding='utf-8-sig')
    return _build(source('events/sst_steward_events.txt'),source('common/scripted_effects/sst_joint11.txt'),tag)


def _build(events,effects,tag):
    prefix=_marker(tag)
    found,scripts=_extract(events,effects)
    audit=_audit(scripts)
    digest=sha256((events+'\0'+effects).encode()).hexdigest()
    spec=dict(version=3,pages=[i for i in FIELDS if i in found],missing=[i for i in FIELDS if i not in found],
              fields={},clears={},depth={},digest=digest)
    def log(row):
        return 'log = "'+prefix+row+'"'
    lines=[log('BEGIN|[GetDate]|'+digest)]
    for page in spec['pages']:
        key=str(page)
        immediate,close=found[page]
        writes,depth=audit(immediate)
        clears,close_depth=audit(close,True)
        fields=FIELDS[page].split()
        _require(writes==clears and {'sst_'+k for k in fields}<=writes,
                 f'Incomplete scratch or cleanup for page {page}')
        spec['fields'][key]=fields
        spec['clears'][key]=len(clears)
        spec['depth'][key]=max(depth,close_depth)
        any_set='OR = { '+' '.join('is_variable_set = '+name for name in sorted(clears))+' }'
        initialized=' '.join('is_variable_set = sst_'+f for f in fields)
        # Never clobber an open player's report. A collision, missing output
        # or partial cleanup is an explicit failed frame, not a zero reading.
        lines.extend(['if = { limit = { '+any_set+' } '+log('ERROR|'+key+'|busy')+' } else = {',
                      immediate,'if = { limit = { '+initialized+' }'])
        lines.extend(log('VALUE|'+key+'|'+f+'|[Root.sst_'+f+']') for f in fields)
        lines.extend(['} else = { '+log('ERROR|'+key+'|unknown')+' }',close,
                      'if = { limit = { '+any_set+' } '+log('ERROR|'+key+'|unclean')+' }',
                      'else = { '+log('CLEAN|'+key+'|'+str(len(clears)))+' }','}'])
    lines.append(log('END|[GetDate]'))
    event=('namespace = sstadv\ncountry_event = {\n    id = sstadv.1\n    is_triggered_only = yes\n'
           '    hide_window = yes\n    trigger = { '+_GATE+' }\n'
           '    immediate = {\n        if = { limit = { '+_GATE+' }\n'+
           '\n'.join(lines)+'\n        }\n    }\n}\n')
    return {_EVENT:event},spec


def _schema(spec):
    _require(isinstance(spec,dict) and spec.get('version') in (1,2,3) and
             re.fullmatch('[a-f0-9]{64}',str(spec.get('digest'))),'Unknown advisor spec')
    pages=spec.get('pages')
    roster=[i for i in FIELDS if spec['version']>={1301:2,1401:3,1601:3}.get(i,1)]
    _require(isinstance(pages,list) and pages==[i for i in roster if i in pages] and
             _REQUIRED<=set(pages) and spec.get('missing')==[i for i in roster if i not in pages],
             'Invalid page roster')
    expected={str(i):FIELDS[i].split() for i in pages}
    _require(spec.get('fields')==expected,'Invalid advisor fields')
    for k in ('clears','depth'):
        metadata=spec.get(k)
        _require(isinstance(metadata,dict) and set(metadata)==set(expected) and
                 all(type(n) is int and n>=(len(expected[i]) if k=='clears' else 0)
                     for i,n in metadata.items()),'Invalid '+k)
    return expected


def parse_advisor_series(text:str,tag:str,spec:dict):
    """Reject unknown, duplicated, truncated, mixed, stale and unclean frames."""
    prefix=_marker(tag)
    fields=_schema(spec)
    expected=[]
    for page,names in fields.items():
        expected.extend(('VALUE',page,k) for k in names)
        expected.append(('CLEAN',page,str(spec['clears'][page])))
    series=[]
    stamp=None
    _require(isinstance(text,str),'Expected decoded advisor log')
    for line in text.lstrip('\ufeff').splitlines():
        if 'SSTADV|' not in line:
            continue
        header,separator,content=line.partition(prefix)
        _require(separator and line.count('SSTADV|')==1 and len(header)<=700 and len(content)<=256,
                 'Wrong advisor header or tag')
        match=_HEADER.fullmatch(header.strip())
        _require(match,'Invalid advisor log header')
        row=content.strip().split('|')
        op=row[0]
        try:
            if op=='BEGIN':
                _require(stamp is None and len(row)==3 and row[2]==spec['digest'],'Bad advisor BEGIN')
                stamp=_date(row[1])
                _require(not series or series[-1]['date']<stamp,'Duplicate or reversed frame')
                values={p:{} for p in fields}
                pos=0
            _require(stamp is not None and (not match[1] or _date(match[1])==stamp),'Wrong advisor date')
            if op=='BEGIN':
                continue
            if op=='END':
                _require(len(row)==2 and _date(row[1])==stamp and pos==len(expected),'Incomplete advisor frame')
                series.append(dict(date=stamp,pages=values,clean=True,missing=list(spec['missing'])))
                stamp=None
                continue
        except ProgressError as e:
            raise AdvisorError('Invalid advisor date') from e
        _require(op!='ERROR','Advisor probe reported '+content.strip())
        _require(pos<len(expected) and tuple(row[:3])==expected[pos],'Unknown or out-of-order advisor field')
        if op=='VALUE':
            _require(len(row)==4 and re.fullmatch(r'[+-]?\d{1,18}(?:\.\d{1,12})?',row[3]),
                     'Missing or invalid advisor number')
            v=float(row[3])
            if row[2] not in _FLOAT:
                whole,_,fraction=row[3].partition('.')
                _require(abs(int(whole))<=2**53-1 and not fraction.strip('0'),'Invalid advisor count')
                v=int(whole)
            _require(math.isfinite(v),'Invalid advisor number')
            values[row[1]][row[2]]=v
        else:
            _require(len(row)==3,'Invalid cleanup marker')
        pos+=1
    _require(series and stamp is None,'No complete advisor series')
    return series


def compare_advisor(frame,expected,spec,*,abs_tol=0.0):
    """Pass Run.page results keyed by page ID. Never fill missing inputs."""
    fields=_schema(spec)
    _require(math.isfinite(abs_tol) and abs_tol>=0 and frame.get('clean') is True and
             frame.get('missing')==spec['missing'] and set(frame['pages'])==set(fields),
             'Invalid advisor comparison')
    deltas=[]
    for page,keys in fields.items():
        actual=frame['pages'][page]
        reference=expected.get(page,expected.get(int(page)))
        _require(set(actual)==set(keys) and isinstance(reference,dict) and set(keys)<=reference.keys(),
                 'Missing comparison inputs for page '+page)
        for k in keys:
            a,b=actual[k],reference[k]
            _require(all(type(n) in (float,int) and math.isfinite(n) for n in (a,b)),
                     'Unknown comparison number')
            if abs(a-b)>(abs_tol if k in _FLOAT else 0):
                deltas.append(dict(page=int(page),field=k,game=a,sim=b))
    return dict(compared=sum(map(len,fields.values())),matched=not deltas,deltas=deltas)
