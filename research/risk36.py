"""Observable war-reserve hypothesis. Evaluate independently of the labels used for attribution."""
import argparse
import json
from pathlib import Path
import numpy as np

from . import tools32 as e, contrast33, trace36

sim = e.sim


def reserve(case, fit, *, full=False):
    s,tape,times = case
    seen = np.zeros(len(s.alloy),bool)
    span = int(np.median(fit["war_span"]))
    price = round(fit["gross_use"])
    history = []
    for i,tm in enumerate(times):
        v = sim.see(s,tape,i,tm)
        seen |= v.war>0
        # Fixed ex ante risk scenarios. Never consult future demands, menus or onset.
        extra = np.where(seen,0,price*min(span,v.left)*(1. if full else .55))
        orders = sim.forecast(v._replace(reserve=v.reserve+extra))
        act = 2*np.searchsorted(e.BITS,sim.pick(v,orders))+orders%2
        history.append(act)
        s = e.dispatch(v,act,(times+(240,))[i+1]-tm,tape)
    return s,np.stack(history)


def finish(case, path):
    """Earliest month after which both floors hold continuously to 240.

    Interpolate within each nonuniform decision interval. Carry state only via
    full settlement windows, so a partial month query cannot grant a tech early.
    Failed episodes keep the sentinel 241. This measures the surrogate, not victory.
    """
    s,tape,times = case
    last = np.zeros(len(s.alloy),int)
    for i,tm in enumerate(times):
        v = sim.see(s,tape,i,tm)
        for m in range(1,(times+(240,))[i+1]-tm+1):
            s = e.dispatch(v,path[i],m,tape)
            last[~sim.score(s)] = tm+m
    return last+1


def comparison(y, base):
    return dict(n=len(y),success=int(y.sum()),forecast=int(base.sum()),
                gained=int((y&~base).sum()),lost=int((base&~y).sum()))


def evaluate(fit, folder, index=100, size=8192):
    result = {}
    for hard,domain in enumerate(("fit","test")):
        case = sim.prepare(fit[domain],192,94000000+index*2+hard,bool(hard))
        reference = trace36.rule_path(case)
        baseline = sim.score(e.replay(case,reference))
        with np.load(folder/f"blind-{index}-{domain}.npz",allow_pickle=False) as f:
            model = f["actions"]
            won = sim.score(e.replay(case,model))
            unique = won & ~f["rule_union"] & ~f["base"]
            np.testing.assert_array_equal(won,f["trained"])
        common = baseline & won
        speed = finish(case,model)
        np.testing.assert_array_equal(speed<=240,won)
        delta = speed[common]-finish(case,reference)[common]
        info = dict(model=comparison(won,baseline),unique=int(unique.sum()),
                    common=len(delta),faster=int((delta<0).sum()),slower=int((delta>0).sum()),
                    tied=int((delta==0).sum()),delta_sum=int(delta.sum()))
        prior = fit["fit"]
        alternatives = {name:reserve(case,prior,full=full)[0] for name,full in [("expected",False),("full",True)]}
        alternatives["search"] = contrast33.play(case,prior,32,360600+hard,"gap")[0]
        residual = unique.copy()
        for name,end in alternatives.items():
            success = sim.score(end)
            residual &= ~success
            info[name] = dict(comparison(success,baseline),covered=np.flatnonzero(unique&success).tolist())
        info["residual"] = np.flatnonzero(residual).tolist()
        # The new seeds are for testing the fixed observable reserve rules only.
        check = sim.prepare(fit[domain],size,360800+hard,bool(hard))
        base = sim.score(sim.play(check,sim.forecast)[0])
        info["fresh"] = {name:comparison(sim.score(reserve(check,prior,full=full)[0]),base)
                         for name,full in [("expected",False),("full",True)]}
        result[domain] = info
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("fit",type=Path)
    cli.add_argument("folder",type=Path)
    cli.add_argument("output",type=Path)
    cli.add_argument("--index",type=int,default=100)
    a = cli.parse_args()
    result = evaluate(json.loads(a.fit.read_bytes()),a.folder,a.index)
    with a.output.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2)
    print(result)
