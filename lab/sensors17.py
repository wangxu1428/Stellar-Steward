"""Opt-in, non-identifying colony and country readings for short 4.6.2 experiments.

Call sstsense.1 from the private daily country event. Category probes can
overlap their parents and are witnesses, not additive accounting buckets.
"""
import re
from . import observer, program

_RESOURCES=('energy','minerals','food','consumer_goods','alloys','trade','unity','influence')
_CATEGORIES={
    'revenue':{
        'planet_jobs':_RESOURCES[:-1],
        'planet_farmers':('food',),'planet_technician':('energy',),
        'planet_civilians':('trade','unity'),'planet_traders':('trade',),
        'planet_miners':('minerals',),'station_gatherers':('minerals','energy'),
        'country_base':('influence','unity'),
    },
    'expenses':{
        'planet_pops':('food','consumer_goods','energy'),
        'pop_category_civilians':('food','consumer_goods'),
        'planet_jobs':('minerals','food','consumer_goods','energy'),
        'ships':('energy','alloys'),'stations':('energy',),
        'station_gatherers':('energy',),'station_researchers':('energy',),
        'planet_buildings':('energy',),'planet_districts':('energy',),
    },
}
_TYPES=('col_capital','col_capital_foundry','col_capital_factory','col_capital_trade',
        'col_capital_extraction','col_capital_hive')


def _complex(trigger,parameters):
    return ('complex_trigger_modifier = { trigger = '+trigger+
            ' parameters = { '+parameters+' } mode = add }')


def _definitions():
    country={'colonies':'add = trigger:num_owned_colonies'}
    for mode,categories in _CATEGORIES.items():
        for category,resources in categories.items():
            for r in resources:
                country[mode+'.'+category+'.'+r]=_complex(
                    'resource_'+mode+'_compare','resource = '+r+' category = '+category)
    colony={k:'add = trigger:'+k for k in (
        'pop_amount','planet_stability','num_unemployed','free_amenities','free_housing',
        'free_jobs','planet_crime','happiness_planet','organic_pops_last_month_growth',
        'artificial_pops_last_month_growth','num_uncleared_blockers')}
    colony['workforce']=_complex('count_owned_workforce','limit = { always = yes }')
    colony['capital']='modifier = { is_capital = yes add = 1 }'
    for kind in _TYPES:
        colony[kind]='modifier = { colony_type = '+kind+' add = 1 }'
    for mode in ('produces','upkeep'):
        for r in _RESOURCES[:-1]:
            colony[mode+'.'+r]=_complex('planet_resource_compare','resource = '+r+' type = '+mode)
    return {'country':country,'colony':colony}


def _prefix(tag):
    if not isinstance(tag,str) or not program._ID.fullmatch(tag):
        raise ValueError('Invalid sensor run id')
    return 'SSTSENSE|1|'+tag+'|'


def _dates(start,stop):
    if type(start)!=int or type(stop)!=int or not 0<=start<stop<=start+360:
        raise ValueError('Sensors require a short dated interval')
    return [d for d in range(start,stop+1) if d in (start,stop) or d%30 in (0,29)]


def sensor_files(tag,start,stop):
    prefix=_prefix(tag)
    checks=' '.join('days_passed = '+str(d) for d in _dates(start,stop))
    def log(key):
        return 'log = "'+prefix+'[GetDate]|'+key+'"'
    values,loc=[],[]
    rows={}
    for group,fields in _definitions().items():
        labels=[]
        for expression in fields.values():
            i=len(values)
            name='sstsense_probe_'+str(i)
            label='GetSstsense'+chr(97+i//26)+chr(97+i%26)
            values.append(name+' = { base = 0 '+expression+' }')
            loc.append('defined_text = { name = '+label+' value = value:'+name+' }')
            labels.append('|[This.'+label+']')
        rows[group]='\n'.join(log(group+str(i)+''.join(labels[i:i+6]))
                              for i in range(0,len(labels),6))
    body=f"""namespace = sstsense
country_event = {{
    id = sstsense.1
    is_triggered_only = yes
    hide_window = yes
    trigger = {{
        is_multiplayer = no is_ironman = no has_country_flag = sstlab_observed
        OR = {{ {checks} }}
    }}
    immediate = {{
        {log('BEGIN')}
        {rows['country']}
        every_owned_colony = {{
            {rows['colony']}
        }}
        {log('END')}
    }}
}}"""
    return {'events/sstlab_sensors.txt':body,
            'common/script_values/sstlab_sensors.txt':'\n'.join(values),
            'common/scripted_loc/sstlab_sensors.txt':'\n'.join(loc)}


_HEAD=re.compile(r'\[\d{2}:\d{2}:\d{2}\]\[[A-Za-z0-9_]+\.cpp:\d+\]: '
                 r'\[(\d{4}\.\d{1,2}\.\d{1,2})\] Log effect, file: '
                 r'events[/\\]sstlab_sensors\.txt line: \d+\.')


def parse_sensors(text,tag,start,stop):
    """Require a complete date series, including anonymous colony multiplicity."""
    prefix=_prefix(tag)
    def check(expr):
        if not expr:
            raise ValueError('Invalid, mixed or incomplete sensor series')
    rows=[]
    stamped=None
    for line in text.splitlines():
        if 'SSTSENSE|' not in line:
            continue
        i=line.index('SSTSENSE|')
        source=line[:i].strip()
        payload=line[i:].strip()
        if stamped is None:
            stamped=bool(source)
        check(bool(source)==stamped and payload.startswith(prefix))
        date,key,*args=payload[len(prefix):].split('|')
        date=observer._date(date)
        if stamped:
            header=_HEAD.fullmatch(source)
            check(header and observer._date(header[1])==date)
        rows.append((date,key,args))
    fields=_definitions()
    records=[]
    for when in _dates(start,stop):
        date=program.date(when)
        def pop(label):
            check(rows and rows[0][:2]==(date,label))
            return rows.pop(0)[2]
        def block(name):
            out={}
            keys=list(fields[name])
            for i in range(0,len(keys),6):
                values=list(map(observer._number,pop(name+str(i))))
                out.update(zip(keys[i:i+6],values,strict=True))
            return out
        check(not pop('BEGIN'))
        country=block('country')
        n=country['colonies']
        check(n.is_integer() and 0<=n<=len(rows))
        colonies=[block('colony') for _ in range(int(n))]
        check(not pop('END'))
        records.append(dict(date=date,country=country,colonies=colonies))
    check(not rows)
    return records
