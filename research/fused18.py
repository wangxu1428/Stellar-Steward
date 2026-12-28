"""Fused CUDA utility for warstress18. Other diagnostics use the reference.

Inputs are device-resident war17 opening rows and three finite shock vectors
(enemy pressure, attrition, supply). The caller owns input generation. No
host synchronization, repeated feature table, or materialized monthly ledger.
"""
from functools import lru_cache
import numpy as np

SOURCE=r"""
__device__ __constant__ double C[8]={.26,.92,.14,.44,.70,.68,.23,.10};
__device__ __constant__ double A[8]={.14,1.,.07,.48,.13,.78,.12,.04};
__device__ __constant__ double G[8]={1.,.19,.48,.78,.24,.55,.72,.39};
__device__ __constant__ double Y[8]={0,.08,.02,1.,.12,.40,0,0};
__device__ __constant__ double R[8]={.15,.02,1.,.18,.04,.08,.06,.12};

extern "C" __global__ void campaign(const double *x,const double *pressure,
    const double *attrition,const double *supply,double *out,unsigned n,unsigned draws) {
    unsigned i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=n) return;
    unsigned a=blockIdx.y;
    const double *p=x+16ULL*(i/draws);
    const double own=p[0],enemy=p[1],alloy=p[2],ai=p[3],energy=p[4],ei=p[5],
        maint=p[6],docks=p[7],mega=p[8],repair=p[9],target=p[10],price=p[11],
        people=p[12],ready=p[13],fatigue=p[14],dist=p[15];
    // robust18.legal checks float32 even when the simulator uses doubles.
    bool ok=true;
    switch(a) {
        case 1: ok=float(own)>=float(enemy)*.20f; break;
        case 2: ok=float(ready)<.985f; break;
        case 3: ok=float(alloy)>=92.f && float(docks)>=1.f; break;
        case 4: ok=float(own)>=float(enemy)*.27f && float(ready)>=.52f; break;
        case 5: ok=float(people)<.95f && float(energy)>=100.f; break;
        case 6: ok=float(energy)>=100.f; break;
    }
    if(!ok) {
        out[8ULL*i+a]=__longlong_as_double(0xfff0000000000000ULL);
        return;
    }
    const double commit=C[a],assault=A[a],guard=G[a],yard=Y[a],rate=R[a];
    const double blockade=(a==4),mobilize=(a==5),contract=(a==6);
    const double inc=ai*supply[i],income=ei*supply[i],hazard=attrition[i];
    const double material=maint*(.42+.38*commit)*(1.-contract*.30/fmax(1.,price));
    const double capacity=docks*(1.+2.5*mega)*.42*yard;
    double stock=alloy,cash=energy,active=own*ready,damaged=own*(1.-ready);
    double foe=enemy*pressure[i],q0=0.,q1=0.,q2=0.;
    double losses=0.,front=0.,security=0.,interdiction=0.,opportunity=0.,reserve=0.;
    #pragma unroll 3
    for(int m=0;m<18;++m) {
        active+=q0;
        stock+=inc;
        cash+=income;
        double bill=maint*(.65+.52*commit)+active*.025+mobilize*3.+contract*2.;
        double paid=fmin(cash,bill);
        cash-=paid;
        double used=fmin(stock,material);
        stock-=used;
        double logistics=fmin(paid/fmax(.01,bill),used/fmax(.01,material));
        double fixed=fmin(fmin(damaged,own*repair*rate),fmin(stock/4.,cash/2.));
        stock-=fixed*4.;
        cash-=fixed*2.;
        damaged-=fixed;
        active+=fixed;
        q0=q1;
        q1=q2;
        q2=(m<15 ? fmin(stock/92.,capacity) : 0.);
        stock=fmax(0.,stock-q2*92.);
        double effective=active*(.42+.58*logistics)*(1.+.24*people*mobilize)/(1.+.08*dist*commit);
        double ratio=effective/(effective+foe*(1.+.3*fatigue)+1.);
        double casualties=active*commit*hazard*(.006+.032*(1.-ratio))*(1.+.2*blockade);
        active=fmax(0.,active-casualties);
        losses+=casualties;
        foe=fmax(0.,foe-effective*assault*ratio*.047);
        front+=assault*(ratio*ratio)*6.5;
        security+=guard*ratio*1.6;
        interdiction+=blockade*target*ratio*7.8;
        opportunity=opportunity+blockade*(.16+.43*(1.-ratio)+.045*dist)+mobilize*.24;
        reserve+=(.30*fmax(0.,1.-stock/184.)+.25*fmax(0.,1.-cash/fmax(1.,maint*6.))+.90*(1.-logistics));
    }
    double battle=52.*losses/own;
    double spend=.006*(alloy+inc*18.-stock)+.003*(energy+income*18.-cash);
    double remaining=14.*(active-own*ready)/own;
    out[8ULL*i+a]=front+security+interdiction+remaining-opportunity-battle-spend-reserve;
}
"""


@lru_cache(maxsize=4)
def _kernel(cp):
    return cp.RawKernel(SOURCE,'campaign',options=('--fmad=false',))


def utility(cp,x,shocks,draws):
    """Return [len(x)*draws,8] float64 utilities, -inf for forbidden actions."""
    if (isinstance(draws,(bool,np.bool_)) or not isinstance(draws,(int,np.integer)) or draws<=0
            or not isinstance(x,cp.ndarray) or x.ndim!=2 or x.shape[1]!=16
            or x.dtype.kind!='f' or len(shocks)!=3):
        raise ValueError('Invalid war features or draw count')
    n=len(x)*int(draws)
    if (n>=2**32 or any(not isinstance(v,cp.ndarray) or v.shape!=(n,1)
                         or v.dtype!=cp.float64 for v in shocks)):
        raise ValueError('Expected three float64 [samples*draws,1] shock arrays')
    out=cp.empty((n,8),dtype=cp.float64)
    if n:
        features=cp.ascontiguousarray(x,dtype=cp.float64)
        vectors=tuple(cp.ascontiguousarray(v) for v in shocks)
        _kernel(cp)(((n+127)//128,8),(128,),
                    (features,*vectors,out,np.uint32(n),np.uint32(draws)))
    return out
