"""Run the generated policy effect against an isolated boolean test double."""
import re
import unittest

if __package__:
    from . import doctrine as dc, progress as pg
else:
    import doctrine as dc
    import progress as pg


def _parse(script):
    tokens=iter(re.findall(r'"[^"]*"|[{}=]|[^\s{}=]+',script))
    def parse():
        out=[]
        for key in tokens:
            if key=='}':return out
            if next(tokens)!='=':raise AssertionError(key)
            value=next(tokens)
            out.append((key,parse() if value=='{' else value))
        return out
    return parse()


def _baseline(branch='shields'):
    d=dict(is_ironman='no',is_multiplayer='no',is_country_type='default',
           is_difficulty='6',is_crises_allowed='yes',allowed_crisis_type='contingency',
           is_in_breach_of_any='no',uses_standard_ship_sizes='yes',country_uses_bio_ships='no',
           has_global_flag={'game_started'},has_policy_flag=set(),is_preferred_weapons=set(),
           has_country_flag={'sstlab_observed','sstlab_policy','sstlab_doctrine'},
           has_technology={'tech_shields_4','tech_antimatter_power'},
           can_set=True,can_change=True,scale='25',last_changed_policy='none')
    if branch in ('barrage','energy'):
        role='battleline' if branch=='barrage' else 'barrage'
        weapon='kinetic' if branch=='barrage' else 'explosive'
        d['has_technology'].update(['tech_battleships','tech_zero_point_power',
                                    'tech_arc_emitter_2','tech_kinetic_artillery_2'])
        d['has_policy_flag'].add('fleet_doctrine_'+role)
        d['has_country_flag'].update(['preferred_fleet_doctrine_'+role,'preferred_weapon_'+weapon])
        d['is_preferred_weapons'].add('weapon_type_'+weapon)
    return d


def _run(branch,d,*,outcome='ok',date='2250.1.1'):
    """Strict actor model. Every unexpected effect fails the test."""
    log=[]
    calls=[]
    def check(k,v):
        if k=='AND':return all(check(*t) for t in v)
        if k=='OR':return any(check(*t) for t in v)
        if k=='NOR':return not any(check(*t) for t in v)
        if k=='NOT':
            if len(v)!=1:raise AssertionError('ambiguous NOT')
            return not check(*v[0])
        if k=='check_galaxy_setup_value':
            return dict(v)==dict(setting='crisis_strength_scale',value=d['scale'])
        if k=='can_change_policy':return d['can_change']
        if k=='can_set_policy':
            policy,option=dc._TRIALS[branch][:2]
            return d['can_set'] and dict(v)==dict(policy=policy,option=option)
        source=d[k]
        return v in source if isinstance(source,set) else source==v
    def execute(steps):
        taken=False
        for op,args in steps:
            if op in ('if','else_if','else'):
                if op=='if':taken=False
                if taken:continue
                if op!='else':
                    lim,*args=args
                    if lim[0]!='limit':raise AssertionError(lim)
                    if not check('AND',lim[1]):continue
                taken=True
                execute(args)
            elif op=='log':
                log.append(args[1:-1].replace('[GetDate]',date))
            elif op=='set_policy':
                policy,option=dc._TRIALS[branch][:2]
                if dict(args)!=dict(policy=policy,option=option,cooldown='yes'):
                    raise AssertionError(args)
                calls.append(policy)
                if outcome=='ignored':continue
                d['last_changed_policy']=policy
                d['can_change']=outcome=='unlocked'
                if outcome=='breach':d['is_in_breach_of_any']='yes'
                flags=d['has_country_flag']
                if branch=='shields':
                    flags.add('preferred_defense_shields')
                elif branch=='barrage':
                    flags.remove('preferred_fleet_doctrine_battleline')
                    flags.add('preferred_fleet_doctrine_barrage')
                    d['has_policy_flag']={'fleet_doctrine_barrage'}
                else:
                    flags.remove('preferred_weapon_explosive')
                    flags.add('preferred_weapon_energy')
                    d['is_preferred_weapons']={'weapon_type_energy'}
            else:
                raise AssertionError(f'unexpected effect {op}')
    execute(_parse(dc.doctrine_effect('trial',branch)))
    return '\n'.join(log),calls


def _read(text):
    return dc.parse_doctrine_series(text,'trial')


