"""Integration contract for a local 1.9.1 build, without launching a game."""
import argparse
import json
from pathlib import Path

from .bridge44 import BUILD, bridge, receipts, replay, require


def trial_receipts(server):
    def event(seq,**data):
        row=dict(operation_id='test-order',**data)
        return dict(branch='lab',session='fixture',country=0,player='test-player',
                    operation=row['operation_id'],sequence=seq,
                    reply=dict(status='ok',country_id=0,session_id='fixture',player_id='test-player',
                               data=dict(build_id=BUILD,operations=[row])))
    a=event(1,submitted=True,charge_confirmed=False)
    b=event(2,charge_confirmed=True,charge_raw={'alloys':200000})
    c=event(3,completion_confirmed=True)
    pending=receipts(server,[b,a,b])
    require(pending['observations']==2 and pending['charge_raw']=={'alloys':200000} and
            not pending['completion_evidence'] and pending['review_required'],'premature completion')
    resolved=receipts(server,[c,a,b,b])
    require(resolved['completion_evidence'] and not resolved['review_required'] and
            not resolved['delivery_evidence'],'incorrect completion evidence')
    for wrong in [dict(b,branch='other'),dict(b,player='other'),
                  dict(b,reply=dict(b['reply'],country_id=1)),event(1,submitted=False),
                  dict(b,reply=dict(b['reply'],data=dict(build_id=BUILD,operations=[])))]:
        try:
            receipts(server,[a,wrong])
        except ValueError:
            continue
        raise AssertionError('conflicting or unrelated order accepted')
    return dict(synthetic=True,valid_cases=2,blocked_cases=5)


def run(server,profiles):
    contract=bridge(server,'discover',{})
    require(not contract['reads'] and not contract['frames'],'discovery returned game data')
    result=[replay(server,p) for p in profiles]
    require(len({r['log_sha256'] for r in result})==len(result),'same trace counted twice')
    def total(key):
        return sum(r[key] for r in result)
    def count(key):
        return sum(len(r[key]) for r in result)
    rows=[row for r in result for row in r['outside_monthly_net']]
    return dict(discovery=contract,orders=trial_receipts(server),traces=len(result),
                frames=total('frames'),resource_rows=total('budget_rows'),
                stock_checks=total('stock_checks'),baseline_misses=count('stock_residuals'),
                bounded_misses=count('bounded_misses'),outside_net=len(rows),
                floor_consistent=sum(x['consistent_with_floor'] for x in rows),
                coincidental_matches=sum(x['baseline_matched'] for x in rows),
                stock_gate='blocked' if any(not r['exact_stock'] or r['bounded_misses'] or
                                           r['outside_monthly_net'] for r in result) else 'exact',
                source='recorded lab observations, fixture pipe, production MCP registry',
                online_native_verified=False)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('server',type=Path)
    cli.add_argument('profiles',type=Path,nargs='+')
    print(json.dumps(run(**vars(cli.parse_args())),indent=2))
