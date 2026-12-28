"""CuPy warp-per-candidate settlement for the fixed 24-month ledger."""


def project_gpu(p, data):
    """Rebuild dated expenses in one pass if any launch schedule changes."""
    import numpy as np
    cp = p.xp
    if not hasattr(p, '_schedule23'):
        p._schedule23 = cp.ElementwiseKernel(
            'raw int64 stock, raw int64 rate, raw int64 schedule, raw int64 project, '
            'raw int64 cost, raw int64 upkeep, int64 duration',
            'int64 balance', '''
            const long long plan = i / 150, row = plan / 27, g = i % 6;
            const long long month = i / 6 % 25;
            balance = stock[6*row+g] + month*rate[6*row+g] + project[i % 4050];
            for (int ship=1; ship<=2; ++ship) {
                const long long age = month - schedule[plan*4+ship];
                if (age >= 0) balance -= cost[g];
                if (age > duration) balance -= (age-duration)*upkeep[g];
            }''', 'sst_schedule23')
    rates = data['net'].copy()
    rates[:, [3, 1, 4]] -= data['demand']
    out = cp.empty((len(rates), 27, 25, 6), dtype=cp.int64)
    p._schedule23(data['stock'], rates, data['reinforce'], p.projects,
                  p.ship_cost, p.upkeep, np.int64(p.spec['build_days']//30), out)
    return out


SOURCE = r"""
using I = long long;
__device__ __forceinline__ I min25(I x) {
    #pragma unroll
    for (int j=16; j; j/=2) {
        I y=__shfl_down_sync(0xffffffff,x,j);
        if (y<x) x=y;
    }
    return __shfl_sync(0xffffffff,x,0);
}
__device__ __forceinline__ I floor_div(I x, I d) {
    return x<0 ? -1-((-1-x)/d) : x/d;
}
extern "C" __global__ void account(
        const I *flow, const I *buy, const I *sell, const I *cap,
        I *orders, I *runway, I size) {
    // One warp processes all 25 settlement dates for the same plan.
    I id=((I)blockIdx.x*blockDim.x+threadIdx.x)/32;
    if (id>=size) return;
    int t=threadIdx.x%32;
    const I INF=1LL<<60;
    const int priority[5]={2,0,4,1,3};
    I offset=(id/27)*5;
    flow+=id*150; buy+=offset; sell+=offset; cap+=offset;
    orders+=id*12; runway+=id*13;
    I v[6], spare[5], qty[5], bill=0;
    #pragma unroll
    for(int g=0;g<6;++g) v[g]=t<=24?flow[6*t+g]:0;
    #pragma unroll
    for(int g=0;g<5;++g) {
        I s=min25(t>=1 && t<=24 ? floor_div(v[g],1000*t):INF);
        spare[g]=s>0 ? (s>cap[g]?cap[g]:s) : 0;
        qty[g]=(s<0 && buy[g]>0)?(-s>cap[g]?cap[g]:-s):0;
        bill+=qty[g]*buy[g];
        if(t==0) orders[g]=qty[g];
    }
    I gap=-min25(t>=1 && t<=24 ? floor_div(v[5]-bill*(t+(t<24)),t):INF);
    I credit=0;
    #pragma unroll
    for(int k=0;k<5;++k) {
        int g=priority[k];
        I use=(sell[g]>0 && gap>0)?(gap+sell[g]-1)/sell[g]:0;
        if (use>spare[g]) use=spare[g];
        qty[g]-=use;
        credit+=use*sell[g];
        gap-=use*sell[g];
        if(t==0) orders[5+g]=use;
    }
    if(t==0) {orders[10]=bill; orders[11]=credit;}
    bool fail=false;
    #pragma unroll
    for (int g=0;g<6;++g) {
        I b=v[g]+t*(g<5?qty[g]*1000:credit-bill);
        fail|=b<0 || (g==5 && t<24 && b<bill);
        I lowest=min25(t<=24?b:INF);
        if(t==24) runway[1+g]=b;
        if(t==0) runway[7+g]=lowest;
    }
    int bits=__ballot_sync(0xffffffff,t<=24 && fail);
    if(t==0) runway[0]=bits?__ffs(bits)-1:25;
}
"""


def settle_gpu(p, data):
    import numpy as np
    cp = p.xp
    n = data['flow'].shape[0]
    if not hasattr(p, '_accounts23'):
        p._accounts23 = cp.RawKernel(SOURCE, 'account')
    data['orders'] = cp.empty((n, 27, 12), dtype=cp.int64)
    data['runway'] = cp.empty((n, 27, 13), dtype=cp.int64)
    args = tuple(cp.ascontiguousarray(data[k]) for k in
                 ('flow', 'buy', 'sell', 'cap', 'orders', 'runway'))
    p._accounts23(((n*27+3)//4,), (128,), args+(np.int64(n*27),))


def rebuild(p, x):
    """Full recomputation using the same fused kernels as the incremental path."""
    if __package__:
        from . import linked22 as link
    else:
        import linked22 as link
    data = p.inputs(x)
    for stage in ('staff', 'construction', 'reinforce'):
        data[stage] = getattr(p, stage)(*(data[k] for k in link.DEPS[stage]))
    data['flow'] = project_gpu(p, data)
    settle_gpu(p, data)
    data['choice'] = p.choice(*(data[k] for k in link.DEPS['choice']))
    return data
