"""Exercise generated hook scopes with synthetic combat, no game or files."""
from __future__ import annotations

import json
import re
import unittest

from lab import casualty as c
from lab.test_attrition import _nodes


TAG='probe01'
FILES=c.casualty_files(TAG)
EVENTS=FILES['events/sstlab_casualty.txt']
HOOKS=FILES['common/on_actions/sstlab_casualty.txt']
SCRIPT={dict(event)['id']:dict(event) for k,event in _nodes(EVENTS) if k!='namespace'}
PLAYER=dict(flags=['sstlab_observed'],type='default',ai=True)
CRISIS=dict(flags=[],type='ai_empire',ai=True)
AI=dict(flags=[],type='default',ai=True)
OTHER=dict(flags=[],type='default',ai=False)


def fleet(owner,cls='military',mobile=True):
    return dict(owner=owner,cls='shipclass_'+cls,mobile=mobile)


def hull(owner,size,cls='military',mobile=True):
    return dict(owner=owner,size=size,cls='shipclass_'+cls,fleet=fleet(owner,cls,mobile))


def fire(hook,root,other,one=None,two=None,*,armed=True,multi=False,iron=False,date='2250.6.2'):
    """Read-only evaluator for the actual generated event. From scopes are fixed."""
    events=re.search(r'^on_'+hook+r' = \{ events = \{ ([^}]+) \}',HOOKS,re.M)[1].split()
    assert len(events)==1
    script=SCRIPT[events[0]]
    scopes={'root':root,'from':other,'fromfrom':one,'fromfromfrom':two}
    def ref(ctx,key):
        if key in scopes:
            return scopes[key]
        if key=='from.owner':
            return other and other.get('owner')
        if key in ('owner','fleet'):
            return ctx.get(key)
        raise AssertionError(key)
    def cond(ctx,k,v):
        if k=='OR':
            return any(cond(ctx,*child) for child in v)
        if k=='AND':
            return all(cond(ctx,*child) for child in v)
        if k=='exists':
            return ref(ctx,v) is not None
        if k=='has_country_flag':
            return v in ctx.get('flags',[])
        if k=='has_global_flag':
            assert v=='sstcr_armed'
            return armed
        if k=='is_owned_by':
            return ctx.get('owner') is ref(ctx,v)
        if k in ('is_multiplayer','is_ironman','is_ai','is_mobile'):
            flag={'is_multiplayer':multi,'is_ironman':iron,'is_ai':ctx.get('ai'),'is_mobile':ctx.get('mobile')}[k]
            assert type(flag) is bool
            return flag==(v=='yes')
        if k in ('is_country_type','is_ship_size','is_ship_class'):
            return ctx[{'is_country_type':'type','is_ship_size':'size','is_ship_class':'cls'}[k]]==v
        child=ref(ctx,k)
        assert child is not None,k
        return all(cond(child,*row) for row in v)
    lines=[]
    def execute(ctx,body):
        taken=None
        for k,v in body:
            if k=='limit':
                continue
            if k=='log':
                message=v.strip('"').replace('[GetDate]',date)
                lines.append('[01:23:45][game.cpp:1]: ['+date+'] Log effect, file: events/sstlab_casualty.txt line: 7. '+message)
            elif k in ('if','else_if','else'):
                if k=='if':
                    taken=False
                assert taken is not None
                if not taken and (k=='else' or all(cond(ctx,*row) for row in dict(v)['limit'])):
                    taken=True
                    execute(ctx,v)
            else:
                child=ref(ctx,k)
                assert child is not None,k
                execute(child,v)
    if all(cond(root,*row) for row in script['trigger']):
        execute(root,script['immediate'])
    return '\n'.join(lines)


def loss(victim=PLAYER,actor=CRISIS,**options):
    return fire('ship_destroyed_victim',victim,actor,
                options.pop('one',hull(victim,'corvette')),
                options.pop('two',hull(actor,'large_ship_ai')),**options)


def parse(text):
    return c.parse_casualty(text,TAG)


def sourced(text,kind='SHIP'):
    """Replace synthetic test addresses with the emitting lines of the hook."""
    active=None
    lines={}
    for num,line in enumerate(EVENTS.splitlines(),1):
        match=re.search(r'\[GetDate\]\|(\w+\|\w+)"',line)
        if match:
            tail=match[1]
            if tail.startswith('BEGIN|'):
                active=tail.split('|')[1]
            if active==kind:
                lines.setdefault(tail,num)
    return '\n'.join(line.replace('line: 7.',f'line: {lines[line.split("|",4)[-1]]}.')
                     for line in text.splitlines())


