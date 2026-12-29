"""Regression checks for restart packing, anchors and production opening fields."""
import unittest
from unittest.mock import patch
import numpy as np
from .industry56 import pack
from .restart56 import (_external_anchor,_opening_context,_validate_external_boundary,
                        _verify_anchor,_window,unpack)


class RestartCodecTests(unittest.TestCase):
    def test_external_anchor_reorders_sorted_control_without_mutating_window(self):
        ids=[9,2]
        external=np.zeros((1,240,2,18),dtype='<i8')
        external[0,119,0,0]=20  # country 2, sorted control slot 0
        external[0,119,1,0]=90  # country 9, sorted control slot 1
        external[0,120,0,0]=21
        external[0,120,1,0]=91
        anchor=_external_anchor(external,ids)
        np.testing.assert_array_equal(anchor[:,0],[90,20])
        np.testing.assert_array_equal(external[0,120,:,0],[21,91])

    def test_external_log_boundary_rejects_month_gap(self):
        _validate_external_boundary(2210,120,240,2220*12+1)
        with self.assertRaises(ValueError):
            _validate_external_boundary(2210,120,240,2220*12+2)

    def test_pack_round_trip_keeps_masked_stocks_and_first_month(self):
        values=np.zeros((1,4,11,18),dtype='<i8')
        values[...,0]=7
        values[0,1:,0,0]=[8,9,10]
        values[:,2:,3,2]=-1
        decoded=unpack(pack(values),1)
        np.testing.assert_array_equal(decoded,values)

    def test_unpack_cumulates_first_delta_column(self):
        values=np.zeros((1,3,11,18),dtype='<i8')
        values[0,:,0,0]=[5,2,-1]
        np.testing.assert_array_equal(unpack(pack(values),1),values)

    def test_window_preserves_absence_mask(self):
        ids=list(range(11))
        state=[{'stock':[0]*8} for _ in ids]
        state[3]['stock'][2]=-1
        stream={(2210*12,seat):[0]*18 for seat in ids}
        stream[(2210*12,3)][2]=-1
        _verify_anchor(stream,ids,state,2210)
        stream[(2210*12+1,3)]=[5]*18
        window=_window(ids,stream,2210,2,state)
        self.assertEqual(window[0,3,2],-1)
        self.assertEqual(window[0,3,10],0)
        self.assertTrue(np.all(window[1,3,:]==-1))

    def test_anchor_uses_original_slot_order_for_witness(self):
        ids=[9,2]
        state=[{'stock':[20,0,3,0,8,1,4,2]},{'stock':[10,5,0,6,0,7,2,9]}]
        witness=[[10,5,0,6,0,7,2,9]+[0]*10,[20,0,3,0,8,1,4,2]+[0]*10]
        _verify_anchor({},ids,state,2210,witness)

    def test_anchor_rejects_swapped_witness_and_nonfirst_inventory_mismatch(self):
        ids=[9,2]
        state=[{'stock':[20,0,3,0,8,1,4,2]},{'stock':[10,5,0,6,0,7,2,9]}]
        correct=[[10,5,0,6,0,7,2,9]+[0]*10,[20,0,3,0,8,1,4,2]+[0]*10]
        with self.assertRaises(ValueError):
            _verify_anchor({},ids,state,2210,correct[::-1])
        mismatch=[row.copy() for row in correct]
        mismatch[0][3]+=1
        with self.assertRaises(ValueError):
            _verify_anchor({},ids,state,2210,mismatch)

    def test_anchor_rejects_inventory_disagreement(self):
        ids=list(range(11))
        state=[{'stock':[0]*8} for _ in ids]
        stream={(2210*12,seat):[0]*18 for seat in ids}
        stream[(2210*12,0)][0]=1
        with self.assertRaises(ValueError):
            _verify_anchor(stream,ids,state,2210)

    def test_opening_context_merges_environment_market_and_doctrine(self):
        panel=[{'country_id':7},{'country_id':3}]
        environment_rows=[{'vacancies':[1]}, {'vacancies':[2]}]
        doctrine_rows=[[4,5],[6,7]]
        market_rows=[[8,9],[10,11]]
        with patch('lab.restart56.environment',return_value=('grand_admiral',environment_rows)), \
             patch('lab.restart56.seats',return_value=doctrine_rows) as seat_reader, \
             patch('lab.restart56.prices',return_value=market_rows):
            difficulty,fields=_opening_context(b'snapshot',panel)
        self.assertEqual(difficulty,'grand_admiral')
        self.assertEqual(fields,[
            {'vacancies':[1],'doctrine':[4,5],'market':[8,9]},
            {'vacancies':[2],'doctrine':[6,7],'market':[10,11]},
        ])
        seat_reader.assert_called_once_with(b'snapshot',[3,7])


if __name__=='__main__':
    unittest.main()
