"""Optional doctrine trials for the marked 4.6.2 Contingency lab only.

The effect changes one vanilla policy at most per invocation. It assumes the
parent's isolation checks and normal player baseline. No new definitions or
on_actions are needed. Record an independent control from the same starting
position. A policy change does not show that the fleet was refitted.
"""
from __future__ import annotations

import re


class DoctrineError(ValueError):
    """An invalid controller request or incomplete policy observation."""


# policy, vanilla option, before, expected after.
_TRIALS = {
    'shields':('defense_preference','shields_preference','unflagged','shields'),
    'barrage':('fleet_doctrine','barrage_fleet_doctrine','battleline','barrage'),
    'energy':('weapon_preference','weapon_preference_energy','explosive','energy'),
}
BRANCHES=tuple(_TRIALS)
_GATE=('is_multiplayer = no is_ironman = no is_country_type = default '
       'has_country_flag = sstlab_observed has_country_flag = sstlab_policy '
       'has_country_flag = sstlab_doctrine')
_SCENARIO=('is_difficulty = 6 is_crises_allowed = yes allowed_crisis_type = contingency '
           'check_galaxy_setup_value = { setting = crisis_strength_scale value = 25 } '
           'NOR = { allowed_crisis_type = all has_global_flag = ai_invasion_defeated }')
_WEAPONS=('energy','kinetic','explosive','strike_craft')
_ROLES=('spearhead','battleline','barrage','strike_wing','ambush','phalanx')
_PREFERENCES=('shields','armor')
_POST=('changed','locked','lawful')


