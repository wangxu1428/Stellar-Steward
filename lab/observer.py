"""Standalone Stellaris 4.6 observer. Never installs, launches or loads a save.

Build into an isolated test profile's mod directory. Enable only this observer
alongside the scenario under test. Manual console sample: event sstobs.1
The country pulse is a sampling point, not evidence of a completed settlement.
Compare successive stock differences against both adjacent flow observations.
"""
from pathlib import Path
import math
import re


MOD_KEY = 'stellar_steward_observer'
MANUAL_COMMAND = 'event sstobs.1'
MARKET_RESOURCES = ('energy','minerals','food','consumer_goods','alloys',
                    'volatile_motes','exotic_gases','rare_crystals',
                    'sr_living_metal','sr_zro','sr_dark_matter')
RESOURCES = MARKET_RESOURCES + ('trade','unity','influence')
_FIELDS = {'stock':'resource_stockpile_compare','net':'resource_income_compare',
           'revenue':'resource_revenue_compare','expenses':'resource_expenses_compare'}
_HEADER = '# SSTOBS standalone laboratory observer\n'
_VARS = tuple('sstobs_buffer_'+str(n) for n in range(4))


def _check_id(run_id):
    if not isinstance(run_id,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}',run_id):
        raise ValueError('Invalid observer run_id')


def _values(probe_sell):
    # 4.6.2 script_values/00_script_values.txt:573, 07_script_values_shroud.txt:609-644,
    # 08_script_values_nomads.txt:900-950. Read each output directly, never derive
    # stock changes from a budget row, nor local net as revenue minus expenses.
    values={'cal':'base = 12.5','days':'base = 0 add = trigger:days_passed',
            'size':'base = 0 add = trigger:empire_size',
            'colonies':'base = 0 add = trigger:num_owned_planets'}
    def complex_value(trigger,params):
        return ('base = 0 complex_trigger_modifier = { trigger = '+trigger+
                ' parameters = { '+params+' } mode = add }')
    for name in RESOURCES:
        for key,trigger in _FIELDS.items():
            values[key+'_'+name]=complex_value(trigger,'resource = '+name)
    for name in MARKET_RESOURCES:
        for side in (('buy','sell') if probe_sell else ('buy',)):
            # market_buy occurs in vanilla. market_sell is an experimental
            # probe. No mirror-price or fee assumption fills a missing quote.
            values[side+'_'+name]=complex_value('market_resource_price',
                'resource = '+name+' amount = 1 trade_type = market_'+side)
    return values


def _event(number,source,run_id,use_variables,probe_sell):
    prefix=f'SSTOBS|1|{run_id}|{source}|'
    def log(row):
        return 'log = "'+prefix+row+'"'
    def row(label,*fields):
        before,after,cols=[],[],[]
        for i,field in enumerate(fields):
            if field is None:
                cols.append('NA')
            elif use_variables:
                before.append('set_variable = { which = '+_VARS[i]+' value = value:sstobs_'+field+' }')
                cols.append('[This.'+_VARS[i]+']')
                after.append('clear_variable = '+_VARS[i])
            else:
                cols.append('[This.scriptval__sstobs_'+field+']')
        return '\n'.join(before+[log(label+'|'+'|'.join(cols))]+after)
    statements=[log('BEGIN|[GetDate]'),row('CAL','cal','days'),row('META','size','colonies')]
    statements.extend(row('R|'+r,*(key+'_'+r for key in _FIELDS)) for r in RESOURCES)
    for r in MARKET_RESOURCES:
        price=row('P|'+r,'buy_'+r,'sell_'+r if probe_sell else None)
        unavailable=log('P|'+r+'|NA|NA')
        statements.append('if = { limit = { can_buy_on_market = '+r+' } '+price+
                          ' } else = { '+unavailable+' }')
    statements.append(log('END'))
    body='\n'.join(statements)
    if use_variables:
        # Do not clobber a pre-existing variable even in the fallback mode.
        reserved=' '.join('is_variable_set = '+var for var in _VARS)
        body=('if = { limit = { OR = { '+reserved+' } } '+log('ERROR|reserved_variable')+
              ' } else = {\n'+body+'\n}')
    return ('country_event = {\n    id = sstobs.'+str(number)+
            '\n    is_triggered_only = yes\n    hide_window = yes\n'
            '    trigger = { is_ai = no }\n    immediate = {\n'
            '        if = { limit = { is_ai = no }\n            '+
            body.replace('\n','\n            ')+'\n        }\n    }\n}')


