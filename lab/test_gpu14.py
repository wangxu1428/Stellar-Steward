"""Offline checks. No Colab allocation needed."""
from pathlib import Path
import json
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock
from . import gpu14 as gpu, resident14 as service
from research import sweep14 as sweep


def receipt(i):
    return dict(**sweep.case(i,service.COUNT),revision='rev',device='NVIDIA L4',
                compared_fields=sweep.WIDTH[i%3]*service.COUNT,errors=0)


class DifferentialWorker(unittest.TestCase):
    def test_no_refill(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'one.json'
            pool=Mock()
            pool.query.return_value=[{'name':'different'}]
            with self.assertRaises(ValueError): gpu.allocate(pool,path)
            pool.query.return_value=[]
            path.touch()
            with self.assertRaises(ValueError): gpu.allocate(pool,path)
            pool.call.assert_not_called()

    def test_bad_batch(self):
        for k,v in dict(revision='changed', index=0, seed=0, device='CPU',
                        compared_fields=0,errors=1,model='unknown',count=0).items():
            db=sqlite3.connect(':memory:')
            db.execute('CREATE TABLE results(idx INTEGER PRIMARY KEY, fields INTEGER, payload TEXT)')
            with self.assertRaises(ValueError):
                service.record(db,[receipt(1000),receipt(1001)|{k:v}],'rev',1000)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM results').fetchone()[0],0)
            db.close()

    def test_resume(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for i in [0,1,3]:
                gpu.save(root/f'{i}.json',receipt(i))
            self.assertEqual(gpu.resume(root,4,service.COUNT,'rev'),2)
            with self.assertRaises(ValueError):
                gpu.resume(root,4,service.COUNT,'new')
            db=sqlite3.connect(':memory:')
            db.execute('CREATE TABLE results(idx INTEGER PRIMARY KEY, fields INTEGER, payload TEXT)')
            self.assertEqual(service.record(db,[receipt(1000)],'rev',1000),1001)
            with self.assertRaises(sqlite3.IntegrityError):
                service.record(db,[receipt(1000)],'rev',1000)
            db.close()

    def test_transport(self):
        files=sweep.sources(gpu.ROOT)
        self.assertEqual(set(files),{'industry14.py','ledger14.py','pressure14.py','sweep14.py'})
        for b in (True,False):
            code=service.command('sample',files,sweep.revision(files),1000,86400,b,False)
            compile(code,'job','exec')
            self.assertLess(len(code),30500)
        compile(service.REMOTE,'service','exec')

    def test_response(self):
        device=gpu.Device.__new__(gpu.Device)
        device.session='mock'
        device.pool=Mock()
        for bad in ({'executionError':{'code':1}}, {'state':'RUNNING'},{'done':False}):
            device.pool.call.return_value={'stdout':'{"ok":true}',**bad}
            with self.assertRaises(RuntimeError):
                device.run('pass')
        device.pool.call.return_value={'stdout':'{"ok":true}'}
        self.assertEqual(device.run('pass'),{'ok':True})

    def test_cpu(self):
        from research import pressure14
        seed=pressure14.SEED
        for i in range(1000,1006):
            row=sweep.exercise(i,64,False)
            self.assertEqual(row['device'],'CPU')
            self.assertEqual(row['seed'],462001+i)
            with self.assertRaises(ValueError):
                sweep.validate(row,i,64)
        self.assertEqual(pressure14.SEED,seed)
