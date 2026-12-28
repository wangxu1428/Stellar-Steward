"""Matched, retrospective audit of job timing and technology choices on a frozen tape."""
import argparse
from collections import Counter
import json
from pathlib import Path
import numpy as np

from . import tools32 as e

sim = e.sim


def subset(case, ids):
    s,t,ts = case
    return (sim.State(*(x[ids] for x in s)),
            sim.Tape(t.menus[:,ids], *(x[ids] for x in t[1:])), ts)


def rule_path(case, policy=sim.forecast):
    final, history = sim.play(case, policy, True)
    seq = np.stack([np.searchsorted(e.BITS, sim.pick(v,a))*2 + a%2 for v,a in history])
    for a,b in zip(e.replay(case,seq),final,strict=True):
        np.testing.assert_array_equal(a,b)
    return seq


def choices(menus, learned=0):
    if not len(menus):
        yield ()
        return
    bits = int(menus[0]) & ~learned
    for idx, bit in enumerate(e.BITS):
        if (not bits and idx == 0) or bits & int(bit):
            for tail in choices(menus[1:], learned | int(bit)):
                yield (idx,)+tail


def letters(path):
    return "".join(e.TOKENS[i] for i in path)


def margins(s):
    return np.stack((s.alloy-s.reserve, s.research-s.target, s.short),1)


def exact(case, model, rule):
    """Enumerate all legal menus, then every binary job sequence per tech path."""
    s,t,ts = case
    n = len(ts)
    if len(s.alloy) != 1 or n > 14:
        raise ValueError("one short tape required")
    bits = (np.arange(1 << n)[:,None] >> np.arange(n)) & 1
    expanded = e.repeat(case,len(bits))
    same_mix = bits.sum(1) == (model%2).sum()
    same_rule_mix = bits.sum(1) == (rule%2).sum()
    out = dict(paths=0,passing=0,tech_paths=0,feasible_tech=0,nearest_rule=n+1)
    viable = []
    for tech in choices(t.menus[:,0]):
        seq = 2*np.array(tech)+bits
        result = e.replay(expanded,seq.T)
        ok = sim.score(result)
        out["paths"] += len(seq)
        out["passing"] += int(ok.sum())
        out["tech_paths"] += 1
        out["feasible_tech"] += int(ok.any())
        if ok.any():
            dist = (seq!=rule).sum(1)
            i = np.where(ok,dist,n+1).argmin()
            if dist[i] < out["nearest_rule"]:
                out["nearest_rule"] = int(dist[i])
                out["nearest_path"] = letters(seq[i])
                out["changed_months"] = [ts[j] for j in np.flatnonzero(seq[i]!=rule)]
            viable.append((int((seq[ok]%2).sum(1).min()),int((seq[ok]%2).sum(1).max())))
        if np.array_equal(tech, model//2):
            out["model_tech_pass"] = int(ok.sum())
            out["same_count"] = [int((ok & same_mix).sum()), int(same_mix.sum())]
            out["swap_loss"] = int(((bits!=model%2).sum(1)==2)[same_mix & ~ok].sum())
            out["required_job_months"] = [ts[j] for j in range(n) if not np.any(bits[ok,j]!=model[j]%2)]
        if np.array_equal(tech, rule//2):
            out["rule_tech_pass"] = int(ok.sum())
            out["rule_mix_reorder"] = int((ok & same_rule_mix).sum())
    if not viable:
        raise ValueError("missing winning policy")
    out["forge_range"] = [min(x[0] for x in viable),max(x[1] for x in viable)]
    return out


def analyze(case, model, pred):
    _,t,ts = case
    # Swap whole technology paths. A single card change can invalidate later choices.
    paths = dict(model=model, forecast=pred, jobs_only=2*(pred//2)+model%2,
                 tech_only=2*(model//2)+pred%2)
    outcomes = {k:e.replay(case,p[:,None]) for k,p in paths.items()}
    delta = {k:margins(v)[0].tolist() for k,v in outcomes.items()}
    ok = {k:bool(sim.score(v)[0]) for k,v in outcomes.items()}
    if not ok["model"] or ok["forecast"]:
        raise ValueError("wrong contrast")
    jobs,tech = ok["jobs_only"],ok["tech_only"]
    cause = ("either" if jobs and tech else "jobs" if jobs else "tech" if tech else "joint")
    flips = []
    for j,month in enumerate(ts):
        alt = model.copy()
        alt[j] ^= 1
        if not sim.score(e.replay(case,alt[:,None]))[0]:
            flips.append(month)
    times = np.array(ts)
    weight = (240-times-12).clip(min=0)
    resistance = {}
    for name,field,shift in [("early","onset",-6),("late","onset",6),
                             ("longer","duration",6),("dearer","demand",3)]:
        shifted = t._replace(**{field:getattr(t,field)+shift})
        test = case[0],shifted,ts
        resistance[name] = bool(sim.score(e.replay(test,model[:,None]))[0])
    return dict(times=list(ts),model=letters(model),forecast=letters(pred),margins=delta,
                fixed_swap=cause,flip_losses=flips,menu=t.menus[:,0].tolist(),
                forge_counts=[int((p%2).sum()) for p in (model,pred)],
                forge_months=[int(weight@(p%2)) for p in (model,pred)],
                war=[int(x[0]) for x in t[1:]],perturbed=resistance,
                enumeration=exact(case,model,pred))


def audit(fit, folder, index):
    results = []
    for i,domain in enumerate(("fit","test")):
        case = sim.prepare(fit[domain],192,94000000+2*index+i,bool(i))
        with np.load(folder/f"blind-{index}-{domain}.npz",allow_pickle=False) as f:
            seq = f["actions"]
            win = sim.score(e.replay(case,seq))
            np.testing.assert_array_equal(win,f["trained"])
            union = np.logical_or.reduce([sim.score(x) for x in e.grade(case).values()])
            np.testing.assert_array_equal(union,f["rule_union"])
            forecast = rule_path(case)
            for row in np.flatnonzero(win & ~union & ~f["base"]):
                data = analyze(subset(case,[row]),seq[:,row],forecast[:,row])
                results.append(dict(domain=domain,row=int(row),**data))
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("fit",type=Path)
    p.add_argument("folder",type=Path)
    p.add_argument("index",type=int)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    result = audit(json.loads(args.fit.read_bytes()),args.folder,args.index)
    with args.output.open("x",encoding="utf8") as f:
        json.dump(result,f,indent=2)
    print(len(result),Counter(x["fixed_swap"] for x in result))
