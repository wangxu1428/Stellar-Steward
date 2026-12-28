"""Offline paired Monte Carlo consumer-goods training on CUDA or NumPy.

python -B -m research.train16 --backend cuda
Use --training and --testing with separate audited profiles for observed flows.
CPU prepares the same samples as rescue14, then scores frozen actions on
independent paths. CUDA handles the 12-step rollouts, reduction and policy fit.
No live orders. No training data or checkpoints leave this process automatically.
"""
import argparse
import hashlib
import json
from pathlib import Path
import time
import numpy as np

if __package__:
    from . import rescue14 as r
else:
    import rescue14 as r


# Input columns are exogenous net, trade cents, price cents (12 each), then
# inventory, cash cents, invoice, cap and the intervention month. Each thread
# compares an action against spreading on exactly the same future price path.
CUDA = r"""
struct Outcome { int success, spent, key; };

__device__ int state(int m,int need,int possible,int cap,int stock,
                     int total,int flow,int price) {
    int k=m-1;
    k=k*4+(need>=1)+(need>=6)+(need>=16);
    int pct=possible*100;
    k=k*4+(pct>=cap)+(pct>=50*cap)+(pct>=100*cap);
    k=k*4+(stock>=6)+(stock>=21)+(stock>=51);
    int goal=100*total, lim=cap*m;
    k=k*5+(goal>=lim)+(goal>=35*lim)+(goal>=75*lim)+(goal>=101*lim);
    int denom=max(1,cap*price);
    return k*3+(flow*100>=50*denom)+(flow*100>=100*denom);
}

__device__ Outcome simulate(const int *row, int action) {
    int stock=row[36], cash=row[37], bill=row[38], cap=row[39], when=row[40];
    Outcome result={0,0,-1};
    for(int i=0;i<12;++i) {
        int net=row[i], flow=row[12+i], price=row[24+i], left=12-i;
        int budget=max(0,cash+min(flow,0)-100);
        int possible=price>0 ? min(cap,budget/price) : 0;
        int invoice=(left==1 ? bill:0);
        int need=max(0,1-stock-net+invoice);
        int total=bill+1-stock-net*left;
        int smooth=max(need,(total+left-1)/left);
        int base=min(smooth,possible), buy=base;
        if(i==when && action!=2) {
            int jit=min(need,possible);
            int q=(action==0 ? 0 : (action==1 ? jit : possible));
            bool distinct=action==0 || (action==1 ? jit>0 : possible>base);
            bool safe=need<=possible ? q>=need : q==0;
            if(distinct && safe && q!=base) {
                result.key=state(left,need,possible,cap,stock,total,flow,price);
                buy=q;
            }
        }
        result.spent+=buy*price;
        stock+=buy+net-invoice;
        cash+=flow-buy*price;
        if(stock<1 || cash<100) return result;
    }
    result.success=1;
    return result;
}

extern "C" __global__ void collect(const int *rows, int n, unsigned long long *stats) {
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n) return;
    const int *row=rows+i*41;
    Outcome base=simulate(row,2);
    // Exact integer sums in units of 1/500000 reward. Signed deltas add
    // modulo 2^64. Host reads signed totals, bounded in validate().
    for(int a=0;a<4;++a) {
        if(a==2) continue;
        Outcome alt=simulate(row,a);
        if(alt.key<0) continue;
        long long wins=alt.success-base.success;
        long long reward=wins*500000-(alt.spent-base.spent);
        unsigned long long *p=stats+4*(4*alt.key+a);
        atomicAdd(p,1ULL);
        atomicAdd(p+1,(unsigned long long)wins);
        atomicAdd(p+2,(unsigned long long)reward);
        atomicAdd(p+3,(unsigned long long)(reward*reward));
    }
}

extern "C" __global__ void select_policy(const long long *stats,int *policy,int n) {
    int i=blockDim.x*blockIdx.x+threadIdx.x;
    if(i>=n) return;
    double best=1e-9;
    int pick=-1;
    for(int a=0;a<4;++a) {
        const long long *p=stats+4*(4*i+a);
        if(p[0]<32 || p[1]<0) continue;
        double hits=p[0], mean=(p[2]/500000.)/hits;
        double variance=fmax(0.,(p[3]/250000000000.)/hits-mean*mean);
        double score=mean-2.*sqrt(variance/hits);
        if(score>best) { best=score; pick=a; }
    }
    policy[i]=pick;
}
"""