def _marker(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',tag):
        raise DoctrineError('Invalid doctrine run tag')
    return 'SST_DOCTRINE|'+tag+'|'


def _tech(name):
    return 'has_technology = tech_'+name


def _anytech(*names):
    return 'OR = { '+' '.join(map(_tech,names))+' }'


def _unique(flags,chosen):
    # Multiple or contradictory flags do not authorize any change.
    others=' '.join(test for k,test in flags.items() if k!=chosen)
    return flags[chosen]+' NOR = { '+others+' }'


def _states(branch):
    if branch=='shields':
        # balanced_defenses clears both flags but exposes no independent
        # positive marker in policies/06_policies_fleets_and_starbases.txt.
        flags={k:'has_country_flag = preferred_defense_'+k for k in _PREFERENCES}
        return {**{k:_unique(flags,k) for k in flags},
                'unflagged':'NOR = { '+' '.join(flags.values())+' }'}
    if branch=='energy':
        flags={k:'has_country_flag = preferred_weapon_'+k for k in _WEAPONS}
        actual={k:'is_preferred_weapons = weapon_type_'+k for k in _WEAPONS}
    else:
        flags={k:'has_country_flag = preferred_fleet_doctrine_'+k for k in _ROLES}
        actual={k:'has_policy_flag = fleet_doctrine_'+k for k in _ROLES}
    return {k:_unique(flags,k)+' '+_unique(actual,k) for k in flags}


def _gates(branch):
    policy,option,source,target=_TRIALS[branch]
    states=_states(branch)
    gates=[
        ('scenario',_SCENARIO),
        ('unsettled','has_global_flag = game_started'),
        ('law','is_in_breach_of_any = no'),
        ('unsupported','uses_standard_ship_sizes = yes country_uses_bio_ships = no'),
        ('already','NOT = { AND = { '+states[target]+' } }'),
        ('preserve',states[source]),
    ]
    if branch=='shields':
        gates.extend([
            ('reactor',_anytech('antimatter_power','zero_point_power','dark_matter_power_core')),
            ('deflectors',_anytech('shields_4','shields_5','dark_matter_deflector','psionic_shield')),
            ('armor_advantage','NOR = { '+_tech('dragon_armor')+' '+_tech('archaeoarmor')+
             ' AND = { '+_tech('ship_armor_5')+' NOT = { '+
             _anytech('shields_5','dark_matter_deflector','psionic_shield')+' } } }'),
        ])
    elif branch=='barrage':
        weapons=_states('energy')
        gates.extend([
            ('hull',_tech('battleships')),
            ('long_range','OR = { AND = { '+weapons['energy']+' '+
             _anytech('arc_emitter_2','energy_lance_2')+' } AND = { '+
             weapons['kinetic']+' '+_tech('kinetic_artillery_2')+' } }'),
        ])
    else:
        # Explicit opt-in. Never override kinetic, strike craft, specialist
        # doctrines, or a mature explosive path. Eligibility for an emitter
        # alone does not guarantee any particular automatic design.
        gates.extend([
            ('artillery',_states('barrage')['barrage']),
            ('hull',_tech('battleships')),
            ('reactor',_anytech('zero_point_power','dark_matter_power_core')),
            ('emitter',_tech('arc_emitter_2')),
            ('advanced_explosives','NOT = { '+_anytech(
                'missiles_4','missiles_5','swarmer_missiles_1','swarmer_missiles_2',
                'torpedoes_2','torpedoes_3','archaeo_missiles','scourge_missile_1')+' }'),
        ])
    gates.extend([
        ('cooldown_or_locked','can_change_policy = '+policy),
        ('unavailable','can_set_policy = { policy = '+policy+' option = '+option+' }'),
    ])
    return gates


def doctrine_effect(tag: str, branch: str='shields') -> str:
    """Embed in the observed country event *before* its progress checkpoint.

    Only one branch is allowed per run. Absent authorization is silent, even
    for the log. The caller must never infer an executed policy from silence.
    """
    if not isinstance(branch,str) or branch not in _TRIALS:
        raise DoctrineError('Unknown doctrine trial')
    prefix=_marker(tag)
    policy,option,_,_=_TRIALS[branch]
    def log(body):
        return 'log = "'+prefix+body+'"'
    def snapshot(phase):
        lines=[]
        for state,test in _states(branch).items():
            key='else_if' if lines else 'if'
            lines.append(key+' = { limit = { '+test+' } '+log(phase+'|'+state)+' }')
        lines.append('else = { '+log(phase+'|unknown')+' }')
        return lines
    out=['if = {','limit = { '+_GATE+' }',
         log('BEGIN|[GetDate]|1|'+branch+'|'+policy+'|'+option),*snapshot('BEFORE')]
    for i,(reason,test) in enumerate(_gates(branch)):
        # A compound prerequisite must fail as a whole. Explicit AND avoids
        # relying on the engine's implicit NOT grouping convention.
        key='else_if' if i else 'if'
        out.extend([key+' = {','    limit = { NOT = { AND = { '+test+' } } }',
                    '    '+log('SKIP|'+reason),'}'])
    # None of the three vanilla options defines in_breach_of. Recheck current
    # law on both sides, keep the game's normal cooldown and never retry here.
    out.extend(['else = {','    '+log('APPLY'),
                '    set_policy = { policy = '+policy+' option = '+option+' cooldown = yes }'])
    for key,test in [('changed','last_changed_policy = '+policy),
                     ('locked','NOT = { can_change_policy = '+policy+' }'),
                     ('lawful','is_in_breach_of_any = no')]:
        out.append('    if = { limit = { '+test+' } '+log('POST|'+key+'|1')+
                   ' } else = { '+log('POST|'+key+'|0')+' }')
    out.extend(['}',*snapshot('AFTER'),log('END|[GetDate]')])
    return '\n    '.join(out)+'\n}\n'


_HEADER=re.compile(
    r'(?:\[[^\[\]\r\n]{1,100}\]\s*:?\s*){0,4}?'
    r'(?:\[([0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2})\] Log effect, file: [A-Za-z0-9_./\\ -]{1,180} line: [0-9]{1,9}\.)?')


def _date(raw):
    if not re.fullmatch(r'[0-9]{4}\.[0-9]{1,2}\.[0-9]{1,2}',raw):
        raise DoctrineError('Malformed doctrine date')
    y,m,d=map(int,raw.split('.'))
    if not y or not 1<=m<=12 or not 1<=d<=30:
        raise DoctrineError('Invalid doctrine date')
    return f'{y:04d}.{m:02d}.{d:02d}'


def _summarize(tag,date,branch,before,after,skip,post):
    policy,option,source,target=_TRIALS[branch]
    attempted=skip is None
    if attempted:
        if before!=source:raise DoctrineError('Invalid doctrine change origin')
        if post['lawful'] and post['locked'] and post['changed'] and after==target:
            status,reason='executed','confirmed'
        else:
            status='unknown'
            reason=next((k+'_unconfirmed' for k in _POST if not post[k]),'target_unconfirmed')
    else:
        if before!=after:
            status,reason='unknown','unexpected_transition'
        elif before=='unknown' and skip=='preserve':
            status,reason='unknown','unidentified'
        else:
            status,reason=('unknown' if skip=='unsettled' else 'skipped'),skip
    return dict(tag=tag,date=date,branch=branch,status=status,reason=reason,
                policy=policy,option=option,before=before,after=after,attempted=attempted,
                cooldown_requested=attempted,cooldown=post.get('locked'),
                after_lawful=post.get('lawful'),last_change_matches=post.get('changed'))


def parse_doctrine_series(text: str, tag: str) -> list[dict]:
    """Strict single-branch history. No matching frames means no evidence."""
    prefix=_marker(tag)
    if not isinstance(text,str):raise DoctrineError('Decoded log text required')
    series=[]
    date=None
    expected='BEGIN'
    for line in text.lstrip('\ufeff').splitlines():
        if prefix not in line:continue
        head,_,raw=line.partition(prefix)
        if len(head)>700 or len(raw)>256 or line.count('SST_DOCTRINE|')!=1:
            raise DoctrineError('Bad doctrine record')
        match=_HEADER.fullmatch(head.strip())
        if not match:raise DoctrineError('Invalid doctrine header')
        kind,*fields=raw.strip().split('|')
        if kind not in expected.split('/'):raise DoctrineError('Out-of-phase doctrine record')
        if kind=='BEGIN':
            if len(fields)!=5 or fields[1]!='1' or fields[2] not in _TRIALS:
                raise DoctrineError('Invalid doctrine metadata')
            date,branch=_date(fields[0]),fields[2]
            if tuple(fields[3:])!=_TRIALS[branch][:2]:
                raise DoctrineError('Incorrect doctrine policy or option')
            if series and (date<=series[-1]['date'] or branch!=series[-1]['branch']):
                raise DoctrineError('Repeated date or changed doctrine branch')
            skip,post=None,{}
            expected='BEFORE'
        if match[1] and _date(match[1])!=date:raise DoctrineError('Inconsistent doctrine date')
        if kind in ('BEFORE','AFTER'):
            if len(fields)!=1 or fields[0] not in (*_states(branch),'unknown'):
                raise DoctrineError('Invalid preference state')
            if kind=='BEFORE':
                before=fields[0]
                expected='SKIP/APPLY'
            else:
                after=fields[0]
                expected='END'
        elif kind=='SKIP':
            if len(fields)!=1 or fields[0] not in dict(_gates(branch)):
                raise DoctrineError('Invalid skip reason')
            skip=fields[0]
            expected='AFTER'
        elif kind=='APPLY':
            if fields:raise DoctrineError('Invalid policy attempt')
            expected='POST'
        elif kind=='POST':
            if len(fields)!=2 or fields[0]!=_POST[len(post)] or fields[1] not in ('0','1'):
                raise DoctrineError('Invalid postcondition')
            post[fields[0]]=fields[1]=='1'
            expected='AFTER' if len(post)==len(_POST) else 'POST'
        elif kind=='END':
            if len(fields)!=1 or _date(fields[0])!=date:
                raise DoctrineError('Invalid doctrine end')
            series.append(_summarize(tag,date,branch,before,after,skip,post))
            date=None
            expected='BEGIN'
    if date is not None:raise DoctrineError('Truncated doctrine record')
    return series
