"""Compare one frozen model at a time on native NumPy and CUDA sample paths.

python -B -m research.verify17 --models run17 --out parity17.json
Exact matches are required for masks, action indices and baseline decisions.
Floating checks use atol + rtol * abs(CPU value). Report differences rather
than treating a shared random seed as proof of identical samples.
"""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
if __name__=='__main__':
    for var in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
        os.environ[var]='1'
import numpy as np
if __package__:
    from . import fit17 as fit
else:
    import fit17 as fit


def compare(cpu,gpu,*,atol=0.,rtol=0.,floating=False,limit=3):
    if cpu.shape!=gpu.shape:
        raise ValueError('Native tensor dimensions differ')
    report={'elements':cpu.size}
    if floating:
        # Invalid legal slots may contain -inf. Compare the masks separately.
        both=np.isfinite(cpu)&np.isfinite(gpu)
        a,b=cpu[both].astype(np.float64),gpu[both].astype(np.float64)
        error=np.abs(a-b)
        differences=np.zeros_like(both)
        differences[both]=error>atol+rtol*np.abs(a)
        report.update(finite_pairs=len(error),max_abs_error=float(error.max(initial=0)),
                      unequal_finite=int((error>0).sum()))
    else:
        differences=cpu!=gpu
    examples=[]
    for pos in np.flatnonzero(differences)[:limit]:
        idx=np.unravel_index(pos,cpu.shape)
        examples.append(dict(index=[int(i) for i in idx],cpu=cpu[idx].item(),cuda=gpu[idx].item()))
    report.update(mismatches=int(differences.sum()),examples=examples)
    return report


def check_split(cp,module,host,device,n,seed,shift,atol,rtol):
    cpu=fit.sample(module,np,n,seed,shift=shift)
    gpu=fit.sample(module,cp,n,seed,shift=shift)
    convert=np.asarray if cp is np else cp.asnumpy
    native=tuple(convert(x) for x in gpu)
    a,b=np.isfinite(cpu[1]),np.isfinite(native[1])
    pc=fit.predict(np,host,cpu[0],a)
    pg=convert(fit.predict(cp,device,gpu[0],cp.isfinite(gpu[1])))
    # Isolate differences in network inference from sample-generation drift.
    fixed=convert(fit.predict(cp,device,cp.asarray(cpu[0]),cp.asarray(a)))
    tol=dict(floating=True,atol=atol,rtol=rtol)
    fields=dict(features=compare(cpu[0],native[0],**tol),
                legal=compare(a,b),utility=compare(cpu[1],native[1],**tol),
                baseline=compare(cpu[2],native[2]),prediction=compare(pc,pg),
                same_cpu_input_prediction=compare(pc,fixed))
    return dict(n=n,seed=seed,shift=shift,fields=fields,
                ok=all(f['mismatches']==0 for f in fields.values()))


def domain(cp,root,name,summary,splits,atol,rtol):
    module=importlib.import_module((__package__+'.' if __package__ else '')+name)
    detail=summary['domains'][name]
    path=root/(name+'.npz')
    if (detail['domain']!=module.DOMAIN or tuple(detail['actions'])!=module.NAMES
            or detail['weights']!=path.name or hashlib.sha256(path.read_bytes()).hexdigest()!=detail['sha256']):
        raise ValueError('Weights or model metadata differ from fit record')
    host=fit.load(np,module,path)
    device=fit.load(cp,module,path)
    if detail['features']!=host['mean'].size:
        raise ValueError('Unexpected feature width')
    checks={}
    for split in splits:
        n=summary['train' if split=='train' else 'eval']
        seed=detail[dict(train='train_seed',holdout='eval_seed',shift='shift_seed')[split]]
        checks[split]=check_split(cp,module,host,device,n,seed,split=='shift',atol,rtol)
    return dict(ok=all(v['ok'] for v in checks.values()),splits=checks,
                sha256=detail['sha256'],cases=sum(v['n'] for v in checks.values()))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models',type=Path,required=True)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--domains',nargs='+',choices=fit.DOMAINS,default=fit.DOMAINS)
    parser.add_argument('--splits',nargs='+',choices=('train','holdout','shift'),
                        default=('train','holdout','shift'))
    parser.add_argument('--atol',type=float,default=1e-5)
    parser.add_argument('--rtol',type=float,default=1e-5)
    args=parser.parse_args()
    if (not all(np.isfinite(v) and v>=0 for v in (args.atol,args.rtol))
            or len(set(args.domains))!=len(args.domains) or len(set(args.splits))!=len(args.splits)):
        parser.error('Invalid tolerances or duplicate selections')
    import cupy as cp
    summary=json.loads((args.models/'summary.json').read_text(encoding='utf8'))
    if summary['backend']!='cuda':
        parser.error('Expected GPU training receipts')
    dev=cp.cuda.runtime.getDeviceProperties(cp.cuda.Device().id)['name']
    report=dict(atol=args.atol,rtol=args.rtol,numpy=np.__version__,cupy=cp.__version__,
                device=dev.decode() if isinstance(dev,bytes) else str(dev),domains={})
    for name in args.domains:
        try:
            d=domain(cp,args.models,name,summary,args.splits,args.atol,args.rtol)
        except (ValueError,KeyError,ImportError,OSError,RuntimeError) as exc:
            d=dict(ok=False,cases=0,error=type(exc).__name__,message=str(exc)[:300])
        report['domains'][name]=d
        cp.get_default_memory_pool().free_all_blocks()
    report['ok']=all(d['ok'] for d in report['domains'].values())
    report['cases']=sum(d['cases'] for d in report['domains'].values())
    payload=json.dumps(report,allow_nan=False)
    if args.out:
        with args.out.open('x',encoding='utf8') as f:
            f.write(payload+'\n')
    print(payload)
    return int(not report['ok'])


if __name__=='__main__':
    raise SystemExit(main())
