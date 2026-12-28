"""Read-only 4.6.2 technology race screens. Python 3.10+, no game text exported.

python -m research.tech_race14 --game D:/steam/steamapps/common/Stellaris
python -m research.tech_race14 --known initial.json --snapshot monthly.json

A complete starting inventory is a JSON array of IDs, or an ID to positive
level mapping. Omit it for a stated ordinary start_tech scenario. The optional
monthly record is one decoded lab.progress report, or a list (last is used).
Use --watched with the *producer's* TECHS roster for older reports.
Reports describe face value of unfinished projects, not research remaining
after stored points, partial progress, empire size, speed or cost settings.
No reroll, reverse engineering, events, special grants or guaranteed cards.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re

AREAS = ('physics', 'engineering', 'society')
TARGETS = ('tech_arc_emitter_2', 'tech_disruptors_3', 'tech_arc_emitter_1',
           'tech_swarmer_missiles_1', 'tech_swarmer_missiles_2')
NAMES = dict(zip(TARGETS, ('聚能电弧发射器', '相位裂解炮', '电弧发射器', '蜂群导弹', '旋风导弹')))
DEFAULT_GAME = Path(os.environ.get('STELLARIS_DIR', 'D:/steam/steamapps/common/Stellaris'))


def _read(path):
    return re.sub(r'#.*', '', path.read_text(encoding='utf-8-sig'))


def _fields(src):
    """Scan direct assignments only. AI and tooltip fields must not leak out."""
    atom, blocks = {}, {}
    rx = re.compile(r'(?m)^[ \t]*(\w+)\s*=\s*(\{|".*?"|[^\s{}]+)')
    pos = 0
    while m := rx.search(src, pos):
        key, val = m.groups()
        pos = m.end()
        if val != '{':
            atom[key] = val.strip('"')
            continue
        depth = 1
        for b in re.finditer(r'"(?:\\.|[^"\\])*"|[{}]', src[pos:]):
            depth += (b[0] == '{') - (b[0] == '}')
            if not depth:
                blocks.setdefault(key, []).append(src[pos:pos+b.start()])
                pos += b.end()
                break
        else:
            raise ValueError(f'unclosed script block {key}')
    return atom, blocks


def _cond(text):
    return ' '.join(text.replace('"', '').split())


@dataclass(frozen=True)
class Tech:
    area: str
    bio_area: str
    tier: int
    cost: int | None
    weight: float | None
    factor: float
    pre: tuple
    alternatives: tuple
    start: bool
    potential: str
    modifiers: tuple
    conditional: bool
    levels: int
    step: int
    group_factor: float | None

    def subject(self, hull):
        return self.bio_area if hull == 'bio' else self.area

    def level_cost(self, level=1):
        if not isinstance(level, int) or isinstance(level, bool) or level < 1 or (
                self.levels != -1 and level > self.levels):
            raise ValueError('invalid or exhausted technology level')
        return None if self.cost is None else self.cost+(level-1)*self.step


class Catalog:
    """Read definitions from an installed game. Does not import the mod builder."""
    def __init__(self, game=DEFAULT_GAME, *, common=None):
        # A read-only snapshot can supply the same glob and read_text interface.
        if common is None:
            common = Path(game)/'common'
        variables = {}
        for f in sorted((common/'scripted_variables').glob('*.txt')):
            variables.update(re.findall(r'(?m)^\s*(@\w+)\s*=\s*(-?[\d.]+)', _read(f)))
        defines = _read(common/'defines/00_defines.txt')
        def define(k):
            return float(re.search(r'(?m)^\s*'+k+r'\s*=\s*([\d.]+)', defines)[1])
        self.options = int(define('NUM_TECH_ALTERNATIVES'))
        self.previous = define('TECH_WEIGHT_PREVIOUS_OPTION')
        raw_tiers = _fields(_read(common/'technology/tier/00_tier.txt'))[1]
        self.threshold = {int(k): int(_fields(b[0])[0].get('previously_unlocked', 0))
                          for k,b in raw_tiers.items()}
        self.rows = {}
        for path in sorted((common/'technology').glob('*.txt')):
            raw = _read(path)
            local = dict(re.findall(r'(?m)^\s*(@\w+)\s*=\s*(-?[\d.]+)',raw))
            def number(s):
                return float(local.get(s,variables.get(s,s)))
            for key, entries in _fields(raw)[1].items():
                if len(entries) != 1 or key in self.rows:
                    raise ValueError(f'duplicate definition {key}')
                a, b = _fields(entries[0])
                def body(tag):
                    return '\n'.join(b.get(tag, ()))
                pre = body('prerequisites')
                expr = r'\bOR\s*=\s*\{([^{}]*)\}'
                groups = tuple(tuple(re.findall(r'\w+', x)) for x in re.findall(expr, pre))
                direct = re.sub(expr, '', pre)
                if re.sub(r'["\w\s]', '', direct):
                    raise ValueError(f'unparsed prerequisites for {key}')
                area = bio_area = a['area']
                for entry in b.get('technology_swap', ()):
                    scalar, nested = _fields(entry)
                    if 'area' in scalar:
                        if _cond(nested['trigger'][0]) != 'country_uses_bio_ships = yes':
                            raise ValueError(f'unmodeled area switch {key}')
                        bio_area = scalar['area']
                weights, blocks = _fields(body('weight_modifier'))
                modifiers = []
                for test in blocks.get('modifier', ()):
                    match = re.search(r'\bfactor\s*=\s*(@\w+|-?[\d.]+)', test)
                    if match:
                        modifiers.append((number(match[1]), _cond(test[:match.start()]+' '+test[match.end():])))
                group = re.search(r'\brepeatable\s*=\s*([\d.]+)', body('mod_weight_if_group_picked'))
                self.rows[key] = Tech(
                    area, bio_area, int(number(a['tier'])),
                    int(number(a['cost'])) if 'cost' in a else None,
                    number(a['weight']) if 'weight' in a else None,
                    number(weights.get('factor', '1')), tuple(re.findall(r'\w+', direct)),
                    groups, a.get('start_tech')=='yes', _cond(body('potential')), tuple(modifiers),
                    bool(blocks or 'inline_script' in weights), int(a.get('levels', 1)),
                    int(number(a.get('cost_per_level','0'))), float(group[1]) if group else None)
        if not self.rows or not set(TARGETS) <= self.rows.keys():
            raise ValueError('missing vanilla technology definitions')
        for key,t in self.rows.items():
            deps = set(t.pre).union(*t.alternatives)
            if not deps <= self.rows.keys() or t.tier not in self.threshold:
                raise ValueError(f'unknown prerequisite or tier for {key}')

    def start(self, hull='standard'):
        """Generic start. No optional origin benefits. Only relevant defaults."""
        result = set()
        for key,t in self.rows.items():
            if not t.start:
                continue
            gate = t.potential
            if not gate or gate in ('is_nomadic = no','is_wilderness_empire = no',
                    'country_uses_bio_ships = '+('yes' if hull=='bio' else 'no')):
                result.add(key)
        if hull == 'standard':
            result.add('tech_missiles_1')
        return result

    def weights(self, key, *, year=0, known=(), previous=False, supremacy=False,
                neighbor=False, ethic='', group_picked=False, betharian=None):
        """Partial weight only. Excludes pool, tier-wide and unknown modifiers."""
        t = self.rows[key]
        mult = t.factor
        unknown = 0
        for factor, test in t.modifiers:
            if test == 'always = yes':
                hit = True
            elif m := re.fullmatch(r'years_passed < (\d+)',test):
                hit = year < int(m[1])
            elif m := re.fullmatch(r'NOT = \{ years_passed > (\d+) \}', test):
                hit = year <= int(m[1])
            elif m := re.fullmatch(r'years_passed > (\d+)', test):
                hit = year > int(m[1])
            elif test == 'has_tradition = tr_supremacy_adopt':
                hit = supremacy
            elif test == 'any_neighbor_country = { has_technology = '+key+' }':
                hit = neighbor
            elif test.startswith('has_ethic = '):
                hit = test.split()[-1] == ethic
            elif test=='NOT = { any_owned_planet = { has_deposit = d_betharian_deposit } }' and betharian is not None:
                hit = not betharian
            elif m := re.fullmatch(r'NOT = \{ has_technology = (\w+) \}', test):
                hit = m[1] not in known
            elif re.fullmatch(r'OR = \{ (?:has_technology = \w+ )+\}', test):
                hit = bool(set(known).intersection(re.findall(r'has_technology = (\w+)',test)))
            else:
                unknown += 1
                continue
            if hit:
                mult *= factor
        if previous:
            mult *= self.previous
        if group_picked and t.group_factor is not None:
            mult *= t.group_factor
        return dict(base=t.weight, multiplier=mult, partial=None if t.weight is None else t.weight*mult,
                    unparsed_conditions=unknown, previous_option=previous)

    def _gate(self, key, hull, betharian=None):
        t = self.rows[key]
        if t.potential == 'country_uses_bio_ships = yes' and hull != 'bio':
            return 'requires_bio'
        if t.potential == 'country_uses_bio_ships = no' and hull != 'standard':
            return 'requires_standard'
        if key=='tech_mine_betharian' and betharian is False:
            return 'no_betharian_deposit'
        if t.weight == 0 or t.factor == 0 or (0,'always = yes') in t.modifiers:
            return 'zero_weight'
        if t.weight is None or t.cost is None:
            return 'missing_weight_or_cost'
        return None


def _inventory(cat, ids):
    if not isinstance(ids, (list,tuple,set,frozenset,dict)):
        raise ValueError('technology IDs must be an array or level map')
    data = dict(ids) if isinstance(ids, dict) else dict.fromkeys(ids,1)
    if len(data) != len(ids):
        raise ValueError('duplicate ID, use an explicit level map')
    for k,level in data.items():
        if k not in cat.rows:
            raise ValueError(f'unknown technology {k}')
        cat.rows[k].level_cost(level)
    return data


def _paths(cat, roots, owned, hull, rejected, betharian):
    """Enumerate required OR choices. Shared prerequisites are charged once."""
    def walk(pending, selected):
        if not pending:
            yield selected
            return
        node, *rest = pending
        if isinstance(node, tuple):
            if set(node).intersection(owned | selected):
                yield from walk(rest, selected)
            else:
                for option in node:
                    yield from walk([option]+rest, selected)
        elif node in owned or node in selected:
            yield from walk(rest, selected)
        elif reason := cat._gate(node,hull,betharian):
            rejected[node] = reason
        else:
            t = cat.rows[node]
            yield from walk(list(t.pre+t.alternatives)+rest, selected | {node})
    yield from walk(list(roots),frozenset())


def _bill(cat, need, owned, tier_flags, hull, months, partial, betharian):
    """Optimistic relaxation. Fillers need no extra prerequisites or special gates.

    Only ordinary draws are modeled. Once a tier is observed open do not bill
    its unlock. For a partially observed locked frontier the previous tier
    may already have all but one completion. Higher locked tiers start at zero.
    """
    totals = {}
    counts = Counter((cat.rows[k].subject(hull), cat.rows[k].tier) for k in owned)
    for area in AREAS:
        projects = [k for k in need if cat.rows[k].subject(hull)==area]
        by_tier = []
        top = max((cat.rows[k].tier for k in projects),default=0)
        open_tier = max(tier_flags.get(area, []), default=1)
        if area not in tier_flags:
            open_tier = max(i for i,n in cat.threshold.items() if not n or counts[area,i-1]>=n)
        if partial and area not in tier_flags:
            open_tier = top
        for tier in range(1,top+1):
            mandatory = sorted(k for k in projects if cat.rows[k].tier==tier)
            required = cat.threshold[tier+1] if open_tier <= tier < top else 0
            credits = counts[area,tier]
            if partial and required and tier==open_tier:
                credits = max(credits,required-1)
            missing = max(0,required-credits-len(mandatory))
            eligible = sorted((t.cost,k) for k,t in cat.rows.items()
                              if t.tier==tier and t.subject(hull)==area and k not in need
                              and k not in owned and not t.start and not cat._gate(k,hull,betharian))
            if len(eligible)<missing:
                raise ValueError(f'insufficient distinct fillers for {area} tier {tier}')
            filler = [cost for cost,k in eligible[:missing]]
            cost = sum(cat.rows[k].cost for k in mandatory)+sum(filler)
            if mandatory or missing:
                by_tier.append(dict(tier=tier,core=mandatory,fillers=missing,
                                    filler_costs=filler,points=cost,projects=len(mandatory)+missing))
        gross = sum(r['points'] for r in by_tier)
        totals[area] = dict(points=gross,projects=sum(r['projects'] for r in by_tier),
                            monthly=gross/months if months else (None if gross else 0),tiers=by_tier)
    total = sum(t['points'] for t in totals.values())
    return dict(areas=totals,points=total,monthly=total/months if months else (None if total else 0),
                projects=sum(t['projects'] for t in totals.values()))


def _deadline(date):
    if not re.fullmatch(r'\d{4}\.\d{1,2}\.\d{1,2}',date):
        raise ValueError('expected YYYY.MM.DD')
    year,month,day = map(int,date.split('.'))
    if year<2200 or not 1<=month<=12 or not 1<=day<=30:
        raise ValueError('invalid 2200-start date')
    return year-2200,max(0,(2250-year)*12+1-month-(day-1)/30)


def _watch(snapshot, watched):
    if watched is not None:
        return set(watched), 'explicit'
    if 'watched' in snapshot:
        return set(snapshot['watched']), 'snapshot'
    if all(k in snapshot for k in ('tag','event_counts','flags','tiers','values','tech_fraction')):
        try:
            from lab.progress import TECHS
        except ImportError:
            pass
        else:
            return set(TECHS), 'installed_lab_progress'
    return set(), 'positive_observations_only'


def race_report(catalog, *, known=None, snapshot=None, hull=None, watched=None,
                targets=TARGETS, previous=(), neighbors=(), ethic='', complete=False,
                betharian=None):
    """known = exact opening inventory, snapshot = one later monthly record.

    Set complete=True only when the union is a full CURRENT inventory. A plain
    lab report is a watched subset. Its absent unmonitored keys stay unknown.
    The caller may request other vanilla targets, e.g. a capped repeatable.
    """
    cat = catalog
    if snapshot is not None and not isinstance(snapshot,dict):
        raise ValueError('supply one decoded monthly record')
    now = snapshot or {}
    date = now.get('date','2200.01.01')
    year,months = _deadline(date)
    flags = set(now.get('flags',()))
    detected = ('bio' if 'bio_ships' in flags else
                'standard' if 'standard_sizes' in flags else 'other') if 'flags' in now else None
    if hull is None:
        hull = detected or 'standard'
    if hull not in ('standard','bio','other') or detected and hull!=detected:
        raise ValueError('unsupported or inconsistent hull regime')
    partial = snapshot is not None and not complete
    if complete and snapshot is not None and known is None:
        raise ValueError('supply a complete inventory, do not promote a lab subset')
    scope, source = _watch(now,watched)
    counts = now.get('values',{})
    tiers = now.get('tiers',{})
    if any(a not in AREAS or any(i not in range(1,6) for i in values) for a,values in tiers.items()):
        raise ValueError('invalid observed tiers')
    start = _inventory(cat,cat.start(hull) if known is None else known)
    groups = {k:_inventory(cat,now.get(k,[])) for k in ('researched','offered','researching','eligible')}
    # A generic starting assumption is never proof for this player. A
    # negative ownership bit in a supplied mask overrides that assumption.
    absent_start = (set(start)&scope)-groups['researched'].keys() if 'researched' in now else set()
    if known is None:
        for key in absent_start:
            del start[key]
    levels = dict(start)
    for k,n in groups['researched'].items():
        levels[k] = max(levels.get(k,0),n)
    owned = set(levels)
    assumed = owned-groups['researched'].keys() if known is None else set()
    observed = set().union(scope,*groups.values(),previous,neighbors)
    if observed-cat.rows.keys():
        raise ValueError('unknown watched technology')
    if isinstance(targets,str):
        targets = [targets]
    if len(set(targets))!=len(targets) or not set(targets)<=cat.rows.keys():
        raise ValueError('duplicate or unknown target')
    problems = []
    if known is not None:
        problems.extend('opening_inventory_conflict:'+k for k in sorted(absent_start))
    # Only count explicitly known levels. A lab has_technology bit gives a
    # lower bound of one on repeats and cannot establish exhaustion.
    for a,values in tiers.items():
        if set(values)!=set(range(1,max(values,default=0)+1)):
            problems.append('noncontiguous_tiers:'+a)
        for i in range(1,5):
            n = sum(t.subject(hull)==a and t.tier==i for k in owned for t in [cat.rows[k]])
            if n>=cat.threshold[i+1] and i+1 not in values:
                problems.append(f'tier_count_conflict:{a}:{i+1}')
    invalid = {}
    def definitely_missing(k):
        return k not in owned and (not partial or k in scope and 'researched' in now)
    for k in sorted(groups['offered']):
        t = cat.rows[k]
        reason = cat._gate(k,hull,betharian)
        area = t.subject(hull)
        if not reason and cat.weights(k,year=year,known=owned,betharian=betharian)['partial']==0:
            reason = 'zero_weight_now'
        if not reason and area in tiers and t.tier and t.tier not in tiers[area]:
            reason = 'tier_locked'
        if not reason and any(definitely_missing(p) for p in t.pre):
            reason = 'missing_prerequisite'
        if not reason and any(all(definitely_missing(x) for x in branch) for branch in t.alternatives):
            reason = 'missing_alternative'
        if not reason and k in scope and 'eligible' in now and k not in groups['eligible']:
            reason = 'outside_observed_potential'
        if t.levels!=-1 and levels.get(k,0)>=t.levels:
            reason = 'already_known' if t.levels==1 else 'level_cap'
        if reason:
            invalid[k] = reason
    for a in AREAS:
        n = counts.get('options_'+a)
        observed_n = sum(cat.rows[k].subject(hull)==a for k in groups['offered'])
        if n is not None and observed_n>n:
            problems.append('more_offers_than_slots:'+a)

    def status(k):
        t = cat.rows[k]
        missing = [] if k in owned else [p for p in t.pre if p not in owned]
        needs_or = [list(g) for g in t.alternatives if not set(g)&owned] if k not in owned else []
        area = t.subject(hull)
        open_now = (t.tier in tiers[area] or t.tier==0) if area in tiers else None
        if not partial and open_now is None:
            open_now = t.tier<=1 or sum(cat.rows[n].subject(hull)==area and cat.rows[n].tier==t.tier-1
                                        for n in owned)>=cat.threshold[t.tier]
        def bit(group):
            if k in groups[group]:
                return True
            return False if k in scope and group in now else None
        if k in assumed:
            state = 'assumed_start'
        elif k in owned:
            state = 'known'
        elif k in groups['researching']:
            state = 'researching'
        elif k in invalid:
            state = 'invalid_ordinary_offer'
        elif k in groups['offered']:
            state = 'offered'
        elif k in groups['eligible']:
            state = 'eligible_only'
        elif k in scope and 'researched' in now or not partial:
            state = 'not_owned'
        else:
            state = 'unobserved'
        weight = cat.weights(k,year=year,known=owned,previous=k in previous,betharian=betharian,
            neighbor=k in neighbors,ethic=ethic,supremacy='tr_supremacy_adopt' in now.get('traditions',()))
        return dict(state=state,offered=bit('offered'),researching=bit('researching'),
                    eligible=bit('eligible'),tier_open=open_now,area=area,tier=t.tier,
                    prerequisite_not_confirmed=missing,or_not_confirmed=needs_or,
                    gate=cat._gate(k,hull,betharian),weight=weight)

    relevant = set().union(groups['offered'],groups['researching'],targets)
    routes = {}
    def explore(key):
        t = cat.rows[key]
        for dep in set(t.pre).union(*t.alternatives):
            if dep not in relevant:
                relevant.add(dep)
                explore(dep)
    for key in list(relevant):
        explore(key)
    # An absent watched key only establishes nonownership when the report
    # includes that mask. Do not assume unchecked tier chains have been paid.
    omitted = set()
    if partial:
        for k in relevant-owned:
            t = cat.rows[k]
            a = t.subject(hull)
            if (k not in scope or 'researched' not in now) and k not in groups['researching']:
                if a not in tiers or not t.tier or t.tier<=max(tiers[a],default=0):
                    if not cat._gate(k,hull,betharian):
                        omitted.add(k)
    def quote(target,credit,deposits=betharian):
        rejected = {}
        alternatives = []
        for required in set(_paths(cat,(target,),owned|credit,hull,rejected,deposits)):
            bill = _bill(cat,required,owned,tiers,hull,months,partial,deposits)
            bill['core'] = sorted(required)
            alternatives.append(bill)
        choices = sorted(alternatives,key=lambda x:(x['points'],x['projects'],x['core']))
        return (choices[0] if choices else None), rejected

    for key in targets:
        t = cat.rows[key]
        rec = dict(name=NAMES.get(key,key), **status(key))
        if hull=='other' and key not in owned:
            rec.update(result='unsupported_hull',floor=None)
        elif t.levels!=1:
            n = levels.get(key,0)
            capped = t.levels!=-1 and n>=t.levels
            measured = isinstance(now.get('researched'),dict) and key in groups['researched']
            exact = measured or not partial and isinstance(known,dict) and key in start
            unknown = not capped and not exact and not definitely_missing(key)
            rec.update(result='repeatable_level_unknown' if unknown else 'level_cap' if capped else 'repeatable',
                       floor=None,limit=t.levels,known_min=n,group_factor=t.group_factor,
                       next_level_cost=None if capped or unknown else t.level_cost(n+1))
        else:
            floor, rejected = quote(key,omitted)
            rec.update(result='assumed_start' if key in assumed else 'owned' if key in owned else 'blocked' if floor is None else
                       'ownership_unknown' if key in omitted else 'screened',
                       floor=floor,rejected=rejected)
            if betharian is None:
                no_deposit = quote(key,omitted,False)[0]
                if no_deposit!=floor:
                    rec['without_betharian'] = no_deposit
            if partial:
                rec['if_unobserved_core_missing'] = quote(key,set())[0]
        routes[key] = rec

    return dict(date=date,months=months,hull=hull,baseline='generic_start' if known is None else 'provided',
        partial=partial,watch_source=source,known=sorted(owned-assumed),assumed_start=sorted(assumed),
        omitted=sorted(omitted),reported_tech_count=counts.get('num_researched_techs'),
        unmonitored=sorted(relevant-owned-scope) if partial else [],betharian=betharian,
        thresholds=cat.threshold,base_options=cat.options,
        observed_options={a:counts.get('options_'+a) for a in AREAS},
        invalid_ordinary_offers=invalid,warnings=problems,targets=routes,
        checks={k:status(k) for k in sorted(relevant)},
        assumptions=[
            '普通机械舰按标准舰体。只算正常科研，不计残骸、事件和特殊赠送。',
            '项目数含过档科技，不是刷新轮次。不同学科不能互抵，多个目标的前置重合不能直接相加。',
            '每档按不同科技计数。填充项忽略前置与未解析条件，可能无法实际同时抽到。',
            '矿床未知时允许使用贝塞里安科技，另列无矿时有变化的项目。两种情景都假定考察期内条件不变。',
            '点数为未完成项目的基础面值，月均按剩余窗口均摊。忽略在研进度、库存科研、费用与速度修正。',
            '部分月报为乐观推演。未监测的可达前置允许已知，临界档允许差一项。缺失情景只补回未监测核心。',
            '权重只乘识别出的条件。未给邻居、思潮和上轮选项按未命中处理。权重不是抽取概率。',
            '异常卡仅指普通抽取规则冲突，可能另有特殊渠道。未知舰体不套用常规舰船路线。'
        ])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,default=DEFAULT_GAME)
    for option in ('known','snapshot','watched'):
        p.add_argument('--'+option,type=Path)
    p.add_argument('--hull', choices=('standard','bio','other'))
    p.add_argument('--target',action='append')
    p.add_argument('--complete',action='store_true')
    p.add_argument('--betharian',action=argparse.BooleanOptionalAction,default=None)
    args = p.parse_args()
    def read_json(path):
        return json.loads(path.read_text(encoding='utf-8-sig')) if path else None
    snapshot = read_json(args.snapshot)
    if isinstance(snapshot,list):
        if not snapshot:
            p.error('empty snapshot series')
        snapshot = snapshot[-1]
    print(json.dumps(race_report(Catalog(args.game),known=read_json(args.known),
        snapshot=snapshot,watched=read_json(args.watched),hull=args.hull,
        targets=args.target or TARGETS,complete=args.complete,betharian=args.betharian),
        ensure_ascii=False,allow_nan=False))


if __name__=='__main__':
    main()
