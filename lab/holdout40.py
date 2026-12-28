"""Pre-register a matched job-order experiment, then score a new gap."""
import argparse
import hashlib
import json
from pathlib import Path

from .window36 import compare, METRICS


def predict(training, gap):
    spec = training["spec"]
    if (training["other"] != "LF" or spec["order"] != "FL" or gap <= 0
            or gap == spec["gap"] or len(training["net_during"]) != len(METRICS)):
        raise ValueError("need a different gap and paired FL/LF interventions")
    return dict(build=spec["build"], seed=spec["seed"], fit_gap=spec["gap"],
                gap=gap, fit_logs=training["sha"], metrics=list(METRICS),
                proxy=[3*gap, -4*gap, 0, 0, 0, 0],
                scaled=[x*gap/spec["gap"] for x in training["net_during"]])


def evaluate(plan, observed):
    spec = observed["spec"]
    if (any(plan[k] != spec[k] for k in ("gap","seed","build"))
            or observed["other"] != "LF" or spec["order"] != "FL"
            or set(observed["sha"]) & set(plan["fit_logs"])
            or len(set(observed["sha"])) != 2 or plan["metrics"] != list(METRICS)):
        raise ValueError("not a matched holdout")
    for pos, expected in [("11", [[150,60],[150,60]]),("12", [[250,60],[150,160]]),
                          (str(12+plan["gap"]), [[250,160],[250,160]])]:
        if observed["employment"][pos] != expected:
            raise ValueError("unmatched job counts for this calibration")
    actual=observed["net_during"]
    residuals={k:[p-x for p,x in zip(plan[k],actual,strict=True)] for k in ("proxy","scaled")}
    stock=observed["alloy_stock_delta"]-observed["initial_stock_delta"]
    return dict(observed=observed, prediction_minus_actual=residuals,
                stock_minus_flow=stock-actual[0], scope="paired net flows only")


def main():
    p=argparse.ArgumentParser()
    p.add_argument("profiles",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("--register",type=int)
    p.add_argument("--score",nargs=2)
    a=p.parse_args()
    if a.register and not a.score:
        data=predict(compare(a.profiles/"win36a", a.profiles/"win36b"),a.register)
        with a.plan.open("x",encoding="utf8") as f:
            json.dump(data,f,indent=2)
    elif a.score and not a.register:
        raw=a.plan.read_bytes()
        plan=json.loads(raw)
        if plan!=predict(compare(a.profiles/"win36a",a.profiles/"win36b"),plan["gap"]):
            raise ValueError("plan changed")
        data=evaluate(plan,compare(*(a.profiles/x for x in a.score)))
    else:
        p.error("use --register or --score")
    print(json.dumps(dict(plan_sha=hashlib.sha256(a.plan.read_bytes()).hexdigest(),data=data)))


if __name__=="__main__":
    main()
