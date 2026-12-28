import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from .perf45 import day, timing, fingerprint, collect


class Timing(unittest.TestCase):
    lines=['2220.01.30\tMicro\t0.4','2220.01.30\tDay\t0.5','2220.01.30\tWeek\t9',
           '2220.02.01\tDay\t1.5','2220.02.01\tMonth\t90','2220.02.02\tDay\t8']

    def test_window(self):
        m=timing(self.lines,'2220.01.30','2220.02.02')
        self.assertEqual(m['count'],2)
        self.assertEqual(m['mean_ms'],1000)
        self.assertEqual(m['p95_ms'],1500)
        self.assertEqual(m['month_first_ms'],[1500])
        self.assertEqual(day('2221.01.01')-day('2220.12.30'),1)

    def test_bad_samples(self):
        for lines in (self.lines[2:],self.lines[:3],self.lines+self.lines,
                      [self.lines[1],self.lines[3].replace('1.5','nan')]):
            with self.assertRaises(ValueError):
                timing(lines,'2220.01.30','2220.02.02')

    def test_session_coverage(self):
        plan=dict(run_id='case',start=day('2220.01.29'),stop=day('2220.02.04'),
                  params=dict(baseline='test',controller='baseline'))
        with TemporaryDirectory() as root:
            p=Path(root)
            (p/'logs').mkdir()
            self.assertEqual(collect(p,plan)['status'],'missing')
            f=p/'logs/gametimer_run.tsv'
            f.touch()
            self.assertEqual(collect(p,plan)['status'],'empty')
            f.write_text('\n'.join(self.lines))
            r=collect(p,plan)
            self.assertEqual((r['status'],r['count'],r['missing_front'],r['missing_back']),('partial',3,1,1))
            self.assertEqual(r['median_by_calendar_day_ms']['2'],8000)
            f.write_text('\n'.join(self.lines*2))
            self.assertEqual(collect(p,plan)['status'],'discontinuous')
            f.write_text('invalid Day -1')
            self.assertEqual(collect(p,plan)['status'],'unreadable')

    def test_compare(self):
        raw=b'version="test"\ndate="2220.01.01"\nrandom_count=5\nrandom_seed=23\n'
        for k in ('country','ships','fleet','colony','pop_jobs','pop_groups'):
            raw+=k.encode()+b'=\n{\n\tfoo\n}\n'
        a=fingerprint(raw)
        b=fingerprint(raw.replace(b'foo',b'bar',1))
        self.assertNotEqual(a['gamestate'],b['gamestate'])
        self.assertNotEqual(a['sections']['country'],b['sections']['country'])
        self.assertEqual(a['sections']['fleet'],b['sections']['fleet'])
        with self.assertRaises(ValueError):
            fingerprint(raw+b'random_count=5\n')
