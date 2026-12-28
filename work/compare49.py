"""Read-only comparison of the same technology hand under all four goals."""

GOALS49 = (('均衡', 'Balanced'), ('科研', 'Science'),
           ('战备', 'Military'), ('传统与飞升', 'Traditions'))
# All cards in one group receive exactly the same change when the goal changes.
PREFERENCE49 = {'research': 1, 'alloys': 2, 'fleet': 2, 'unity': 3}
BONUS49 = (0, 30, 28, 30)


def group49_init():
    return [mathv('grp' + a + str(g) + suffix, 0)
            for a in 'pse' for g in range(4) for suffix in ('id', 'score')]


def group49_record(area, role):
    key = 'grp' + area[0] + str(PREFERENCE49.get(role, 0))
    return Cond(check('hcscore', '>', 'sst_' + key + 'score'),
                block([mathv(key + 'id', 'sst_hcid'), mathv(key + 'score', 'sst_hcscore')]))


def simulate49(area, common):
    steps = list(common)
    a = area[0]
    for mode in range(4):
        target = 'cf' + a + str(mode)
        steps.extend(mathv(target + suffix, 0) for suffix in ('id', 'score', 'stay'))
    for group in range(4):
        key = 'grp' + a + str(group)
        actions = [mathv('cfneutral', 'sst_' + key + 'score')]
        if group:
            actions.append(Cond(p10mode(group), mathv('cfneutral', 'sst_cfneutral', ('-', BONUS49[group]))))
        for mode in range(4):
            target = 'cf' + a + str(mode)
            bonus = BONUS49[group] if mode == group else 0
            actions.append(mathv('cftrial', 'sst_cfneutral', ('+', bonus)))
            # Freeze all non-goal effects, including the deficit and war bonuses.
            actions.append(Cond(p10eq(key + 'id', 'sst_hc' + a + 'id'),
                                mathv(target + 'stay', 'sst_cftrial')))
            better = 'OR = { ' + check('cftrial', '>', 'sst_' + target + 'score') + (
                ' AND = { ' + p10eq('cftrial', 'sst_' + target + 'score') +
                ' ' + check(key + 'id', '<', 'sst_' + target + 'id') + ' } }')
            actions.append(Cond(better, block([mathv(target + 'id', 'sst_' + key + 'id'),
                                               mathv(target + 'score', 'sst_cftrial')])))
        steps.append(Cond(p10gt(key + 'id'), block(actions)))
    for mode in range(4):
        target = 'cf' + a + str(mode)
        steps.append(mathv(target + 'gain', 'sst_' + target + 'score', ('-', 'sst_' + target + 'stay')))
    return steps


def compare49_init():
    common = hand15_steps(compare=True)
    selectors = []
    empty = L('sst_cf_empty', '暂无候选', 'No options')
    for j, area in enumerate(_HA):
        a = area[0]
        keys = [(i+1, row['key']) for i, row in enumerate(tech12_rows)
                if area in (row['area'], hand15_swaps.get(row['key']))]
        zh, en = _HN[j]
        lines = [[], []]
        for mode, (cz, ce) in enumerate(GOALS49):
            v = 'cf' + a + str(mode)
            name = 'GetSstHand' + a.upper() + str(mode)
            clauses = ['text = { trigger = { ' + p10eq(v+'id', i) +
                       ' } localization_key = ' + key + ' }' for i, key in keys]
            # The engine can choose any matching text. A bare fallback also
            # competes with a valid technology, so require an empty slot.
            clauses.append('text = { trigger = { ' + p10eq(v+'id', 0) +
                           ' } localization_key = ' + empty + ' }')
            selectors.append('defined_text = {\n    name = ' + name + '\n    ' +
                             '\n    '.join(clauses) + '\n}')
            label = '§Y[Root.' + name + ']§!  §G+[Root.sst_' + v + 'gain]§!'
            lines[0].append(cz + '　' + label)
            lines[1].append(ce + '   ' + label)
        desc = [(p10eq('hc'+a+'count', 0), '没有可比较的候选。研究中项目不参与排序。',
                 'No eligible options. Current research is excluded.')]
        for m, (cz, ce) in enumerate(GOALS49):
            desc.append((p10mode(m) + ' ' + p10gt('hc'+a+'count'),
                         '当前目标　' + cz + '\\n同一批候选，换目标会怎么选？\\n\\n' +
                         '\\n'.join(lines[0]) + '\\n\\n加分表示在该目标下，新首选比沿用当前首选多几分。+0 表示无需换牌或同分。分数不代表收益率。只做比较，不会改目标或研究。',
                         'Current goal   ' + ce + '\\nSame hand under four goals\\n\\n' +
                         '\\n'.join(lines[1]) + '\\n\\nEach gain compares the new pick with keeping your original pick under that goal. +0 means no change or a tie. Points are not percentages. No goal or research is changed.'))
        cpage(1408+j, zh+' · 换目标会怎样？', en+' · Compare goals', desc,
              simulate49(area, common),
              [B(1402+j, 'sst_nav_'+str(1402+j)), B(1401, 'sst_nav_1401'),
               B(1601, 'sst_nav_1601'), close])
    emit('common/scripted_loc/sst_hand_comparison.txt', '\n\n'.join(selectors))
