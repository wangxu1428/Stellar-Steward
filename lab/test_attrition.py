"""Generate and evaluate the attrition triggers against synthetic OA scopes."""
import re
import unittest

if __package__:
    from . import attrition as at
else:
    import attrition as at


def _nodes(source):
    tokens=iter(re.findall(r'"[^"]*"|[{}=]|[^\s{}=]+',source))
    def group():
        result=[]
        for k in tokens:
            if k=='}':break
            if next(tokens)!='=':raise AssertionError(k)
            v=next(tokens)
            result.append((k,group() if v=='{' else v))
        return result
    return group()


def _fire(hook,root,*,old=None,other=None,multi='no',ironman='no'):
    """From is 'other', FromFrom is 'old'. Recognize only read-only statements."""
    files=at.attrition_files('gai')
    body=files['events/sstlab_attrition.txt']
    hooks=files['common/on_actions/sstlab_attrition.txt']
    ids=re.search(r'^on_'+hook+r' = \{ events = \{ ([^}]+) \}',hooks,re.M)[1].split()
    def check(node,ctx):
        key,value=node
        if key=='OR':return any(check(row,ctx) for row in value)
        if key=='AND':return all(check(row,ctx) for row in value)
        if key=='NOT':return not check(value[0],ctx)
        if key in ('from','fromfrom','owner'):
            child=ctx[key]
            return all(check(row,child) for row in value)
        if key=='exists':return ctx.get(value) is not None
        if key=='is_multiplayer':return multi==value
        if key=='is_ironman':return ironman==value
        if key=='has_country_flag':return value in ctx.get('flags',())
        if key=='any_situation':
            return any(all(check(row,s) for row in value) for s in ctx.get('situations',()))
        if key=='is_situation_type':return ctx['type']==value
        raise AssertionError(key)
    observed=[]
    def execute(commands,ctx):
        for k,v in commands:
            if k=='log':
                line=v.strip('"').replace('[GetDate]','2233.4.9')
                observed.extend(at.parse_attrition(line,'gai'))
            elif k=='if':
                limit,*rest=v
                if limit[0]!='limit':raise AssertionError(limit)
                if all(check(row,ctx) for row in limit[1]):execute(rest,ctx)
            else:
                raise AssertionError(f'Non-log effect {k}')
    ctx={**root,'from':other,'fromfrom':old}
    for scope,event in _nodes(body):
        if scope=='namespace':continue
        if scope not in ('carrier_event','country_event'):raise AssertionError(scope)
        event=dict(event)
        if event['id'] in ids and all(check(row,ctx) for row in event['trigger']):
            execute(event['immediate'],ctx)
    return [x['kind'] for x in observed]


ME={'flags':{'sstlab_observed'}}
OTHER={'flags':set()}


