"""Numeric and evidence-boundary checks for the provisional power rule."""
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch
import unittest
from . import projection18 as projection


class ProjectionTests(unittest.TestCase):
    def test_cap_and_intermediate_fixed_point(self):
        self.assertEqual(projection.power(2,0,50),0)
        self.assertEqual(projection.power(2,25,50),2)
        self.assertEqual(projection.power(2,35,50),2)
        # Truncating only the product would return 1.98113.
        self.assertEqual(projection.power(3.5,15,53),Decimal('1.98110'))
        self.assertEqual(projection.power(2.25,15,53),Decimal('1.27356'))

    def test_missing_or_invalid_values(self):
        for args in ((2,15,0),(2,-1,50),(2,True,50),(float('inf'),1,2),(-1,1,2)):
            with self.subTest(args=args),self.assertRaises(ValueError):
                projection.power(*args)
        for date,p in [('2201.01.01',0.2),('2200.01.01',0),('2200.01.01',4)]:
            with self.assertRaises(ValueError):
                projection.opening(date=date,projection=p,revenue=3.2,used=15,size=50)

    def test_opening_does_not_read_the_result_or_end_state(self):
        seed=Path('seed.sav')
        rows={1:dict(revenue=3.2,projection=0.2,used=15,size=50,
                     imperial_level=0,display_agenda=False)}
        with patch.object(projection,'_snapshot',return_value=({'date':'2200.01.01','sha256':'a'*64},rows)) as source:
            first=projection.freeze_opening(seed)
            source.assert_called_once_with(seed,'2200.01.01')
            rows[1].update(imperial_level=5,display_agenda=True)
            self.assertEqual(projection.freeze_opening(seed),first)
        self.assertEqual(first['countries']['1']['expected_revenue'],4.2)
        self.assertNotIn('observed',first['countries']['1'])

    def test_agenda_cooldown_is_not_active(self):
        old='\t\t\t\tcouncil_agenda="agenda_display_of_power"'
        self.assertFalse(projection._agenda(old))
        self.assertTrue(projection._agenda('\t\t\tcouncil_agenda="agenda_display_of_power"\n'+old))
        self.assertTrue(projection._agenda('\t\t\tcouncil_agenda="agenda_display_of_power_forceofwill"'))
        self.assertFalse(projection._agenda('\t\t\tcouncil_agenda="agenda_give_and_take"\n'+old))
        with self.assertRaises(ValueError):
            projection._agenda('\t\t\tcouncil_agenda="a"\n\t\t\tcouncil_agenda="b"')

    def test_end_state_is_diagnostic_and_unexplained_errors_survive(self):
        first=dict(projection=0.225,imperial_level=1,display_agenda=False)
        last=dict(projection=1.01851,imperial_level=3,display_agenda=False,used=15,size=81)
        r=projection.recompute(first,last)
        self.assertEqual(r['imperial_level_effect'],0.5)
        self.assertEqual(r['fixed_cap_projection'],0.83333)
        self.assertEqual(r['residual'],0)
        second=projection.recompute(first,dict(last,projection=1.5))
        self.assertEqual(second['residual'],0.48149)
        self.assertEqual(second['adjusted_projection'],r['adjusted_projection'])
        active=projection.recompute(first,dict(last,display_agenda=True))
        self.assertEqual(active['agenda_effect'],0.25)
