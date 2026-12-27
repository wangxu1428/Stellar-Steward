"""Anonymous, log-only ship losses for one marked country and the Contingency.

Stellaris 4.6.2 common/on_actions/00_on_actions.txt:1433-1437 gives the
destroyed ship's owner (ROOT), opposing country (FROM), victim (FROMFROM)
and possibly missing attacking ship (FROMFROMFROM). Do not also count the
reversed callback at 1491-1495. See crisis.2070 and crisis.2601 in the game.

The starbase (1549-1551) and battle-end (1798-1803) hooks are separate
witnesses. Neither increments ship casualties. A battle record names the
losing and winning sides, not a unique battle or a roster of all participants.
No link to a battle is inferred from a date or a country pair.

Alternating frame fields keep consecutive identical losses distinct even
when the logger collapses identical adjacent lines. No game variable is
changed. seq is a parser ordinal within one complete run, not a ship ID.
Use it only for replaying the same run from the beginning. A whole missing
or duplicated raw frame is indistinguishable from a real difference in
losses. Counts cover observed callbacks, not retreats or unreported events.
"""
from __future__ import annotations

from collections import Counter
import re

from .attrition import _HEADER


class CasualtyError(ValueError):
    """Unusable, out-of-order or conflicting loss observations."""


_TRACKED = 'has_country_flag = sstlab_observed'
_ENEMY = 'is_country_type = ai_empire'
_SIDES = ('PLAYER','CONTINGENCY','AI','OTHER','UNKNOWN')
_KINDS = ('SHIP','STARBASE','BATTLE')
_STATIONS = ('starbase_ai','starbase_outpost','starbase_starport','starbase_starhold',
             'starbase_starfortress','starbase_citadel','orbital_ring_tier_1',
             'orbital_ring_tier_2','orbital_ring_tier_3')
_HULLS = (
    'large_ship_ai','small_ship_ai','core_ai','final_core_ai','military_station_large_ai',
    'military_station_small_ai','construction_ship_ai','colony_ship_ai','transport_ship_ai',
    'corvette','frigate','destroyer','cruiser','battleship','titan','juggernaut','colossus',
    'military_station_small','military_station_medium','military_station_large','ion_cannon',
    'constructor','colonizer','science','transport','mining_station','research_station',
    'observation_station','bio_titan','offspring_corvette','offspring_destroyer',
    'offspring_cruiser','offspring_battleship',
    *(f'{prefix}{h}_stage_{i}' for prefix in ('','offspring_')
      for h in ('mauler','weaver','harbinger','stinger') for i in (1,2,3)),
    *_STATIONS)
_CLASSES = {
    'starbase':'STARBASE', 'military_station':'PLATFORM',
    'mining_station':'ECON_STATION','research_station':'ECON_STATION',
    'observation_station':'ECON_STATION', 'transport':'TRANSPORT',
    'constructor':'CIVILIAN','colonizer':'CIVILIAN','science_ship':'CIVILIAN',
    'military_special':'SPECIAL','military':'MILITARY'}
_TYPES = frozenset(_CLASSES.values())|{'MOBILE','OTHER','UNKNOWN'}
_FIELDS = ('victim','actor','victim_class','victim_size','actor_class','actor_size','evidence')
_EVIDENCE = {'SHIP':('DIRECT','COUNTRY','UNKNOWN'),
             'STARBASE':('STARBASE_EVENT',),'BATTLE':('BATTLE_EVENT',)}


