"""Replay the two bundled public policies on the same new synthetic cases."""
import argparse
import json
from pathlib import Path
from . import compile49, dynamic28 as sim, league49, search49, tools32

NAMES = {0:'本期等待', 1:'科研 +5', 2:'科研 +7', 4:'合金 +2', 8:'合金 +1', 16:'合金 +4'}


def sample_folder():
    root = Path(__file__).resolve().parents[1]
    private_layout = root/'work'/'training49'
    return private_layout if (private_layout/'example.json').is_file() else root


def run(folder=None, *, seed=992601, n=2048, row=0):
    if n < 1 or not 0 <= row < n or seed < 0:
        raise ValueError('invalid sample selection')
    folder = sample_folder() if folder is None else Path(folder)
    cfg = league49.scenario(json.loads((folder/'example.json').read_bytes())['test'])
    case = sim.prepare(cfg, n, seed, True)
    policies = {'推演规则': sim.forecast}
    for label, tag in (('初版搜索', 'frozen'), ('稳供定价', 'risk')):
        model = search49.Policy.load(folder/('demo-'+tag+'.json'))
        policies[label] = compile49.Compiled(model)
    results = {}
    for name, policy in policies.items():
        state, history = sim.play(case, policy, True)
        steps = []
        for view, command in history:
            card = int(sim.pick(view, command)[row])
            if card and not (view.cards[row] & card):
                raise ArithmeticError('attempted to pick a hidden card')
            steps.append(dict(month=240-view.left, stock=int(view.alloy[row]), war=int(view.war[row]),
                              job='冶炼' if int(command[row]) & 1 else '科研', card=NAMES[card]))
        results[name] = dict(tools32.record(state), steps=steps,
                             passed=bool(sim.score(state)[row]), missing=int(state.short[row]))
    return dict(seed=seed, row=row, results=results, live_approved=False)


def display(result):
    print('合成压力测试。每种策略使用相同的开局和外部事件。')
    print('策略         通过数       有过断供的局数')
    for name, row in result['results'].items():
        print(f"{name}     {row['success']:5}/{row['n']:<6}  {row['short']:5}")
    print(f"\n样本 {result['row']} 的稳供定价轨迹，随机种子 {result['seed']}")
    print('月初    合金库存  战争月耗  岗位    所选科技')
    for step in result['results']['稳供定价']['steps']:
        print(f"{step['month']:3}     {step['stock']:6}    {step['war']:5}    "
              f"{step['job']}    {step['card']}")
    print('这些局只考核合金、科研和断供。模拟器不会读取游戏或下达命令。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, default=992601)
    parser.add_argument('--n', type=int, default=2048)
    parser.add_argument('--row', type=int, default=0)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = run(seed=args.seed, n=args.n, row=args.row)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    else:
        display(result)
