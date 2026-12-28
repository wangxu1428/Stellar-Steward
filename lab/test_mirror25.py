import unittest
from . import panel17


class Mirror(unittest.TestCase):
    def test_action_stream(self):
        from .invest25 import readings
        plan={'action_mirror':1}
        battle='SSTWAR19|a|2214.11.01|industry|opening'
        choice='SSTINV25|a|2214.11.01|hold'
        stream=battle+'\n'+battle.replace('SST','M25')+'\n'+choice.replace('SST','M25')
        self.assertEqual(readings(stream,plan),battle+'\n'+choice)
        self.assertEqual(readings(stream,{}),stream)
        with self.assertRaises(ValueError):
            readings(stream.replace('M25WAR19|a|2214.11.01|industry','M25WAR19|a|2214.11.01|balanced'),plan)

    def test_stream_boundary_and_single_line_loss(self):
        parts=['BEGIN|2200.01.01','P|food|1.3|0.7','P|alloys|5.2|2.8','END']
        rows=['SSTROW|1|run_c9|pulse|'+p for p in parts]
        pairs=[q for r in rows for q in (r,r.replace('SSTROW','SSTALT'))]
        for drop in range(len(pairs)):
            reader=panel17.Copies()
            got=[x for j,item in enumerate(pairs) if j!=drop
                 for x in reader.merge([item])]
            self.assertEqual(got,rows)
            self.assertEqual(reader.secondary,int(drop%2==0))

    def test_reject_conflict(self):
        with self.assertRaises(ValueError):
            list(panel17.Copies().merge(['SSTROW|1|a|pulse|P|food|1.3|0.7',
                                         'SSTALT|1|a|pulse|P|food|1.4|0.7']))

    def test_mirror_within_each_branch(self):
        source='if = { log = "SSTROW|a" } else = { log = "SSTROW|b" }'
        self.assertEqual(panel17.mirror(source),
            'if = { log = "SSTROW|a" log = "SSTALT|a" } else = { log = "SSTROW|b" log = "SSTALT|b" }')