class CasualtyTests(unittest.TestCase):
    def test_daily_log_suppression_preserves_unpaired_fields(self):
        # Reduced from a transport loss followed by another attack on the
        # same day. Only the new attacker size reached game.log.
        first=sourced(loss(PLAYER,AI,one=hull(PLAYER,'transport','transport'),
                           two=hull(AI,'destroyer')))
        tail=sourced(loss(PLAYER,AI,two=hull(AI,'corvette'))).splitlines()[6]
        station=sourced(fire('starbase_destroyed',hull(CRISIS,'starbase_ai','starbase'),
                            fleet(PLAYER)),'STARBASE')
        batch='\n'.join([first,station,tail])
        rows=parse(batch)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['unpaired'][0]['value'],'corvette')
        data=c.summarize_casualty(json.loads(json.dumps(rows+rows)))
        self.assertEqual(data['unpaired_fields'],{'SHIP':{'ACTOR_SIZE':1}})
        self.assertEqual(data['observations'],2)
        self.assertEqual(data['ship_losses']['PLAYER_BY_AI']['direct_sources'],{'destroyer':1})
        self.assertFalse(data['coverage_verified'])
        for bad in (tail,station+'\n'+tail,batch+'\n'+tail,first+'\n'+first.splitlines()[6],
                    batch.replace('ACTOR_SIZE|corvette','ACTOR_SIZE|destroyer'),
                    first+'\n'+tail.replace('2250.6.2','2250.6.3'),
                    first+'\n'+loss().splitlines()[6],
                    batch+'\n'+first.splitlines()[-1],
                    first+'\n'+sourced(loss(two=None)).splitlines()[7]):
            with self.assertRaises(c.CasualtyError):
                parse(bad)
        rows[0]['unpaired'][0]['value']='wrong'
        with self.assertRaises(c.CasualtyError):
            c.summarize_casualty(rows)

    def test_read_only_anonymous(self):
        self.assertEqual(len(SCRIPT),3)
        self.assertEqual(HOOKS.count('ship_destroyed_victim'),1)
        self.assertNotIn('_perp',HOOKS)
        self.assertNotIn('damage_taken',HOOKS)
        self.assertEqual(set(re.findall(r'\[[^]]+\]',EVENTS)),{'[GetDate]'})
        self.assertNotRegex(EVENTS,r'\b(add_|set_|change_|clear_|remove_|destroy_|every_|save_|create_|random_|give_)')
        for tag in ('','a"','a|b','[GetDate]','../p','x\nlog','测','a'*97,None):
            with self.assertRaises(c.CasualtyError):
                c.casualty_files(tag)
        self.assertEqual(parse('ordinary unrelated game event'),[])
        self.assertFalse(c.summarize_casualty([])['coverage_verified'])
        for kw in (dict(multi=True),dict(iron=True)):
            self.assertFalse(loss(**kw))
        self.assertFalse(loss(AI,OTHER))
        self.assertFalse(loss(CRISIS,AI,armed=False))
        self.assertFalse(loss(AI,CRISIS,armed=False))

    def test_same_day_identical_hulls_and_replay(self):
        batch='\n'.join([loss()]*8)
        # Simulate adjacent equal-line suppression, including frame boundaries.
        lines=[]
        for line in batch.splitlines():
            if not lines or line!=lines[-1]:lines.append(line)
        rows=parse('\n'.join(lines))
        self.assertEqual([r['seq'] for r in rows],list(range(1,9)))
        self.assertEqual({r['date'] for r in rows},{'2250.06.02'})
        summary=c.summarize_casualty(rows+rows+rows[:3])
        self.assertEqual(summary['observations'],8)
        data=summary['ship_losses']['PLAYER_BY_CONTINGENCY']
        self.assertEqual(data['direct'],{'corvette':8})
        self.assertEqual(data['by_class'],{'MOBILE':8})
        self.assertEqual(data['direct_sources'],{'large_ship_ai':8})
        self.assertFalse(summary['individual_battles_linked'])
        self.assertNotIn(TAG,json.dumps(summary))
        for invalid in (rows[1:],rows[:3]+rows[4:],rows+[rows[0]|dict(actor='AI')],
                        rows+[rows[0]|dict(seq=True)],rows+[rows[0]|dict(name='unwanted')]):
            with self.assertRaises(c.CasualtyError):
                c.summarize_casualty(invalid)

    def test_all_sides(self):
        first=hull(CRISIS,'small_ship_ai')
        second=hull(CRISIS,'large_ship_ai')
        player=hull(PLAYER,'mauler_stage_2')
        ai=hull(AI,'titan')
        records=parse('\n'.join((
            loss(),loss(CRISIS,PLAYER,one=first,two=player),
            loss(CRISIS,AI,one=second,two=ai),
            loss(AI,CRISIS,one=ai,two=second),
            loss(AI,PLAYER,one=ai,two=player,armed=False),
            loss(PLAYER,AI,one=player,two=ai,armed=False),
            loss(PLAYER,OTHER,one=player,two=hull(OTHER,'custom_hull'),armed=False))))
        data=c.summarize_casualty(records)['ship_losses']
        self.assertEqual(len(data),7)
        self.assertEqual(data['CONTINGENCY_BY_PLAYER']['direct'],{'small_ship_ai':1})
        self.assertEqual(data['CONTINGENCY_BY_AI']['direct'],{'large_ship_ai':1})
        self.assertEqual(data['AI_BY_CONTINGENCY']['by_size'],{'titan':1})
        self.assertEqual(data['PLAYER_BY_AI']['by_size'],{'mauler_stage_2':1})
        self.assertEqual(data['AI_BY_PLAYER']['direct_sources'],{'mauler_stage_2':1})
        self.assertEqual(data['PLAYER_BY_OTHER']['direct_sources'],{'OTHER':1})

    def test_missing_ship_or_owner(self):
        no_fleet=hull(PLAYER,'destroyer')
        no_fleet.pop('fleet')
        rows=parse('\n'.join((loss(two=None),loss(one=None),loss(actor=None,two=None),
             loss(two=hull(OTHER,'frigate')),loss(one=no_fleet),loss(CRISIS,None,one=hull(CRISIS,'core_ai','military_station'),two=None))))
        data=c.summarize_casualty(rows)['ship_losses']
        self.assertEqual([row['evidence'] for row in rows],
            ['COUNTRY','COUNTRY','UNKNOWN','COUNTRY','DIRECT','UNKNOWN'])
        self.assertEqual(rows[4]['victim_class'],'MILITARY')
        self.assertEqual(data['PLAYER_BY_CONTINGENCY']['direct'],{'destroyer':1})
        self.assertEqual(data['PLAYER_BY_CONTINGENCY']['country_only'],{'corvette':2,'UNKNOWN':1})
        self.assertEqual(data['CONTINGENCY_BY_UNKNOWN']['unknown'],{'core_ai':1})
        self.assertFalse(data['PLAYER_BY_UNKNOWN']['direct'])

    def test_starbase_is_not_an_extra_ship(self):
        station=hull(CRISIS,'starbase_ai','starbase',False)
        killer=hull(PLAYER,'battleship')
        records=parse('\n'.join((
            loss(CRISIS,PLAYER,one=station,two=killer),
            fire('starbase_destroyed',station,fleet(PLAYER)),
            loss(CRISIS,PLAYER,one=hull(CRISIS,'final_core_ai','military_station',False),two=killer),
            fire('starbase_destroyed',dict(size='starbase_outpost'),fleet(CRISIS)))))
        summary=c.summarize_casualty(records)
        data=summary['ship_losses']['CONTINGENCY_BY_PLAYER']
        self.assertEqual(data['observed'],2)
        self.assertEqual(data['by_class'],{'STARBASE':1,'PLATFORM':1})
        self.assertEqual(summary['starbase_events']['CONTINGENCY_BY_PLAYER'],{'starbase_ai':1})
        self.assertEqual(summary['starbase_events']['UNKNOWN_BY_CONTINGENCY'],{'starbase_outpost':1})

    def test_battle_classes_separate_from_casualties(self):
        ship=fleet(PLAYER)
        station=fleet(PLAYER,'starbase',False)
        enemy=fleet(CRISIS)
        self.assertFalse(fire('space_battle_over',AI,CRISIS,fleet(AI),enemy))
        rows=parse('\n'.join((fire('space_battle_over',CRISIS,PLAYER,enemy,station),
              fire('space_battle_over',CRISIS,PLAYER,enemy,None),
              fire('space_battle_over',CRISIS,PLAYER,enemy,ship),
              fire('space_battle_over',PLAYER,CRISIS,ship,enemy),loss())))
        summary=c.summarize_casualty(rows)
        self.assertEqual(summary['ship_losses']['PLAYER_BY_CONTINGENCY']['observed'],1)
        self.assertEqual(summary['battle_events']['PLAYER_BY_CONTINGENCY'],
                         {'STARBASE_BY_MOBILE':1,'UNKNOWN_BY_MOBILE':1,'MOBILE_BY_MOBILE':1})
        self.assertEqual(summary['battle_events']['CONTINGENCY_BY_PLAYER'],{'MOBILE_BY_MOBILE':1})

    def test_invalid_or_incomplete_frame(self):
        text=loss()
        lines=text.splitlines()
        for invalid in (text.replace(TAG,'another'),text.replace('2250.6.2','2250.13.2'),
                        text.replace('[2250.6.2]','[2250.6.1]'),text.replace('|END|SHIP','|END|BATTLE'),
                        text.replace('|ACTOR|CONTINGENCY','|ACTOR|UnknownName'),
                        text.replace('|VICTIM_SIZE|corvette','|VICTIM_SIZE|../data'),
                        text.replace('|VICTIM_CLASS|MOBILE','|VICTIM_CLASS|UNKNOWN'),
                        text.replace('|ACTOR|CONTINGENCY','|ACTOR|UNKNOWN'),
                        '\n'.join(lines[:3]+lines[4:]),'\n'.join(lines[:3]+lines[2:]),
                        '\n'.join(lines[:-1]),'\n'.join(lines[1:]),lines[0]+'\n'+text,
                        text+'\n'+loss(date='2250.6.1'),text.replace('|BEGIN|','|BEGIN|SST_CASUALTY|'),None):
            with self.assertRaises(c.CasualtyError):
                parse(invalid)


if __name__=='__main__':
    unittest.main()
