from fractions import Fraction
import sqlite3
import unittest

from . import atlas40 as atlas, numbers41 as numeric, sheets41, threshold41


class Index(unittest.TestCase):
    def test_scoping(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript(atlas.SCHEMA)
        for fid,(path,source) in enumerate([
            ('common/scripted_variables/g.txt','@rate = 9'),
            ('common/jobs/f.txt','@rate = -2 foo={ x>=@rate y=0 x=@[ 1 / 3 ] z=@missing }'),
            ('common/jobs/g.txt','bar={x=@rate list={ 1 -3 .05 } }'),
            ('common/inline_scripts/r.txt','item={ value=@r$TIER$ radius=@range }'),
            ('common/jobs/h.txt','@r2 = 10 @range = 80 inline_script={script=r TIER=2}')]):
            db.execute("insert into files values (?,?,'script',0,'hash')",(fid,path))
            rows=atlas.parse(source)
            db.executemany('insert into node values (?,?,?,?,?,?,?)',((fid,*r) for r in rows))
            atlas.collect(db,fid,path,rows)
        atlas.finish(db)
        numeric.index(db)
        self.assertEqual(db.execute("""select k,op,exact from numbers where fid=1
            and role!='definition' order by n""").fetchall(),
            [('x','>=','-2'),('y','=','0'),('x','=','1/3'),('z','=',None)])
        self.assertEqual(db.execute("select exact from numbers where fid=2 order by n").fetchall(),
                         [('9',),('1',),('-3',),('1/20',)])
        self.assertEqual(db.execute("select atom,exact from binding order by n").fetchall(),
                         [('@r2','10'),('@range','80')])
        self.assertEqual(db.execute("select count(*) from overrides").fetchone(),(1,))

    def test_formulas(self):
        self.assertEqual(numeric.arithmetic('@[ ( n + 0.1 ) * -2 / 3 ]',
                         {'@n':Fraction(1)}.__getitem__),Fraction(-11,15))
        for value,status in [('@[ 1 / 0 ]','unsupported'),('@[ f() ]','unsupported'),
                            ('@[ 2 ** 3 ]','unsupported'),('"09"','quoted'),('@missing','unresolved'),
                            (r'@\[ 3 + 3 ]','deferred'),('value:gain','runtime'),('$N$','parameter')]:
            self.assertEqual(numeric.classify(value,{}.__getitem__),(status,None))
        self.assertEqual(numeric.substitute('@x$N|2$',{}),'@x2')
        self.assertEqual(numeric.substitute('@x$N|2$',{'N':'0'}),'@x0')

    def test_ods(self):
        for x,y,z,label in [('0','','','blank_difference'),('0','0.0','0','equal'),
                            ('1','1.0001','1','display_only'),('0.2','1','1','changed'),
                            ('0',None,None,'missing_row'),('','','','both_blank')]:
            self.assertEqual(sheets41.classify(x,y,z),label)
        with self.assertRaises(ValueError):
            sheets41.unique([(1,[('a',)]),(2,[('a',)])])

    def test_thresholds(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE node(fid,n,op);
            CREATE TABLE scalar_checks(fid,n,role,measured);
            INSERT INTO node VALUES (1,2,'>'),(1,3,'>');
            INSERT INTO scalar_checks VALUES (1,2,'comparison','0.00001'),(1,3,'comparison','0.00001');""")
        self.assertEqual(threshold41.histogram(db),[('>',1,2)])
        db.execute("update scalar_checks set measured='0.000001'")
        with self.assertRaises(ValueError):
            threshold41.histogram(db)