def synthetic():
    def market(seed):
        rng=np.random.default_rng(seed)
        # Month-to-month changes and a handful of temporarily unavailable quotes.
        return np.column_stack([rng.integers(-6,17,600),rng.integers(-4,52,600),
                                rng.choice([0,220,240,260,280,360],600,p=[.02,.18,.2,.3,.2,.1])])
    return market(461601),market(461602)


def validate(x):
    # Net and cash flows fit int32 after 12 updates and all bin tests.
    # A rollout spends <= 12*30*5000 cents. With <= 2^20 samples, the
    # squared reward sum is <= 2^20*(500000+1800000)^2 < INT64_MAX.
    if (x.ndim!=2 or x.shape[1]!=3 or len(x)<r.H or x.dtype!=np.int64 or
            np.any(x<[-100000,-100000,0]) or np.any(x>[100000,100000,5000])):
        raise ValueError('Expected bounded int64 market series with nonnegative quotes')


def cuda_fit(x,seed,iterations,batch):
    import cupy as cp
    validate(x)
    if r.H!=12 or r.SIZE!=11520 or r.ACTIONS!=('wait','just_in_time','spread','frontload'):
        raise ValueError('Rescue schema changed')
    if min(iterations,batch)<1 or iterations*batch>2**20 or batch>65536:
        raise ValueError('Oversize training request')
    rng=np.random.default_rng(seed)
    collect=cp.RawKernel(CUDA,'collect')
    select=cp.RawKernel(CUDA,'select_policy')
    stats=cp.zeros((r.SIZE,4,4),dtype=cp.int64)
    policy=cp.empty(r.SIZE,dtype=cp.int32)
    for _ in range(iterations):
        samples=r.sample(rng,x,batch)
        when=rng.integers(r.H,size=batch)
        rows=np.column_stack((*samples,when)).astype(np.int32)
        if rows.shape!=(batch,41) or np.any(rows[:,39]>30) or np.any(rows[:,39]<1):
            raise ValueError('Sample schema changed')
        gpu=cp.asarray(rows,order='C')
        collect(((batch+127)//128,),(128,),(gpu,np.int32(batch),stats))
    select(((r.SIZE+127)//128,),(128,),(stats,policy,np.int32(r.SIZE)))
    q=policy.get().astype(np.int64)
    raw=stats.get().transpose(2,0,1).astype(np.float64)
    raw[2]/=500000.
    raw[3]/=250000000000.
    return dict(policy=q,stats=raw)


def check_cuda():
    """Exercise irregular batch tails, zero prices, late bills and missing funds."""
    x,_=synthetic()
    opts=dict(seed=1564,iterations=4,batch=4099)
    reference=r.improve(x,**opts)
    candidate=cuda_fit(x,**opts)
    np.testing.assert_array_equal(candidate['stats'][:2],reference['stats'][:2])
    np.testing.assert_allclose(candidate['stats'][2:],reference['stats'][2:],rtol=1e-10,atol=1e-10)
    np.testing.assert_array_equal(candidate['policy'],reference['policy'])
    return dict(cases=opts['iterations']*opts['batch'],states=r.SIZE,
                max_stats_error=float(np.max(np.abs(candidate['stats']-reference['stats']))),
                policy_mismatches=0)


def evaluate(y,policy,seed,n):
    paths=r.sample(np.random.default_rng(seed),y,n)
    outcomes={mode:r.run(paths,None,mode) for mode in r.ACTIONS}
    outcomes['safe_spread']=r.run(paths,dict(policy=np.full(r.SIZE,-1,dtype=np.int64)))
    outcomes['learned']=r.run(paths,dict(policy=policy))
    good=outcomes['learned']['success']
    return {mode:dict(successes=int(o['success'].sum()),rate=round(float(o['success'].mean()),6),
                      mean_trade_spent=round(float(o['spent'].mean()),4),
                      learned_only=int((good & ~o['success']).sum()),
                      baseline_only=int((~good & o['success']).sum()))
            for mode,o in outcomes.items()}


def experiment(x,y,*,backend='cuda',iterations=96,batch=4096,eval_count=32768):
    validate(x)
    validate(y)
    if np.array_equal(x,y):
        raise ValueError('Holdout series cannot equal training')
    if (backend not in ('cpu','cuda') or iterations<1 or not 1<=batch<=65536 or
            iterations*batch>2**20 or not 1<=eval_count<=131072):
        raise ValueError('Unsupported backend or sample size')
    detail={}
    if backend=='cuda':
        import cupy as cp
        device=cp.cuda.runtime.getDeviceProperties(cp.cuda.Device().id)['name']
        detail=dict(device=device.decode() if isinstance(device,bytes) else str(device),
                    cupy=cp.__version__,cpu_parity=check_cuda())
    fit=cuda_fit if backend=='cuda' else r.improve
    start=time.perf_counter()
    q=fit(x,seed=462,iterations=iterations,batch=batch)
    elapsed=time.perf_counter()-start
    policy=q['policy']
    policy.flags.writeable=False
    metrics=evaluate(y,policy,250462,eval_count)
    return dict(backend=backend,training_cases=iterations*batch,batch=batch,iterations=iterations,
                training_seed=462,evaluation_seed=250462,fit_seconds=round(elapsed,6),
                evaluation_cases=eval_count,evaluation=metrics,actions=r.ACTIONS,
                changes_from_spread=int((policy>=0).sum()),training_rollouts=4*iterations*batch,
                policy_sha256=hashlib.sha256(policy.astype('<i8').tobytes()).hexdigest(),
                human_actions_observed=False,deployed=False,**detail),policy


def benchmark(x,policy,iterations,batch):
    """Three alternating warm runs. Excludes input audit, compilation and scoring."""
    reference={'seed':462,'iterations':iterations,'batch':batch}
    timings={'cpu':[],'cuda':[]}
    fits={'cpu':r.improve,'cuda':cuda_fit}
    for repeat in range(3):
        results={}
        for mode in (('cpu','cuda') if repeat%2==0 else ('cuda','cpu')):
            begin=time.perf_counter()
            results[mode]=fits[mode](x,**reference)
            timings[mode].append(time.perf_counter()-begin)
            np.testing.assert_array_equal(results[mode]['policy'],policy)
        gpu,cpu=results['cuda']['stats'],results['cpu']['stats']
        np.testing.assert_array_equal(gpu[:2],cpu[:2])
        np.testing.assert_allclose(gpu[2:],cpu[2:],rtol=1e-10,atol=1e-10)
    medians={mode:float(np.median(v)) for mode,v in timings.items()}
    return dict(fit_seconds=timings,median_fit_seconds=medians,
                speedup=medians['cpu']/medians['cuda'],policy_mismatches=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=['cuda','cpu'],default='cuda')
    parser.add_argument('--iterations',type=int,default=96)
    parser.add_argument('--batch',type=int,default=4096)
    parser.add_argument('--eval-count',type=int,default=32768)
    parser.add_argument('--benchmark',action='store_true',help='Repeat full matched CPU and GPU fits')
    for name in ('training','testing','out','policy'):
        parser.add_argument('--'+name,type=Path)
    args=parser.parse_args()
    if bool(args.training)!=bool(args.testing):
        parser.error('Supply both profiles or neither')
    if args.benchmark and args.backend!='cuda':
        parser.error('Benchmark requires CUDA')
    if args.training:
        x,a=r.series(args.training)
        y,b=r.series(args.testing)
        if a['log_hash']==b['log_hash']:
            raise ValueError('Identical experimental log')
        info=dict(source='synthetic purchases with audited monthly flows',
                  training_controller=a['controller'],evaluation_controller=b['controller'],
                  shared_opening=a['baseline']==b['baseline'])
    else:
        x,y=synthetic()
        info=dict(source='fully synthetic monthly flows and purchases')
    report,policy=experiment(x,y,backend=args.backend,iterations=args.iterations,
                             batch=args.batch,eval_count=args.eval_count)
    report.update(info)
    if args.benchmark:
        report['benchmark']=benchmark(x,policy,args.iterations,args.batch)
    if args.testing:
        for key,profile,seed in [('late_evaluation',args.testing,260462),
                                 ('late_training',args.training,270462)]:
            z,_=r.series(profile,start=600,months=120)
            validate(z)
            report[key]=evaluate(z,policy,seed,args.eval_count)
            report[key+'_seed']=seed
    report['spread_regression']=any(
        report[k]['learned']['successes']<report[k]['spread']['successes']
        for k in ('evaluation','late_evaluation','late_training') if k in report)
    payload=json.dumps(report,allow_nan=False)
    if args.policy:
        with args.policy.open('xb') as f:
            np.save(f,policy,allow_pickle=False)
    if args.out:
        with args.out.open('x',encoding='utf8') as f:
            f.write(payload+'\n')
    print(payload)


if __name__=='__main__':
    main()
