"""Integration tests for private job compilation, journals and audit.

The process boundary is mocked; all inputs are tiny synthetic fixtures.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from lab import audit, observer, program, runner
from lab.test_fleet import sample
from lab.test_parity import record
from lab.test_progress import frame
from lab.test_saveinfo import META, BODY
from lab.queueing import Queue


def log(tag):
    def marker(key,date):return f'SSTLAB|1|{tag}|{key}|{date}'
    def settle(t):
        head=f'SSTOBS|1|{tag}|'+('pulse' if t else 'manual')+'|'
        rows=['BEGIN|'+program.date(t),f'CAL|12.5|{t}','META|50|1']
        rows+=[f'R|{x}|{5+t//30}|1|2|1' for x in observer.RESOURCES]
        rows+=[f'P|{x}|NA|NA' for x in observer.MARKET_RESOURCES]
        text='\n'.join(head+r for r in rows+['END'])
        if t:
            civil='SST_CIVIL|'+tag+'|'
            text+='\n'+civil+'BEGIN|'+program.date(t)+'|1|16|16|16|1|1\n'+civil+'END|'+program.date(t)
        return text
    def instant(d):
        return '\n'.join([sample(d,tag=tag),record(tag,date=d),*frame(d,tag,values={'days_passed':program.day(d)})])
    a,b,c=map(program.date,(0,1,60))
    return '\n'.join(['Game Version: Corona Borealis v4.6.2',marker('READY',a),settle(0),instant(a),
             marker('OPEN',a),record(tag,date=b),marker('CONTROL',b),settle(30),settle(60),
             instant(c),marker('END',c)])+'\n'


class LabProgram(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parent.parent/'work'/'tmp'
        root.mkdir(parents=True,exist_ok=True)
        d=tempfile.TemporaryDirectory(prefix='native-worker-',dir=root)
        self.addCleanup(d.cleanup)
        self.base=Path(d.name)
        self.node=self.base/'node'
        self.game=self.node/'bin'
        (self.game/'common/defines').mkdir(parents=True)
        (self.game/'events').mkdir()
        (self.game/'common/defines/00_defines.txt').touch()
        self.exe=self.game/('stellaris.exe' if os.name=='nt' else 'stellaris')
        self.exe.write_bytes(b'mocked process boundary, not executable')
        self.source=self.base/'source.sav'
        with ZipFile(self.source,'w') as file:
            file.writestr('meta',META)
            file.writestr('gamestate',BODY)
        runner.initialize(self.node)
        self.key=runner.install_seed(self.node,self.source)
        self.params=dict(baseline=self.key,controller='passive',months=2,replicate=0,random='saved')

    def test_orders_only_short_native_or_passive(self):
        for change in [dict(months=13),dict(controller='steward')]:
            with self.assertRaises(ValueError):
                program.check_job('orders',self.params|change)
        commands,_=program._schedule(0,360,'orders','native')
        self.assertEqual(commands.count('event sstord.1'),361)
        self.assertLess(commands.index('event sstord.1'),commands.index('human_ai'))
        self.assertNotIn('sstord',program._schedule(0,360,'steady','native')[0])

    def test_unknown_and_out_of_scope(self):
        for extra in ({'months':True},{'controller':'run arbitrary'},{'replicate':-1},
                      {'random':'old'},{'baseline':'../custom'},{'note':'unsafe extra'}):
            with self.assertRaises(ValueError):program.check_job('steady',self.params|extra)
        for name in ('contingency','smoke'):
            with self.assertRaises(ValueError):
                program.prepare(self.node/'bad',self.source,'bad',name,self.params|dict(months=720 if name=='contingency' else 2))
        self.assertFalse((self.node/'bad').exists())
        with self.assertRaises(ValueError):program.check_job('smoke',self.params|dict(controller='native'))
        for months in (599,600,2401):
            with self.assertRaises(ValueError):program.check_job('contingency',self.params|dict(months=months))

    def test_approval_and_program(self):
        plan=program.prepare(self.node/'p',self.source,'fixture','joint',self.params)
        self.assertNotIn('human_ai',(self.node/'p/commands_at_date.txt').read_text())
        self.assertIn('--continuelastsave',program.arguments(plan))
        self.assertIn('-igc=fast_forward 61',program.arguments(plan))
        self.assertFalse(any('userdir' in word for word in program.arguments(plan)))
        self.assertIn('is_ironman = no',program._events('k','joint','native'))
        self.assertNotIn('set_country_flag = sstlab_policy',program._events('k','joint','reference'))
        self.assertIn('set_country_flag = sstlab_policy',program._events('k','joint','steward'))
        for controller in ('sprint','sprint_reference'):
            program.check_job('steady',self.params|dict(controller=controller))
            body=program._events('k','steady',controller)
            self.assertEqual('set_country_flag = sstlab_sprint' in body,controller=='sprint')
            self.assertEqual('set_country_flag = sstlab_policy' in body,controller=='sprint')
            self.assertEqual(body.count('SST_ARM|k|'+controller+'|'),3)
        self.assertEqual(runner.digest(self.source),self.key)
        with self.assertRaises(FileExistsError):program.prepare(self.node/'p',self.source,'fixture','steady',self.params)
        cmd,dates=program._schedule(0,21600,'contingency','native')
        self.assertEqual(cmd.count('2250.01.01'),1)
        self.assertEqual(cmd.count('"human_ai"'),1)
        self.assertNotIn('fast_forward',cmd)
        self.assertEqual(len(dates),61)
        self.assertIn('days_passed = 18000',program._events('k','contingency','native'))
        self.assertNotIn('sstcr.1',program._events('k','joint','native'))

    def test_advisor_executes_only_during_checkpoint(self):
        from lab.test_advisor import sample as pages,logs as page_log
        dest=self.base/'stellar_steward'
        for name,data in zip(('events/sst_steward_events.txt','common/scripted_effects/sst_joint11.txt',
                              'descriptor.mod'),(*pages(),'name="local fixture"')):
            program._write(dest/name,data)
        trial=self.params|dict(controller='advisor')
        class Completed:
            pid=1
            def poll(self):return 0
        def feed(journal,*args,**kwargs):
            logs=journal.profile/'logs'
            logs.mkdir()
            body=log('check')
            script=next((journal.profile/'mod').glob('*/events/sstadv_events.txt'))
            entry=script.with_name('sstlab_events.txt').read_text('utf8')
            self.assertEqual(entry.count('id = sstadv.1'),3)
            for name,date in [('OPEN','2200.1.1'),('END','2200.3.1')]:
                prefix='SSTLAB|1|check|'+name+'|'
                reading=page_log({'events/sstadv_events.txt':script.read_text('utf8')},date)
                body=body.replace(prefix,reading+'\n'+prefix)
            (logs/'game.log').write_text(body,encoding='utf8')
            (logs/'error.log').touch()
            (logs/'system.log').write_text('synthetic')
            journal.read()
        with patch.object(runner,'_ensure_idle'),patch.object(runner,'_start',return_value=Completed()),\
             patch.object(runner.Journal,'wait',feed):
            result=runner.execute(self.node,'steady',trial,tag='check',steward=dest)
        self.assertEqual(len(result['advisor']),2)
        self.assertEqual(len(result['advisor'][1]['pages']),11)
        self.assertNotIn('sstadv',program._events('check','steady','passive'))
        path=self.node/'profiles/check'
        (path/'logs/error.log').write_text('Invalid effect events/sstadv_events.txt')
        with self.assertRaisesRegex(ValueError,'engine validation'):audit.audit(path)
        (path/'logs/error.log').write_text('')
        logpath=path/'logs/game.log'
        original=logpath.read_text('utf8')
        logpath.write_text('\n'.join(x for x in original.splitlines() if not ('SSTADV|' in x and '2200.3.1' in x)))
        with self.assertRaisesRegex(ValueError,'coverage'):audit.audit(path)

    def test_calendar_and_setup(self):
        for x in (0,1,29,30,31,359,360,17999,18000,72000):
            self.assertEqual(program.day(program.date(x)),x)
        for value in ('2200.13.01','2200.01.31','2200.00.30','2199.12.30','2200.1.1'):
            with self.assertRaises(ValueError):program.day(value)
        info=program.inspect_save(self.source)|dict(galaxy=program.CHALLENGE,additional_crisis_strength=1)
        p=self.params|dict(months=608)
        self.assertEqual(program.check_input(info,'contingency',p),(0,18240))
        for key in program.CHALLENGE:
            with self.assertRaises(ValueError):
                program.check_input(info|{'galaxy':{k:v for k,v in program.CHALLENGE.items() if k!=key}},'contingency',p)
        for key,value in [('ironman',True),('multiplayer',True),('player_count',2),('additional_crisis_strength',2)]:
            with self.assertRaises(ValueError):program.check_input(info|{key:value},'contingency',p)
        self.assertEqual(program.check_input(info|{'date':'2200.01.30'},'steady',self.params),(29,60))

    def test_exclusive_and_immutable(self):
        with runner._exclusive(self.node):
            with self.assertRaises(runner.ExperimentError),runner._exclusive(self.node):pass
        with self.assertRaises(ValueError):runner.initialize(self.node)
        self.exe.write_bytes(b'update')
        with self.assertRaises(runner.ExperimentError):runner.installed(self.node)

    def test_chunks_and_coverage(self):
        profile=self.node/'profiles/alpha'
        plan=program.prepare(profile,self.source,'alpha','steady',self.params)
        j=runner.Journal(profile,plan)
        (profile/'logs').mkdir()
        target=profile/'logs/game.log'
        body=log('alpha')
        with target.open('wb') as file:
            for i in range(0,len(body),173):
                file.write(body[i:i+173].encode())
                file.flush()
                j.read()
        self.assertTrue(j.done)
        self.assertEqual((j.seen,len(j.file.read_text().splitlines())),(3,2))
        audit._trace(body,plan)
        for bad in (body.replace('|CAL|12.5|30','|CAL|12.5|31'),body.replace('|OPEN|','|READY|'),
                    body.replace('2200.02.01','2200.01.01'),body.replace('pulse|BEGIN','manual|BEGIN')):
            with self.assertRaises(ValueError):audit._trace(bad,plan)
        target.write_text('truncated')
        with self.assertRaises(runner.ExperimentError):j.read()

    def test_same_day_loss_dominates_both_orders(self):
        complete='SSTLAB|1|run|END|2200.03.01'
        loss='SST_ATTRITION|run|END_LOSS|2200.03.01'
        for i,items in enumerate([(loss,complete),(complete,loss),(loss,complete,complete),
                                  (complete,loss.replace('.03.01','.03.02')),
                                  (loss.replace('.03.01','.02.30'),complete)]):
            profile=self.base/str(i)
            (profile/'logs').mkdir(parents=True)
            (profile/'logs/game.log').write_text('\n'.join(items)+'\n',encoding='utf8')
            journal=runner.Journal(profile,{'run_id':'run','stop':60})
            if i<2:
                journal.read()
                self.assertTrue(journal.done)
                self.assertEqual(journal.loss,'2200.03.01')
            else:
                with self.assertRaises(runner.ExperimentError):journal.read()

    def test_child_failure_is_held_and_marker_removed(self):
        q=Queue(self.base/'queue',program.validators())
        job=q.submit('steady',self.params)
        with patch.object(runner,'_ensure_idle'),patch.object(runner,'_start',side_effect=OSError('mock child failure')):
            with self.assertRaises(OSError):runner.work_once(self.node,q,'worker')
        self.assertEqual(q.status(job)['state'],'held')
        self.assertIsNone(q.result(job))
        self.assertFalse((self.game/'userdir.txt').exists())
        self.assertFalse((self.node/'.running').exists())

    def test_country_destruction_ends_early_without_passing(self):
        def loss(journal,*args,**kwargs):
            logs=journal.profile/'logs'
            logs.mkdir()
            text=log('lost').partition('SSTOBS|1|lost|pulse|BEGIN|2200.03.01')[0]
            text+='SST_ATTRITION|lost|TRANSFER_OUT|2200.02.07\n'
            text+='SST_ATTRITION|lost|END_LOSS|2200.02.07\n'
            (logs/'game.log').write_text(text,encoding='utf8')
            (logs/'error.log').touch()
            (logs/'system.log').write_text('synthetic')
            journal.read()
        class Completed:
            pid=1
            def poll(self):return 0
        with patch.object(runner,'_ensure_idle'),patch.object(runner,'_start',return_value=Completed()),\
             patch.object(runner.Journal,'wait',loss):
            result=runner.execute(self.node,'steady',self.params,tag='lost')
        self.assertEqual(result['economy']['compared'],14)
        self.assertEqual(result['attrition'],{'TRANSFER_OUT':1,'END_LOSS':1})
        self.assertEqual(result['loss_date'],'2200.02.07')
        self.assertEqual(result['last_date'],'2200.02.01')
        self.assertFalse(result['certified'])
        self.assertIsNone(result['pressure'])
        p=self.node/'profiles/lost'
        def complete(journal,*args,**kwargs):
            logs=journal.profile/'logs'
            logs.mkdir()
            (logs/'game.log').write_text(log('alive'),encoding='utf8')
            (logs/'error.log').touch()
            (logs/'system.log').write_text('synthetic')
            journal.read()
        with patch.object(runner,'_ensure_idle'),patch.object(runner,'_start',return_value=Completed()),\
             patch.object(runner.Journal,'wait',complete):
            runner.execute(self.node,'steady',self.params,tag='alive')
        pair=audit.compare(p,self.node/'profiles/alive')
        self.assertTrue(pair['censored'])
        self.assertEqual(pair['losses'],['2200.02.07',None])
        self.assertEqual(pair['paired_through'],'2200.02.01')
        self.assertEqual(pair['compared'],14)
        self.assertEqual(pair['final_comparison_date'],'2200.01.01')
        f=p/'logs/game.log'
        f.write_text(f.read_text().replace('END_LOSS','OWNERLESS'))
        with self.assertRaises(ValueError):audit.audit(p)

    def test_mocked_child_and_reaudit(self):
        def feed(journal,*args,**kwargs):
            logs=journal.profile/'logs'
            logs.mkdir()
            (logs/'game.log').write_text(log(journal.plan['run_id']),encoding='utf8')
            (logs/'error.log').touch()
            (logs/'system.log').write_text('synthetic')
            journal.read()
        class Completed:
            pid=1
            def poll(self):return 0
        def execute(tag):
            with patch.object(runner,'_ensure_idle'),patch.object(runner,'_start',return_value=Completed()),\
                 patch.object(runner.Journal,'wait',feed):
                return runner.execute(self.node,'steady',self.params,tag=tag)
        result=execute('alpha')
        self.assertEqual(result['economy']['compared'],28)
        self.assertEqual(result['civil']['months'],2)
        self.assertEqual(result['civil']['actual_deficit_months']['consumer_goods'],0)
        self.assertEqual(result['economy']['failed'],0)
        self.assertFalse(result['certified'])
        self.assertEqual(result['late_buffered'],2)
        a=self.node/'profiles/alpha'
        self.assertEqual(audit.audit(a),result)
        self.assertEqual(result['inactive_workshop_descriptors'],0)
        descriptor=a/'mod/ugc_34.mod'
        descriptor.write_text('name="unrelated"\nremote_file_id="34"\n')
        self.assertEqual(audit.audit(a),result|dict(inactive_workshop_descriptors=1))
        self.assertTrue(descriptor.exists())
        execute('beta')
        paired=audit.compare(a,self.node/'profiles/beta')
        self.assertEqual(paired['failed'],0)
        self.assertEqual(paired['contrast'],'repeat')
        self.assertEqual(paired['from_log_hash'],result['log_hash'])
        self.assertEqual(paired['paired_through'],'2200.03.01')
        self.assertFalse(paired['censored'])
        session=a/'session.json'
        data=session.read_bytes()
        session.write_text(json.dumps(json.loads(data)|{'exit_code':3221225477}))
        with self.assertRaisesRegex(ValueError,'abnormally'):audit.audit(a)
        session.write_bytes(data)
        (a/'commands_at_date.txt').write_text('unplanned')
        with self.assertRaises(ValueError):audit.audit(a)


if __name__=='__main__':unittest.main()