def build_observer(dest: Path, *, automatic=True, run_id='lab', on_start=False,
                   use_variables=False, probe_sell=True) -> Path:
    """Generate a separate mod under dest and return its inner directory.

    automatic enables on_monthly_pulse_country. on_start optionally adds a
    baseline at on_game_start_country. Neither callback assumes budget timing.
    Default interpolation is read-only. use_variables explicitly opts into
    transient, guarded, same-event variables for builds lacking scripted loc.
    Disable probe_sell if the engine does not support the experimental sell enum.
    """
    _check_id(run_id)
    dest=Path(dest)
    folder=dest/MOD_KEY
    desc=('version="1.0.0"\nname="Stellar Steward Laboratory Observer"\n'
          'tags={ "Utilities" }\nsupported_version="4.6.*"')
    values=_values(probe_sell)
    events=['namespace = sstobs',_event(1,'manual',run_id,use_variables,probe_sell)]
    hooks=[]
    for enabled,number,source,action in ((automatic,2,'pulse','on_monthly_pulse_country'),
                                         (on_start,3,'start','on_game_start_country')):
        if enabled:
            events.append(_event(number,source,run_id,use_variables,probe_sell))
            hooks.append(action+' = { events = { sstobs.'+str(number)+' } }')
    files={
        folder/'descriptor.mod':desc,
        folder/'common/script_values/sstobs_values.txt':
            '\n'.join('sstobs_'+k+' = { '+v+' }' for k,v in values.items()),
        folder/'events/sstobs_events.txt':'\n\n'.join(events),
        dest/(MOD_KEY+'.mod'):desc+'\npath="mod/'+MOD_KEY+'"',
    }
    # See common/scripted_loc/08_scripted_loc_paragon.txt:1985-2000.
    loc=folder/'common/scripted_loc/sstobs_numbers.txt'
    if not use_variables or loc.exists():
        files[loc]='' if use_variables else '\n'.join(
            'defined_text = { name = scriptval__sstobs_'+k+' value = value:sstobs_'+k+' }' for k in values)
    actions=folder/'common/on_actions/sstobs_monthly.txt'
    if hooks or actions.exists():
        files[actions]='\n'.join(hooks)
    for path in files:
        if not path.resolve().is_relative_to(dest.resolve()) or path.is_symlink():
            raise ValueError('Observer output is outside its isolated destination')
        if path.exists() and not path.read_text(encoding='utf-8').startswith(_HEADER):
            raise FileExistsError(f'Refusing to replace an unrelated file: {path}')
    for path,content in files.items():
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(_HEADER+content+'\n',encoding='utf-8',newline='\n')
    return folder


class ObservationError(ValueError):
    """Malformed, mismatched or incomplete log sample."""


def _number(token):
    if not re.fullmatch(r'[+-]?[0-9]+(?:\.[0-9]+)?',token):
        raise ObservationError(f'Unknown numeric value {token!r}')
    value=float(token)
    if not math.isfinite(value) or abs(value)>=2**53:
        raise ObservationError('Non-finite or out-of-range observer value')
    return value


def _date(token):
    match=re.fullmatch(r'([0-9]{4,})[.\/-]([0-9]{1,2})[.\/-]([0-9]{1,2})',token)
    if not match or not 1<=int(match[2])<=12 or not 1<=int(match[3])<=30:
        raise ObservationError(f'Unknown game date {token!r}')
    return f'{match[1]}.{int(match[2]):02d}.{int(match[3]):02d}'


def _quote(token):
    if token=='NA':return None
    value=_number(token)
    return value if value>0 else None


def parse_log(text: str, run_id: str) -> list[dict]:
    """Strictly decode one run from game.log. Ignore unrelated game chatter.

    Supply only the part of game.log belonging to this single-player run.
    Incomplete records, substitutions left unrendered, and mixed runs fail.
    Positive prices are probe readings, not proof a trade is executable.
    """
    _check_id(run_id)
    expected=[('BEGIN',None),('CAL',None),('META',None)]
    expected+=[('R',name) for name in RESOURCES]+[('P',name) for name in MARKET_RESOURCES]+[('END',None)]
    result=[]
    index=0
    frame=None
    for line_no,line in enumerate(text.splitlines(),1):
        if 'SSTOBS|' not in line:continue
        if line.count('SSTOBS|')!=1:
            raise ObservationError(f'Multiple observer records at line {line_no}')
        fields=line.split('SSTOBS|',1)[1].strip().split('|')
        if len(fields)<4 or fields[0]!='1' or fields[1]!=run_id:
            raise ObservationError(f'Wrong version, run_id or incomplete header at line {line_no}')
        source,kind=fields[2:4]
        data=fields[4:]
        if source not in ('manual','pulse','start') or frame is not None and source!=frame['source']:
            raise ObservationError(f'Mismatched observer source at line {line_no}')
        if (kind,data[0] if data and kind in ('R','P') else None)!=expected[index]:
            raise ObservationError(f'Out of order at line {line_no}, expected {expected[index]}')
        if len(data)!={'BEGIN':1,'CAL':2,'META':2,'R':5,'P':3,'END':0}[kind]:
            raise ObservationError(f'Invalid field count at line {line_no}')
        if kind=='BEGIN':
            frame=dict(date=_date(data[0]),source=source,resources={},prices={},meta={})
        elif kind=='CAL':
            cal,day=map(_number,data)
            if cal!=12.5 or day<0 or not day.is_integer():
                raise ObservationError(f'Failed numeric calibration or day at line {line_no}')
            frame['days_passed']=int(day)
        elif kind=='META':
            size,colony=map(_number,data)
            if size<0 or colony<0 or not colony.is_integer():
                raise ObservationError(f'Invalid empire statistics at line {line_no}')
            frame['meta']=dict(size=size,colonies=int(colony))
        elif kind=='R':
            frame['resources'][data[0]]=dict(zip(_FIELDS,map(_number,data[1:])))
        elif kind=='P':
            frame['prices'][data[0]]=dict(buy=_quote(data[1]),sell=_quote(data[2]))
        else:
            result.append(frame)
            frame=None
            index=0
            continue
        index+=1
    if frame is not None:raise ObservationError('Incomplete observer frame at end of log')
    if not result:raise ObservationError('No observer samples for this run')
    return result
