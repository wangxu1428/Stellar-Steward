import unittest

from lab import observer, verify24 as verify


def _sample():
    # Food net increases by one each month. Cash inflows and expenses are
    # already included in net. Other accounts are constant.
    panels = {}
    dates = list(range(19))
    for arm in ('native', 'gpu18', 'rule18'):
        frames = []
        for t in dates:
            resources = {}
            for key in observer.RESOURCES:
                net = t if key == 'food' else 0
                resources[key] = dict(net=net, revenue=net+9, expenses=9,
                                      stock=100+net*(net+1)//2)
            frames.append(dict(date=t, resources=resources))
        panels[arm] = {1: (frames, None)}
    return panels, dates


class Verify(unittest.TestCase):
    def test_holdout_gate_and_accounting(self):
        panels, dates = _sample()
        result = verify.evaluate(panels, dates)
        self.assertEqual((result['train_months'], result['holdout_months']), (12, 6))
        self.assertEqual(result['policy']['food'], 'drift17')
        self.assertEqual(result['policy']['minerals'], 'opening')
        self.assertEqual(result['holdout']['n'], 18*len(observer.RESOURCES))
        self.assertEqual(result['holdout']['opening_failed'], 18)
        self.assertEqual(result['holdout']['chosen_failed'], 0)
        self.assertEqual(result['holdout']['opening_miss_close_match'], 18)
        self.assertTrue(result['passed_holdout_gate'])

    def test_changed_close_cannot_rewrite_forecast(self):
        panels, dates = _sample()
        policy, train = verify.fit(panels, 12)
        original = list(verify._cases(panels, 12, 13))
        frames = panels['native'][1][0]
        for i in range(13, 19):
            frames[i]['resources']['food'].update(stock=5, net=1000, revenue=1009)
        mutated = list(verify._cases(panels, 12, 13))
        self.assertEqual([x[6] for x in original], [x[6] for x in mutated])
        self.assertNotEqual([x[5] for x in original], [x[5] for x in mutated])
        self.assertEqual((policy, train), verify.fit(panels, 12))
        self.assertEqual(verify.evaluate(panels, dates)['policy'], policy)

    def test_no_rebilling_or_ledger_addition(self):
        h = [dict(stock=v, net=5, expenses=20, revenue=25)
             for v in (100, 105, 110, 65, 70, 75, 80, 85, 90, 95)]
        self.assertEqual(set(verify.predict(h).values()), {5})
        rows = [dict(stock=10, net=i, expenses=20, revenue=i+20) for i in (1, 2, 3, 4, 5, 500)]
        self.assertEqual(verify.predict(rows)['guarded5'], 501)

    def test_screen_is_arm_specific_and_blind_to_final_outcomes(self):
        panels, dates = _sample()
        frames = panels['native'][1][0]
        for i in range(10, 13):
            frames[i]['resources']['food']['stock'] -= i-9
        candidates, frozen, scores = verify.screen(panels, 9, 12)
        self.assertEqual(candidates['food'], 'drift17')
        self.assertEqual(frozen['native']['food'], 'opening')
        self.assertEqual(frozen['gpu18']['food'], 'drift17')
        for i in range(13, 19):
            frames[i]['resources']['food'].update(stock=5, net=15)
        self.assertEqual(verify.screen(panels, 9, 12), (candidates, frozen, scores))
        robust = verify.evaluate(panels, dates)['robust']
        self.assertEqual(robust['policy'], frozen)
        self.assertEqual(robust['validation_months'], 3)

    def test_holdout_rejection_preserves_failures(self):
        panels, dates = _sample()
        frames = panels['native'][1][0]
        for i in range(13, 19):
            frames[i]['resources']['food']['stock'] -= i-12
        result = verify.evaluate(panels, dates)
        self.assertFalse(result['passed_holdout_gate'])
        self.assertEqual(result['worse_controller_resources'], [['native', 'food']])
        self.assertEqual(result['holdout']['chosen_regressed'], 6)
        self.assertEqual(result['largest_misses'][0]['reason'], 'new_miss')
        self.assertEqual(result['policy']['food'], 'drift17')

    def test_unmatched_or_short_profiles(self):
        with self.assertRaisesRegex(ValueError, 'matched'):
            verify.verify([])
        with self.assertRaisesRegex(ValueError, 'holdout'):
            verify.evaluate({}, [1, 2])