def _marker(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',tag):
        raise CasualtyError('Invalid run tag')
    return 'SST_CASUALTY|'+tag+'|1|'


def _switch(branches, fallback):
    parts=[]
    for test,action in branches:
        parts.append(('else_if' if parts else 'if')+' = { limit = { '+test+' } '+action+' }')
    return '\n        '.join(parts+['else = { '+fallback+' }'])


def _at(ref,test):
    if not ref:
        return test
    return 'exists = '+ref+' '+ref+' = { '+test+' }'


def casualty_files(tag: str) -> dict[str,str]:
    """Emit additive hooks. No country sweeps, persistent sequence or names."""
    marker = _marker(tag)
    def log(field,code):
        return 'log = "'+marker+'[GetDate]|'+field+'|'+code+'"'
    def side(field,ref):
        choices=[(_at(ref,test),log(field,label)) for test,label in (
            (_TRACKED,'PLAYER'),(_ENEMY,'CONTINGENCY'),('is_ai = yes','AI'))]
        if ref:
            choices.append(('exists = '+ref,log(field,'OTHER')))
        return _switch(choices,log(field,'UNKNOWN' if ref else 'OTHER'))
    def size(field,ref,options):
        values=_switch([('is_ship_size = '+h,log(field,h)) for h in options],log(field,'OTHER'))
        if not ref:
            return values
        return _switch([('exists = '+ref,ref+' = { '+values+' }')],log(field,'UNKNOWN'))
    def category(field,ref,ship):
        # Mobility is a fleet property. A military ship whose fleet has
        # disappeared remains MILITARY, not a confirmed mobile engagement.
        mobile='exists = fleet fleet = { is_mobile = yes }' if ship else 'is_mobile = yes'
        kinds=[('is_ship_class = shipclass_military '+mobile,log(field,'MOBILE'))]
        kinds.extend(('is_ship_class = shipclass_'+c,log(field,label)) for c,label in _CLASSES.items())
        body=_switch(kinds,log(field,'OTHER'))
        return _switch([('exists = '+ref,ref+' = { '+body+' }')],log(field,'UNKNOWN'))
    def relevant(left,right):
        return ('OR = { AND = { '+_at(left,_TRACKED)+' } AND = { '+_at(right,_TRACKED)+' } '
                'AND = { has_global_flag = sstcr_armed OR = { AND = { '+_at(left,_ENEMY)+
                ' } AND = { '+_at(right,_ENEMY)+' } } } }')
    events=['namespace = sstcas']
    hooks=[]
    def add(hook,scope,gate,kind,fields):
        ident='sstcas.'+str(len(events))
        hooks.append('on_'+hook+' = { events = { '+ident+' } }')
        lines=[log('BEGIN',kind),*fields,log('END',kind)]
        events.append(scope+'_event = {\n    id = '+ident+
                      '\n    is_triggered_only = yes\n    hide_window = yes\n    trigger = { '
                      'is_multiplayer = no is_ironman = no '+gate+' }\n    immediate = {\n        '+
                      '\n        '.join(lines)+'\n    }\n}')

    direct=('exists = from exists = fromfrom exists = fromfromfrom '
            'fromfrom = { is_owned_by = root } fromfromfrom = { is_owned_by = from }')
    add('ship_destroyed_victim','country',relevant('','from'),'SHIP',[
        side('VICTIM',''),side('ACTOR','from'),
        category('VICTIM_CLASS','fromfrom',True),size('VICTIM_SIZE','fromfrom',_HULLS),
        category('ACTOR_CLASS','fromfromfrom',True),size('ACTOR_SIZE','fromfromfrom',_HULLS),
        _switch([(direct,log('EVIDENCE','DIRECT')),('exists = from',log('EVIDENCE','COUNTRY'))],
                log('EVIDENCE','UNKNOWN'))])
    add('starbase_destroyed','starbase',relevant('owner','from.owner'),'STARBASE',[
        side('VICTIM','owner'),side('ACTOR','from.owner'),log('VICTIM_CLASS','STARBASE'),
        size('VICTIM_SIZE','',_STATIONS),category('ACTOR_CLASS','from',False),
        log('ACTOR_SIZE','NA'),log('EVIDENCE','STARBASE_EVENT')])
    # Fleet 1 won. Fleet 2 lost. Neither fleet is guaranteed still to exist.
    duel=('exists = from OR = { AND = { '+_TRACKED+' from = { '+_ENEMY+' } } '
          'AND = { '+_ENEMY+' from = { '+_TRACKED+' } } }')
    add('space_battle_over','country',duel,'BATTLE',[
        side('VICTIM','from'),side('ACTOR',''),category('VICTIM_CLASS','fromfromfrom',False),
        log('VICTIM_SIZE','NA'),category('ACTOR_CLASS','fromfrom',False),
        log('ACTOR_SIZE','NA'),log('EVIDENCE','BATTLE_EVENT')])
    return {'events/sstlab_casualty.txt':'\n\n'.join(events)+'\n',
            'common/on_actions/sstlab_casualty.txt':'\n'.join(hooks)+'\n'}


def _date(raw):
    if not isinstance(raw,str) or not re.fullmatch(r'[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}',raw):
        raise CasualtyError('Invalid game date')
    y,m,d=map(int,raw.split('.'))
    if not y or not 1<=m<=12 or not 1<=d<=30:
        raise CasualtyError('Invalid game day')
    return f'{y:04d}.{m:02d}.{d:02d}'


def _validate(row):
    if (not isinstance(row,dict) or set(row)!={'seq','date','kind',*_FIELDS}
            or type(row['seq']) is not int or row['seq']<1
            or any(not isinstance(v,str) for k,v in row.items() if k!='seq')
            or _date(row['date'])!=row['date']):
        raise CasualtyError('Invalid casualty record')
    kind,source=row['kind'],row['evidence']
    sides={row['victim'],row['actor']}
    if (kind not in _KINDS or source not in _EVIDENCE[kind] or not sides<=set(_SIDES)
            or not sides & {'PLAYER','CONTINGENCY'}):
        raise CasualtyError('Unrecognized casualty scope')
    for part in ('victim','actor'):
        cls,size=row[part+'_class'],row[part+'_size']
        if cls not in _TYPES:
            raise CasualtyError('Unknown class')
        if kind=='SHIP':
            if (size not in (*_HULLS,'UNKNOWN','OTHER') or
                    (size=='UNKNOWN')!=(cls=='UNKNOWN') or (source=='DIRECT' and cls=='UNKNOWN')):
                raise CasualtyError('Invalid ship evidence')
        elif kind=='STARBASE' and part=='victim':
            if cls!='STARBASE' or size not in (*_STATIONS,'OTHER'):
                raise CasualtyError('Invalid starbase evidence')
        elif size!='NA':
            raise CasualtyError('Fleet is not one hull')
    if kind=='BATTLE' and sides!={'PLAYER','CONTINGENCY'}:
        raise CasualtyError('Unexpected battle pair')
    if kind=='SHIP' and (row['victim']=='UNKNOWN' or (row['actor']=='UNKNOWN')!=(source=='UNKNOWN')):
        raise CasualtyError('Invalid ship attribution')


def parse_casualty(text: str, tag: str) -> list[dict]:
    """Decode one run in order. An empty list means no observations, not zero loss."""
    marker=_marker(tag)
    if not isinstance(text,str):
        raise CasualtyError('Decoded log text required')
    output=[]
    frame=None
    for n,line in enumerate(text.lstrip('\ufeff').splitlines(),1):
        if 'SST_CASUALTY|' not in line:
            continue
        head,found,body=line.partition(marker)
        header=_HEADER.fullmatch(head.strip()) if len(head)<=700 else None
        if not found or not header or line.count('SST_CASUALTY|')!=1 or len(body)>130:
            raise CasualtyError(f'Wrong run or malformed header at line {n}')
        fields=body.strip().split('|')
        if len(fields)!=3:
            raise CasualtyError(f'Invalid field count at line {n}')
        stamp,key,value=fields
        date=_date(stamp)
        if header[1] and _date(header[1])!=date:
            raise CasualtyError(f'Log date mismatch at line {n}')
        if key=='BEGIN':
            if frame is not None or value not in _KINDS or output and date<output[-1]['date']:
                raise CasualtyError(f'Unexpected event at line {n}')
            frame=dict(seq=len(output)+1,date=date,kind=value)
        elif frame is None or date!=frame['date']:
            raise CasualtyError(f'Missing or interrupted event at line {n}')
        elif key=='END':
            if value!=frame['kind']:
                raise CasualtyError(f'Conflicting event at line {n}')
            _validate(frame)
            output.append(frame)
            frame=None
        else:
            pos=len(frame)-3
            if pos>=len(_FIELDS) or key!=_FIELDS[pos].upper():
                raise CasualtyError(f'Missing or repeated field at line {n}')
            frame[_FIELDS[pos]]=value
    if frame is not None:
        raise CasualtyError('Truncated casualty event')
    return output


def summarize_casualty(rows) -> dict:
    """Pool a single run. Duplicate replay ordinals must agree byte for byte.

    Pair keys read VICTIM_BY_ACTOR. DIRECT = both ship scopes and their
    owner relationships checked. COUNTRY retains callback attribution only.
    The latter never contributes to direct ship kill totals.
    """
    seen={}
    ships,stations,battles={},{},{}
    for row in rows:
        _validate(row)
        seq=row['seq']
        if seq in seen:
            if row!=seen[seq]:
                raise CasualtyError('Conflicting replay ordinal')
            continue
        if seq!=len(seen)+1 or seen and row['date']<seen[len(seen)]['date']:
            raise CasualtyError('Missing or reversed replay ordinal')
        seen[seq]=dict(row)
        pair=row['victim']+'_BY_'+row['actor']
        if row['kind']=='SHIP':
            bucket=ships.setdefault(pair,dict(observed=0,by_size=Counter(),by_class=Counter(),
                     direct=Counter(),direct_sources=Counter(),country_only=Counter(),unknown=Counter()))
            bucket['observed']+=1
            size=row['victim_size']
            bucket['by_size'][size]+=1
            bucket['by_class'][row['victim_class']]+=1
            key={'DIRECT':'direct','COUNTRY':'country_only','UNKNOWN':'unknown'}[row['evidence']]
            bucket[key][size]+=1
            if key=='direct':
                bucket['direct_sources'][row['actor_size']]+=1
        elif row['kind']=='STARBASE':
            stations.setdefault(pair,Counter())[row['victim_size']]+=1
        else:
            classes=row['victim_class']+'_BY_'+row['actor_class']
            battles.setdefault(pair,Counter())[classes]+=1
    return dict(observations=len(seen),ship_losses=ships,starbase_events=stations,
                battle_events=battles,coverage_verified=False,individual_battles_linked=False)