class DoctrineTests(unittest.TestCase):
    def test_single_change_and_no_repeat(self):
        for branch in dc.BRANCHES:
            d=_baseline(branch)
            first,calls=_run(branch,d)
            second,more=_run(branch,d,date='2251.01.01')
            a,b=_read(first+'\n'+second)
            self.assertEqual(calls,[a['policy']])
            self.assertFalse(more)
            self.assertEqual((a['status'],a['reason']),('executed','confirmed'))
            self.assertTrue(a['cooldown_requested'] and a['cooldown'] and a['after_lawful'])
            self.assertEqual((a['before'],a['after']),dc._TRIALS[branch][2:])
            self.assertEqual((b['status'],b['reason']),('skipped','already'))
            self.assertIsNone(b['cooldown'])
            self.assertFalse(b['attempted'])

    def test_unauthorized_is_silent(self):
        for branch in dc.BRANCHES:
            for flag in ('sstlab_observed','sstlab_policy','sstlab_doctrine'):
                d=_baseline(branch)
                d['has_country_flag'].remove(flag)
                self.assertEqual(_run(branch,d),('',[]))
            for k,v in [('is_multiplayer','yes'),('is_ironman','yes'),('is_country_type','ai_empire')]:
                self.assertEqual(_run(branch,dict(_baseline(branch),**{k:v})),('',[]))

    def test_legal_context_and_cooldowns(self):
        for branch in dc.BRANCHES:
            for key,value,reason in [
                ('is_in_breach_of_any','yes','law'),('can_change',False,'cooldown_or_locked'),
                ('can_set',False,'unavailable'),('scale','10','scenario'),
                ('is_difficulty','5','scenario'),('is_crises_allowed','no','scenario'),
                ('has_global_flag',{'game_started','ai_invasion_defeated'},'scenario'),
                ('allowed_crisis_type','all','scenario'),('allowed_crisis_type','prethoryn','scenario'),
                ('country_uses_bio_ships','yes','unsupported'),('uses_standard_ship_sizes','no','unsupported')]:
                log,calls=_run(branch,dict(_baseline(branch),**{key:value}))
                self.assertFalse(calls,(key,branch))
                self.assertEqual(_read(log)[0]['reason'],reason)

    def test_preserve_existing_specialties(self):
        for branch,tech,reason in [('shields','tech_shields_4','deflectors'),
                                   ('shields','tech_antimatter_power','reactor'),
                                   ('barrage','tech_kinetic_artillery_2','long_range'),
                                   ('barrage','tech_battleships','hull'),
                                   ('energy','tech_arc_emitter_2','emitter'),
                                   ('energy','tech_zero_point_power','reactor')]:
            d=_baseline(branch)
            d['has_technology'].remove(tech)
            text,calls=_run(branch,d)
            self.assertFalse(calls)
            self.assertEqual(_read(text)[0]['reason'],reason)
        for weapon in ('kinetic','strike_craft'):
            d=_baseline('energy')
            d['has_country_flag'].remove('preferred_weapon_explosive')
            d['has_country_flag'].add('preferred_weapon_'+weapon)
            d['is_preferred_weapons']={'weapon_type_'+weapon}
            text,calls=_run('energy',d)
            self.assertFalse(calls)
            self.assertEqual(_read(text)[0]['reason'],'preserve')
        for branch,key in [('energy','tech_torpedoes_2'),('energy','tech_swarmer_missiles_1'),
                           ('energy','tech_missiles_5'),('energy','tech_archaeo_missiles'),
                           ('shields','tech_dragon_armor'),('shields','tech_ship_armor_5')]:
            d=_baseline(branch)
            d['has_technology'].add(key)
            self.assertFalse(_run(branch,d)[1])

    def test_ambiguous_or_ignored_is_not_success(self):
        for outcome in ('ignored','unlocked','breach'):
            text,calls=_run('shields',_baseline(),outcome=outcome)
            self.assertTrue(calls)
            self.assertEqual(_read(text)[0]['status'],'unknown')
        d=_baseline('energy')
        d['is_preferred_weapons']={'weapon_type_kinetic'}
        text,calls=_run('energy',d)
        self.assertFalse(calls)
        self.assertEqual(_read(text)[0]['status'],'unknown')

    def test_parser_and_progress_compatibility(self):
        text,_=_run('shields',_baseline())
        self.assertEqual(dc.parse_doctrine_series(text,'unrelated'),[])
        head='[04:44:25][effect_impl.cpp:22746]: [2250.1.1] Log effect, file: events/sstlab_events.txt line: 42. '
        log='\n'.join(head+line for line in text.splitlines())
        self.assertEqual(_read(log),_read(text))
        for bad in (text.rsplit('\n',1)[0],text+'\n'+text,
                    text.replace('unflagged','armor'),text.replace('|locked|1','|locked|?'),
                    text.replace('defense_preference','ai_policy'),text.replace('|1|shields','|2|shields'),
                    log.replace('[2250.1.1]','[2251.1.1]')):
            with self.assertRaises(dc.DoctrineError):_read(bad)
        for tag in ('','a|b','bad"tag','x'*97):
            with self.assertRaises(dc.DoctrineError):dc.doctrine_effect(tag)
        with self.assertRaises(dc.DoctrineError):dc.doctrine_effect('trial','illegal')
        # The v1 action protocol used "other" for these policies. Old events
        # remain readable and are never promoted retroactively to a named one.
        for subject in ('other','weapon_preference','defense_preference','fleet_doctrine'):
            row='SST_PROGRESS|trial|ACTION|2250.1.1|policy_changed|'+subject
            self.assertEqual(pg.parse_progress_series(row,'trial'),[])
        with self.assertRaises(pg.ProgressError):
            pg.parse_progress_series('SST_PROGRESS|trial|ACTION|2250.1.1|policy_changed|bogus','trial')

    def test_effect_allowlist(self):
        for branch in dc.BRANCHES:
            script=dc.doctrine_effect('x',branch)
            def verify(items):
                for k,v in items:
                    self.assertIn(k,('if','else_if','else','limit','log','set_policy'))
                    if k in ('if','else_if','else'):verify(v)
            verify(_parse(script))
            self.assertEqual(len(re.findall(r'\bset_policy\s*=',script)),1)
            self.assertIn('cooldown = yes',script)
            self.assertIn('can_change_policy = ',script)
            self.assertIn('can_set_policy = ',script)
            self.assertEqual(script.count('{'),script.count('}'))


if __name__=='__main__':
    unittest.main()
