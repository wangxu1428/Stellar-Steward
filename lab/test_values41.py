from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from research import atlas40,numbers41
from . import values41,readback41,catalog41,browse41


class Native(unittest.TestCase):
    def test_condition_is_scoped_to_branch(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript(atlas40.SCHEMA)
            db.execute("INSERT INTO files VALUES(1,'common/traits/test.txt','script',0,'fixture')")
            rows=atlas40.parse('root={ potential={x=no} a={limit={y=yes} z=10} a={limit={y=no} z=20} }')
            db.executemany('insert into node values (?,?,?,?,?,?,?)',((1,*r) for r in rows))
            numbers41.index(db)
            texts,links=browse41.conditions(db)
            for n,amount in db.execute("select n,v from node where k='z'"):
                gates=[texts[i][1] for i in links[1,n]]
                self.assertEqual(gates,['limit = { y = '+('yes' if amount=='10' else 'no')+' }',
                                        'potential = { x = no }'])

    def test_readback_integrity(self):
        tmp=Path("work/tmp")
        tmp.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=tmp) as name, closing(sqlite3.connect(':memory:')) as db:
            base=Path(name)
            db.executescript(atlas40.SCHEMA)
            db.execute("INSERT INTO run VALUES('version','test')")
            db.execute("INSERT INTO files VALUES(1,'common/technology/basic.txt','script',0,'fixture')")
            db.execute("INSERT INTO symbol VALUES('tech','tech_test',1,1)")
            rows=atlas40.parse('@x = 10 tech_test={cost=@x tier=1 weight=@[ x / 3 ] }')
            db.executemany('INSERT INTO node VALUES (?,?,?,?,?,?,?)',((1,*r) for r in rows))
            numbers41.index(db)
            a,b=base/'a',base/'b'
            def arm(path,literals):
                (path/'logs').mkdir(parents=True)
                files,items=values41.compile_values(db,literals)
                for target,body in files.items():
                    f=path/'mod/stellar_steward_observer'/target
                    f.parent.mkdir(parents=True,exist_ok=True)
                    f.write_text(body+'\n','utf8')
                (path/'probe29.json').write_text(json.dumps(dict(build='exe',source='s',branch='constants')))
                (path/'values41.json').write_text(json.dumps(dict(rows=items,build='exe',seed='s',manifest='test')))
                (path/'logs/error.log').write_text('')
                for i,row in enumerate(items):
                    self.assertIn('GetSsn'+str(i),files['common/scripted_loc/ssnum.txt'])
                values=['10','3.33333'] if not literals else ['1','10']+['0']*len(values41.CONTROL)
                (path/'logs/game.log').write_text('SS41|0|'+'|'.join(values))
            arm(a,False)
            arm(b,True)
            stats=readback41.attach(db,a,b)
            self.assertEqual(stats['sites'],4)
            self.assertEqual(db.execute('select measured from scalar_checks where matched=0').fetchall(),
                             [('3.33333',)])
            label='localisation/simp_chinese/a.yml'
            p=base/label
            p.parent.mkdir(parents=True)
            raw='tech_test:0 "$target$"\ntarget:0 "样例"'.encode()
            p.write_bytes(raw)
            db.execute("INSERT INTO files VALUES(2,?,'label',?,?)",(label,len(raw),hashlib.sha256(raw).hexdigest()))
            db.executescript("INSERT INTO label VALUES(2,1,'tech_test'); INSERT INTO label VALUES(2,2,'target');")
            catalog41.dictionary(db,base)
            self.assertEqual(db.execute("select text,measured from cn_numbers where k='cost'").fetchone(),
                             ('样例','10'))
            log=a/'logs/game.log'
            orig=log.read_text()
            for bad in ('',orig+'\n'+orig,'SS41|0|nan|0','SS41|0|1'):
                log.write_text(bad)
                with self.assertRaises(ValueError):
                    values41.read(a)
            log.write_text(orig)
            (a/'logs/error.log').write_text('error: ssnum_0')
            with self.assertRaises(ValueError):
                readback41.record(db,a,False)
