"""Independent training seeds and new paired scenarios for each ensemble."""
import json
import argparse
from pathlib import Path
from safetensors.torch import load_file
if __package__:
    from . import dynamic28 as d
    from .train28 import net,run
    from .confirm28 import consensus,evaluate
else:
    import dynamic28 as d
    from train28 import net,run
    from confirm28 import consensus,evaluate


def study(fit,out):
    out.mkdir(exist_ok=False)
    rows=[]
    for group in (1,2,3):
        models=[]
        seeds=[]
        for j in range(3):
            k=610000+group*1000+j*100
            seeds.append(k)
            run(fit,k,out)
            model=net()
            model.load_state_dict(load_file(str(out/f'policy-{k}.safetensors')))
            models.append(model.eval())
        act=consensus(models)
        report=dict(seeds=seeds)
        for hard in (False,True):
            case=d.prepare(fit,8192,820001+group*10+int(hard),hard)
            report['stress' if hard else 'test']=evaluate(case,act)
        rows.append(report)
    return rows


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('fit',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    print(json.dumps(study(json.loads(args.fit.read_text())['fit'],args.out)))
