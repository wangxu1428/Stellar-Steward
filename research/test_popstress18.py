import unittest
import numpy as np
if __package__:
    from . import popstress18 as s
else:
    import popstress18 as s


class Scheduling(unittest.TestCase):
    def scenario(self):
        d=s.scenario(np,12,841,False)
        d['pop'][:]=5
        d['idle'][:]=[3,0,0]
        d['slots'][:]=[0,1,0]
        d['capacity'][:]=9
        d['release'][:]=0
        d['closed'][:]=False
        d['cash'][:]=50
        d['world'][:,:,1]=.8
        d['world'][:,:,4]=0
        return d

    def test_single_slot_occupied_once(self):
        d=self.scenario()
        r=s.run(np,d,'planned')
        np.testing.assert_array_equal(r['moves'],np.ones(12))
        np.testing.assert_array_equal(r['pop'][0],[4,6,5])
        self.assertTrue((r['slots']==0).all())
        self.assertTrue((r['paid']==1).all())
        self.assertTrue((r['reversals']==0).all())

    def test_no_migration_during_blockade(self):
        d=self.scenario()
        d['closed'][:,:,1]=True
        r=s.run(np,d,'planned')
        np.testing.assert_array_equal(r['pop'],d['pop'])
        self.assertFalse(r['moves'].any())
        self.assertFalse(r['fees'].any())

    def test_bans_housing_and_recovery(self):
        for case in ('ban','hab','housing','late'):
            d=self.scenario()
            if case=='ban':d['world'][:,0,4]=1
            if case=='hab':d['world'][:,1,1]=.2
            if case=='housing':d['capacity'][:,1]=5
            if case=='late':
                d['slots'][:]=0
                d['release'][-1,:,1]=1
                d['fee'][:]=100
                d['cash'][:]=200
            self.assertFalse(s.run(np,d,'planned')['moves'].any(),case)

    def test_mineral_transfer_only_over_open_links(self):
        d=self.scenario()
        d['ore'][:]=[10,0,0]
        work=np.zeros((12,1,3,3))
        work[:,:,1,1]=1
        open_=s.flow(np,d,d['pop'][:,None],work,d['closed'][0])
        shut=s.flow(np,d,d['pop'][:,None],work,~d['closed'][0])
        self.assertTrue((open_[1]>0).all())
        self.assertFalse(shut[1].any())
        self.assertTrue((open_[0]>shut[0]).all())

    def test_conservation_and_new_jobs(self):
        d=self.scenario()
        d['release'][5,:,1]=1
        d['closed'][:3,:,:]=True
        r=s.run(np,d,'planned')
        np.testing.assert_array_equal(r['pop'].sum(1),d['pop'].sum(1))
        np.testing.assert_array_equal(r['moves'],np.full(12,2))
        self.assertTrue((r['idle']>=0).all())
        self.assertEqual(r['monthly_moves'][:3],[0,0,0])
