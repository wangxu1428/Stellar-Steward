from pathlib import Path
import sqlite3
import tempfile
import unittest
from .atlas40 import parse, build, reconstruct


class Atlas(unittest.TestCase):
    def test_escaped_formula_is_one_value(self):
        formula=r'@\[( $NUM$ + 2 ) / 3 ]'
        rows=parse('a = '+formula+' b = 9')
        self.assertEqual([r[-1] for r in rows],[formula,'9'])
        with self.assertRaises(ValueError):
            parse('a = '+formula[:-1])

    def test_order_scopes_and_quotes(self):
        rows=parse('a = { x >= 1 x < 2 # }\n y = "#\\" }" { p q } z = @[ x + y ] }')
        self.assertEqual([r[3] for r in rows],['a','x','x','y','','','','z'])
        self.assertEqual(rows[1][4],'>=')
        self.assertEqual(rows[3][2],2)
        self.assertEqual(rows[5][1],4)
        self.assertEqual(rows[-1][-1],'@[ x + y ]')
        self.assertEqual(list(reconstruct(rows))[-1],'}')
        for text in ('}','x={','x =','x = "oops','z={ y= }'):
            with self.assertRaises(ValueError):
                parse(text)

    def test_resolver(self):
        tmp=Path("work/tmp")
        tmp.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=tmp) as name:
            root=Path(name)
            for rel,s in {
                'launcher-settings.json':'{"version":"fixture"}',
                'events/e.txt':'country_event={id=a.1 immediate={ country_event={id=a.2} go=yes }}',
                'events/m.txt':'event={ id=a.3 } inline_script={script=m ID=a.4}',
                'common/inline_scripts/m.txt':'event={ id=$ID$ immediate={event={id=a.3}} }',
                'common/on_actions/h.txt':'on_start={events={ a.1 } random_events={ 1=a.1 2=0 }}',
                'common/technology/t.txt':'t={ } u={ prerequisites={ t OR={t v} } }',
                'common/scripted_effects/e.txt':'go={inline_script={script=abc EVENT_ID=a.1} has_district=yes}',
                'common/inline_scripts/abc.txt':'country_event={ id=$EVENT_ID$ }',
                'common/traits/t.txt':'bad={',
                'localisation/english/e.yml':'l_english:\n t:0 "example"'
            }.items():
                p=root/rel
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_text(s,encoding='utf8')
            dest=root/'db.sqlite'
            r=build(root,dest)
            self.assertEqual(r['counts']['issue'],1)
            self.assertEqual(r['counts']['label'],1)
            with self.assertRaises(FileExistsError):
                build(root,dest)
            db=sqlite3.connect(dest)
            try:
                self.assertEqual(db.execute('SELECT kind,target,status FROM bound').fetchall(),
                                 [('event','a.1','unique')])
                self.assertEqual(set(db.execute('select target,status from unresolved')),
                                 {('a.2','missing'),('$EVENT_ID$','parameter'),('v','missing')})
                self.assertEqual(sorted(x[0] for x in db.execute("select name from symbol where kind='event'")),
                                 ['a.1','a.3','a.4'])
                self.assertEqual(dict(db.execute("select form,status from link where status='unique'")),
                    {k:'unique' for k in ('named','events','random_events','inline','all','any','call')})
            finally:
                db.close()
