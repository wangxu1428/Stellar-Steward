"""Public command and error-path tests, no game installation required."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from lab import program, runner, __main__ as cli
from lab.queueing import Queue


class Transport(unittest.TestCase):
    def setUp(self):
        base=Path(__file__).resolve().parent.parent/'work'/'tmp'
        base.mkdir(parents=True,exist_ok=True)
        tmp=tempfile.TemporaryDirectory(dir=base,prefix='transport-')
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.node=self.root/'node'
        self.node.mkdir()
        self.queue=self.root/'queue'
        self.baseline='2'*64

    def call(self,*args):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):cli.main(list(map(str,args)))
        return json.loads(out.getvalue())

    def test_distinct_runs_and_blocked_retry(self):
        def new(controller):
            return self.call('submit',self.queue,'contingency',self.baseline,'--months',720,
                             '--controller',controller)['job']
        a,b=new('native'),new('steward')
        self.assertEqual(a,new('native'))
        self.assertNotEqual(a,b)
        q=Queue(self.queue,program.validators())
        first=q.claim('test')
        q.abandon(first,reason='failed')
        status=self.call('status',self.queue,first.job_id)
        self.assertEqual(status['state']['state'],'held')
        self.assertIsNone(status['result'])
        self.assertEqual(self.call('retry',self.queue,first.job_id)['state'],'pending')
        with self.assertRaises(ValueError):
            self.call('submit',self.queue,'contingency',self.baseline,'--months',600)

    def test_worker_reports_only_a_finished_job(self):
        self.call('submit',self.queue,'steady',self.baseline,'--months',2)
        q=Queue(self.queue,program.validators())
        with patch.object(runner,'installed',return_value=(self.node,)),patch.object(runner,'_ensure_idle'):
            with patch.object(runner,'execute',side_effect=ValueError('test input')):
                with self.assertRaises(ValueError):runner.work_once(self.node,q,'machine')
            self.assertIsNone(q.claim('machine'))
            self.call('submit',self.queue,'joint',self.baseline,'--months',2)
            with patch.object(runner,'execute',return_value={'kind':'synthetic','run_id':'fake'}):
                r=runner.work_once(self.node,q,'machine')
                self.assertEqual(q.result(r['job']),{'kind':'synthetic','run_id':'fake'})
            self.assertIsNone(runner.work_once(self.node,q,'machine'))

    def test_disabled_launch_when_live_profile_unknown(self):
        with self.assertRaises((ValueError,FileNotFoundError)):runner.installed(self.node)
        with runner._exclusive(self.node):
            with self.assertRaises(runner.ExperimentError),runner._exclusive(self.node):pass
        self.assertFalse((self.node/'.running').exists())


if __name__=='__main__':unittest.main()
