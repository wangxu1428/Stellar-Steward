"""Compare the generated goal-switch report against four full hand rerankings."""


def verify_compare49():
    import random
    from modsim import Run, mods, get, allv, ev
    from modbuild import hand15_keys, hand15_class, hand15_swaps, tech12_rows

    selectors = {get(v, 'name'): allv(v, 'text') for v in allv(
        mods['common/scripted_loc/sst_hand_comparison.txt'], 'defined_text')}
    assert len(selectors) == 12
    for j, area in enumerate(('physics', 'society', 'engineering')):
        for m in range(4):
            blocks = selectors['GetSstHand' + area[0].upper() + str(m)]
            assert get(blocks[-1], 'localization_key') == 'sst_cf_empty'
            fallback = get(get(blocks[-1], 'trigger'), 'check_variable')
            assert get(fallback, 'which') == 'sst_cf' + area[0] + str(m) + 'id'
            assert int(get(fallback, 'value')) == 0
            valid = [(i+1, row['key']) for i, row in enumerate(tech12_rows)
                     if area in (row['area'], hand15_swaps.get(row['key']))]
            assert len(blocks) == len(valid) + 1
            for (idx, key), clause in zip(valid, blocks[:-1]):
                gate = get(get(clause, 'trigger'), 'check_variable')
                assert get(gate, 'which') == 'sst_cf' + area[0] + str(m) + 'id'
                assert int(get(gate, 'value')) == idx and get(clause, 'localization_key') == key
        for origin in (1402+j, 1405+j):
            opt, = [v for v in allv(ev[origin], 'option') if get(v, 'name') == 'sst_cf_compare']
            assert get(get(get(opt, 'hidden_effect'), 'country_event'), 'id') == 'sstew.' + str(1408+j)

    def bonus(idx, mode):
        if not idx:
            return 0
        assert int(idx) == idx
        role = hand15_class(hand15_keys[int(idx)-1])
        if mode == 2 and role in ('fleet', 'alloys'):
            return 28
        return 30 if (mode, role) in ((1, 'research'), (3, 'unity')) else 0

    checks = changes = 0
    def trial(cards, actual=0, bio=False, war=False, known=(), busy=(), low=False):
        nonlocal checks, changes
        r = Run(has_tech_option=cards, has_technology=known, is_researching_technology=busy,
                country_uses_bio_ships=bio, is_at_war=war)
        if low:
            r.d.update(flow_energy=-5, stock_energy=2)
        expected = []
        for m in range(4):
            r.m.update(ssw_plan_mode=m)
            expected.append(r.page(1401))
            r.choose(1401, 'sst_close')
        prefs = {'ssw_plan_mode': actual, 'ssw_focus15':1, 'ssw_skip15_farming':1}
        r.m.update(prefs)
        for j, a in enumerate('pse'):
            y = r.page(1408+j)
            hc = 'hc'+a
            incumbent = expected[actual][hc+'id']
            for m in range(4):
                v = 'cf' + a + str(m)
                new = expected[m][hc+'id']
                assert y[v+'id'] == new and y[v+'score'] == expected[m][hc+'score']
                stay = expected[actual][hc+'score'] - bonus(incumbent, actual) + bonus(incumbent, m)
                assert y[v+'gain'] == expected[m][hc+'score'] - stay >= 0
                if m == actual:
                    assert y[v+'gain'] == 0 and y[v+'id'] == incumbent
                selected, = [get(x, 'localization_key') for x in selectors['GetSstHand'+a.upper()+str(m)]
                             if r.test(get(x, 'trigger', []))]
                assert int(new) == new
                assert selected == (hand15_keys[int(new)-1] if new else 'sst_cf_empty')
                checks += 1
                changes += incumbent != new
            r.choose(1408+j, 'sst_close')
            assert r.m == prefs

    trial([])
    trial(['tech_lasers_2','tech_physics_1'], 1)
    trial(['tech_lasers_2','tech_power_plant_2'], 2, war=True, low=True)
    trial(['tech_strike_craft_1','tech_physics_1'], 3, bio=True, busy=['tech_physics_1'])
    rng = random.Random(49016)
    for m in range(4):
        for bio in (False, True):
            trial(hand15_keys, m, bio, True)
            for _ in range(4):
                sample = rng.sample(hand15_keys, 21)
                trial(sample, m, bio, bool(rng.getrandbits(1)), sample[:3], sample[3:6], bool(m%2))
    assert changes > 0
    return dict(choices=checks, changes=changes, selectors=len(selectors))
