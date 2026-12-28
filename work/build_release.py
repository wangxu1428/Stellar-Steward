"""Build a portable mod from a local, reviewed game version. Does not install, publish or touch a save."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import sys,os,hashlib,json
from versioncheck import check
if not __debug__:raise SystemExit('Use Python without -O')
snapshot=check()
from rules_check import *
from acceptance import *
from tactical_checks import mix_count,events as combat_trials
from war_checks import cash_cases
from civil_checks import frontiers,edcases,labcases,newpages
from plan10_checks import identities,cases as supply_cases,technology_cases
from joint11_checks import n_fleet,n_routes,n_world,n_joint
from joint12_checks import n_deep,n_reserve,n_pairs,n_duration,n_yard,tech12_stats
from joint13_checks import n_move,n_build,n_draw,n_growth,n_joined,n_cards
from modbuild import stage,root,version,modfile,home
from effect_guard import verify_program,check_examples
from yard14_checks import verify_yard14
from labor14_checks import verify_labor14
from flow14_checks import verify_flow14
from crisis14_checks import verify_crisis14
from joint14_checks import verify_joint14
from hzpages14_checks import verify_hzpages14
from civil14_checks import verify_civil14
from arrival14_checks import verify_arrival14
from hand15_checks import verify_hand15
from campaign15_checks import verify_campaign15
from switch15_checks import verify_switch15
from compare49_checks import verify_compare49
_compare49=verify_compare49()
_joint15_checks=dict(hand=verify_hand15(),campaign=verify_campaign15(),permissions=verify_switch15())
_joint14_checks=dict(depth=verify_program(root),guard=check_examples(),
                     reinforcement=verify_yard14(),staffing=verify_labor14(),
                     settlement=verify_flow14(),contingency=verify_crisis14(),
                     schedules=verify_joint14(),pages=verify_hzpages14(),civil=verify_civil14(),
                     arrival=verify_arrival14())
def digest(data):return hashlib.sha256(data).hexdigest()
def package(out):
    out.mkdir(parents=True,exist_ok=True)
    target=out/f'银河级人工智能-Stellar-Steward-v{version}.zip'
    asset={f.relative_to(root.parent).as_posix():f.read_bytes() for f in sorted(root.rglob('*')) if f.is_file()}
    asset[modfile.name]=modfile.read_bytes()
    asset[root.name+'/玩家指南.md']=(home/'玩家指南.md').read_bytes()
    assert len(asset)==43 and root.name+'/common/scripted_loc/sst_hand_comparison.txt' in asset
    for name,data in asset.items():
        assert name.startswith('stellar_steward') and '..' not in name
        assert not re.search(rb'(?i)(?:[a-z]:[/\\]|Users[/\\]|steamapps[/\\])',data),name
    if target.exists():
        with ZipFile(target) as z:
            if set(z.namelist())!=set(asset) or any(z.read(k)!=v for k,v in asset.items()):
                raise FileExistsError('Choose a clean output directory or bump the release version')
    else:
        with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=9) as z:
            for name,data in sorted(asset.items()):
                z.writestr(ZipInfo(name),data,compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(target) as z:
        assert z.testzip() is None and len(z.namelist())==len(asset)
        assert all(z.read(k)==v for k,v in asset.items())
    info={'game':snapshot['game'],'monitored_inputs':len(snapshot['files']),'snapshot_constants':len(snapshot['values']),'release':version,'joint15':_joint15_checks,'compare49':_compare49,
        'package':target.name,'sha256':digest(target.read_bytes()),'entries':len(asset),'rank_cases':len(options12),
        'scenarios':len(matrix),'menu_simulations':N,'script_events':len(ev),'automation_rules':len(auto),'emergencies':len(exc),
        'blueprints':len(plans),'fleet_budgets':56,'reserve_cases':6,'single_tech_omissions':sum(len(p.req) for p in plans.values()),
        'mixed_budgets':mix_count,'combat_trials':combat_trials,'replays':256,'war_settlements':cash_cases,'war_hooks':len(hidden),
        'identity_entries':380,'route_filters':12,'frontiers':frontiers,'edict_sets':edcases,'research_splits':labcases,'runtime':'unverified',
        'structural_crossings':identities,'supply_searches':supply_cases,'technology_checks':technology_cases,
        'fleet11_checks':n_fleet,'routes11_checks':n_routes,'world11_checks':n_world,'joint11_checks':n_joint,
        'catalog':tech12_stats,'deep_checks':n_deep,'reserve_checks':n_reserve,'joint12_pairs':n_pairs,
        'order_duration_checks':n_duration,'yard_timing_checks':n_yard,'migration_checks':n_move,
        'construction_checks':n_build,'probability_checks':n_draw,'growth_checks':n_growth,
        'long_plan_checks':n_joined,'catalog_route_checks':n_cards,'joint14':_joint14_checks}
    print(json.dumps(info,ensure_ascii=False))
    return target,info
if __name__=='__main__':package(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else home/'dist')