class AttritionTests(unittest.TestCase):
    def test_terminal_is_only_original_country(self):
        self.assertEqual(_fire('country_destroyed',ME),['END_LOSS'])
        self.assertEqual(_fire('country_destroyed',OTHER,other=ME),[])
        self.assertEqual(_fire('country_destroyed',ME,multi='yes'),[])
        self.assertEqual(_fire('country_destroyed',ME,ironman='yes'),[])
        self.assertEqual(_fire('becoming_subject',ME,other=OTHER),['BECAME_SUBJECT'])
        self.assertEqual(_fire('becoming_subject',OTHER,other=ME),[])
        self.assertEqual(_fire('subject_integrated',OTHER,other=ME),['INTEGRATED_BY_OVERLORD'])
        self.assertEqual(_fire('released_as_vassal',OTHER,other=ME),['SECTOR_RELEASED_AS_VASSAL'])
        self.assertEqual(_fire('country_released_in_war',OTHER,old=ME),['TERRITORY_RELEASED_IN_WAR'])

    def test_transfer_direction_and_duplicate_conquest_observation(self):
        self.assertEqual(_fire('colony_transfer',{},other=OTHER,old=ME),['TRANSFER_OUT'])
        self.assertEqual(_fire('colony_conquer',{},other=OTHER,old=ME),['CONQUERED_FROM_US'])
        self.assertEqual(_fire('colony_transfer',{},other=ME,old=OTHER),['TRANSFER_IN'])
        self.assertEqual(_fire('colony_conquer',{},other=ME,old=OTHER),['CONQUERED_BY_US'])
        self.assertEqual(_fire('colony_transfer',{},other=ME),['NEW_OWNERSHIP'])
        self.assertEqual(_fire('colony_transfer',{},other=OTHER,old=OTHER),[])
        self.assertEqual(_fire('colony_transfer',{},other=ME,old=ME),[])
        self.assertEqual(_fire('colony_ownerless',{},old=ME),['OWNERLESS'])
        self.assertEqual(_fire('colony_destroyed',{'owner':ME}),['COLONY_DESTROYED'])
        self.assertEqual(_fire('colony_destroyed',{}),[])

    def test_controller_and_old_owner_distinct(self):
        self.assertEqual(_fire('planet_occupied',{},other=ME,old=OTHER),['OCCUPIED'])
        self.assertEqual(_fire('planet_occupied',{},other=OTHER,old=ME),[])
        self.assertEqual(_fire('planet_returned',{},other=ME,old=OTHER),['RETURNED'])
        self.assertEqual(_fire('rebels_take_planet',OTHER,other={'owner':ME}),['REBELS_TAKE_COLONY'])
        self.assertEqual(_fire('rebels_take_planet',OTHER,other={'owner':OTHER}),[])
        self.assertEqual(_fire('rebels_take_planet',OTHER,other={}),[])
        self.assertEqual(_fire('monthly_pulse_country',ME),[])
        state={'flags':{'sstlab_observed','had_recent_successful_rebellion'},
               'situations':[{'type':'situation_planetary_revolt'}]}
        self.assertEqual(_fire('monthly_pulse_country',state),['STATE_PLANETARY_REVOLT','STATE_RECENT_REBELLION'])
        self.assertEqual(_fire('monthly_pulse_country',dict(state,flags=set())),[])

    def test_war_participant_is_not_the_opponent(self):
        self.assertEqual(_fire('war_beginning',ME),['WAR_BEGIN'])
        self.assertEqual(_fire('war_entered',OTHER,other=ME),[])
        self.assertEqual(_fire('war_exited',ME),['WAR_EXITED'])
        self.assertEqual(_fire('war_ended',ME,other=OTHER),['WAR_END'])
        self.assertEqual(_fire('war_ended',OTHER,other=ME),['WAR_END'])
        self.assertEqual(_fire('war_lost',OTHER,other=ME),[])
        self.assertEqual(_fire('war_won',ME,other=OTHER),['WAR_LEADER_WON'])
        self.assertEqual(_fire('status_quo',OTHER,other=ME),['STATUS_QUO'])

    def test_only_allowed_payloads_and_effects(self):
        files=at.attrition_files('tag')
        self.assertEqual(set(files),{'events/sstlab_attrition.txt','common/on_actions/sstlab_attrition.txt'})
        body=files['events/sstlab_attrition.txt']
        hooks=files['common/on_actions/sstlab_attrition.txt']
        self.assertEqual(body.count('END_LOSS'),1)
        self.assertIn('on_country_destroyed = { events = { sstatloss.1 } }',hooks)
        self.assertEqual(body.count('{'),body.count('}'))
        self.assertEqual(hooks.count('{'),hooks.count('}'))
        self.assertNotRegex(body,r'\b(?:set_\w+|add_\w+|remove_\w+|every_\w+|random_\w+|is_ai|any_country)\s*=')
        records=re.findall(r'log = "([^"]+)"',body)
        self.assertEqual(set(records),{f'SST_ATTRITION|tag|{k}|[GetDate]' for k in at.KINDS})
        for block in body.split('\n\n')[1:]:
            self.assertIn('has_country_flag = sstlab_observed',block)
            self.assertIn('is_ironman = no',block)
            self.assertIn('is_multiplayer = no',block)

    def test_preserve_same_day_events_and_cleanup(self):
        prefix='[04:44:25][effect_impl.cpp:22746]: [2233.4.9] Log effect, file: events/sstlab_attrition.txt line: 42. '
        names=['TRANSFER_OUT','TRANSFER_OUT','END_LOSS','INTEGRATED_BY_OVERLORD']
        text='\n'.join(prefix+f'SST_ATTRITION|gai|{name}|2233.4.9' for name in names)
        self.assertEqual(at.parse_attrition(text,'gai'),[dict(kind=x,date='2233.04.09') for x in names])
        self.assertEqual(at.parse_attrition(text,'ga'),[])
        self.assertEqual(at.parse_attrition('','gai'),[])

    def test_strict_parse(self):
        end='SST_ATTRITION|gai|END_LOSS|2233.4.9'
        for bad in [end+'\n'+end,end+'|extra',end[:-1],end.replace('END_LOSS','DEAD'),
                    end.replace('.4.9','.4.31'),'not a header '+end,
                    end+'\nSST_ATTRITION|gai|WAR_END|2233.4.10',
                    'SST_ATTRITION|gai|WAR_BEGIN|2233.4.10\n'+end,
                    '[2233.4.8] Log effect, file: events/sstlab_attrition.txt line: 1. '+end]:
            with self.assertRaises(at.AttritionError):at.parse_attrition(bad,'gai')
        for tag in ('','tag|bad','bad\nline','bad"','a'*97,None):
            with self.assertRaises(at.AttritionError):at.attrition_files(tag)
            with self.assertRaises(at.AttritionError):at.parse_attrition('',tag)


if __name__=='__main__':
    unittest.main()
