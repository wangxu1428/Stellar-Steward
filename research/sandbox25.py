"""Original two-colony investment sandbox for counterfactual research.

Each trajectory carries its own inventories, a project or transfer in progress,
workforce, research levels and shortage months across up to 240 settlements.
No save parser, game assets, language model or game client in the hot loop.
"""
import numpy as np
if __package__:
    from .invest25 import OPTIONS, ROLES, rank
else:
    from invest25 import OPTIONS, ROLES, rank

INPUTS=('minerals','energy','goods','alloys','spare','vacancies','mineral_rate',
        'energy_rate','goods_rate','base_science','size','war_start','war_duration','alloy_rate')
OUTPUTS=('minerals','energy','goods','alloys','spare','vacancies','lab','forge',
         'mine','power','progress','levels','shortage','projects','transfers',
         'local','pending','wait','science','war_deficit','path')
INDEX={k:i for i,k in enumerate(OUTPUTS)}
MOVES=('local','cross','build')


def sample(n,seed=2508):
    rng=np.random.default_rng(seed)
    columns=[rng.integers(lo,hi+1,n,dtype=np.int32) for lo,hi in
             [(0,2000),(0,1300),(0,500),(0,600),(0,12),(0,255),(4,42),
              (1,25),(0,14),(15,110),(50,250),(10,220),(0,60),(4,4)]]
    return np.stack(columns)


def table(months):
    if type(months) is not int or not 1<=months<=240:
        raise ValueError('Invalid duration')
    menu=np.full((months,2,len(OPTIONS)),-1,np.int32)
    for t in range(months):
        for j,mode in enumerate(('peace','industry')):
            for k,(role,action,*_) in enumerate(rank(months-t,mode)):
                menu[t,j,k]=3*ROLES.index(role)+MOVES.index(action)
    return menu


def validate(data,policy):
    if not isinstance(data,np.ndarray) or data.dtype!=np.int32 or data.ndim!=2 or data.shape[0]!=len(INPUTS) or not data.shape[1]:
        raise ValueError('Expected signed int32 columns')
    if policy not in (0,1,2) or data.min()<0 or data.max()>100000 or data[4].max()>100 or data[5].max()>255:
        raise ValueError('Scenario out of range')


def simulate(data,months=240,policy=2,trace=None,*,plans=None):
    """0 preserves the opening workforce. 1 fills local jobs. 2 uses the frontier."""
    validate(data,policy)
    if plans is not None and (months!=240 or policy!=2 or plans.shape!=(data.shape[1],)
                              or plans.dtype.kind!='i' or plans.min()<0 or plans.max()>255):
        raise ValueError('Expected four two-bit orders')
    menu=table(months)
    m,e,c,a,p,v,mi,ei,ci,base,size,war,duration,ai=data.copy()
    out=np.zeros((len(OUTPUTS),len(m)),np.int32)
    jobs=out[6:10]
    sci,level,miss,built,moved,local,pending,wait,total,deficit,path=out[10:]
    construction=np.zeros_like(m)
    pending.fill(-1)
    ids=np.arange(len(m))
    for t in range(months):
        w=(t>=war)&(t<war+duration)
        done=(pending>=0)&(wait==0)
        jobs[pending[done],ids[done]]+=1
        pending[done]=-1
        construction[done]=0
        mode=(w|(a<100)).astype(np.int32)
        capex=policy==2
        if plans is not None:
            # Synthetic curriculum. One new tranche every two years.
            p+=int(t>0 and t%24==0)
            choice=(plans>>(2*(t//60)))&3
            mode=np.where(choice==1,1,np.where(choice==2,0,mode))
            capex=choice!=3
        eligible=(p>0)&(pending<0)&(policy>0)
        order=np.full_like(m,-1)
        for k in range(len(OPTIONS)):
            code=menu[t,mode,k]
            r,act=code//3,code%3
            slot=1<<(r*2+act)
            ok=eligible&(code>=0)&((act==0)|capex)
            ok &= ((r!=0)|(ci>=2*(jobs[0]+1)))&((r!=1)|(mi+5*jobs[2]>=6*(jobs[1]+1)))
            ok &= np.where(act==2,(m>=600)&(ei+5*jobs[3]>=2*(built+1)),(v&slot)!=0)
            ok &= (act!=1)|(e>=250)
            order[ok]=code[ok]
            eligible &= ~ok
        yes=order>=0
        r,act=order//3,order%3
        here=yes&(act==0)
        cross=yes&(act==1)
        build=yes&(act==2)
        v &= ~np.where(here|cross,1<<(r*2+act),0)
        p-=yes
        jobs[r[here],ids[here]]+=1
        pending[cross|build]=r[cross|build]
        wait[cross]=2
        wait[build]=12
        construction[build]=1
        m-=400*build
        e-=150*cross
        local+=here
        moved+=cross
        built+=build
        m+=mi+5*jobs[2]-6*jobs[1]
        c+=ci-2*jobs[0]
        e+=ei+5*jobs[3]-2*(built-construction)
        a+=ai+3*jobs[1]-12*w
        deficit+=a<0
        miss+=(m<0)|(c<0)|(e<0)|(a<0)
        for stock in (m,c,e,a):
            np.maximum(stock,0,out=stock)
        income=(base+4*jobs[0])*(100+2*np.minimum(level,10))//100
        total+=income
        sci+=income
        cost=900+3*np.maximum(size-100,0)+75*level
        advance=sci>=cost
        level+=advance
        sci-=cost*advance
        wait-=wait>0
        path[:]=(path*31+order+1)%1000003
        out[:6]=m,e,c,a,p,v
        if trace is not None:
            trace.append((int(order[0]),out[:,0].tolist()))
    return out


CUDA=r"""
extern "C" __global__ void rollout(const int* x, const int* menu, int* out,
                                   int n, int months, int policy) {
 int i=blockIdx.x*blockDim.x+threadIdx.x;
 if(i>=n) return;
 #define X(j) x[(j)*n+i]
 int m=X(0),e=X(1),c=X(2),a=X(3),p=X(4),v=X(5);
 int mi=X(6),ei=X(7),ci=X(8),base=X(9),size=X(10),war=X(11),duration=X(12),ai=X(13);
 int lab=0,forge=0,mine=0,power=0,sci=0,level=0,miss=0,built=0,moved=0,local=0;
 int pending=-1,wait=0,total=0,deficit=0,path=0,construction=0;
 for(int t=0;t<months;t++){
    bool w=t>=war && t<war+duration;
    if(wait==0 && pending>=0){
        lab+=pending==0; forge+=pending==1; mine+=pending==2; power+=pending==3;
        pending=-1; construction=0;
    }
    int order=-1;
    int style=0;
    if(policy==3){
        p+=(t>0 && t%24==0);
        style=(X(14)>>(2*(t/60)))&3;
    }
    if(p>0 && pending<0 && policy>0){
       int regime=style==1?1:(style==2?0:(w||a<100));
       int offset=(t*2+regime)*10;
       #pragma unroll
       for(int k=0;k<10;k++){
          int code=menu[offset+k];
          if(code<0) break;
          int r=code/3,act=code%3;
          if(act && (policy==1 || style==3)) continue;
          if((r==0 && ci<2*(lab+1))||(r==1 && mi+5*mine<6*(forge+1))) continue;
          if(act==2 ? (m<600 || ei+5*power<2*(built+1)) : !(v&(1<<(r*2+act)))) continue;
          if(act==1 && e<250) continue;
          order=code;
          p--;
          if(act!=2) v&=~(1<<(r*2+act));
          if(!act){ local++; lab+=r==0; forge+=r==1; mine+=r==2; power+=r==3; }
          else{
             pending=r;
             if(act==1){ moved++; wait=2; e-=150; }
             else{ built++; wait=12; m-=400; construction=1; }
          }
          break;
       }
    }
    m+=mi+5*mine-6*forge;
    c+=ci-2*lab;
    e+=ei+5*power-2*(built-construction);
    a+=ai+3*forge-12*w;
    deficit+=a<0;
    miss+=m<0||e<0||c<0||a<0;
    m=max(m,0);e=max(e,0);c=max(c,0);a=max(a,0);
    int income=(base+4*lab)*(100+2*min(level,10))/100;
    total+=income; sci+=income;
    int cost=900+3*max(size-100,0)+75*level;
    if(sci>=cost){level++;sci-=cost;}
    wait-=wait>0;
    path=(path*31+order+1)%1000003;
 }
 #define O(j,b) out[(j)*n+i]=b
 O(0,m);O(1,e);O(2,c);O(3,a);O(4,p);O(5,v);O(6,lab);O(7,forge);O(8,mine);O(9,power);
 O(10,sci);O(11,level);O(12,miss);O(13,built);O(14,moved);O(15,local);
 O(16,pending);O(17,wait);O(18,total);O(19,deficit);O(20,path);
}
"""


def prepare(cp,data,months=240):
    validate(data,2)
    if len(OPTIONS)!=10:
        raise ValueError('Recompile the candidate loop')
    x=cp.asarray(np.ascontiguousarray(data))
    options=cp.asarray(table(months))
    out=cp.empty((len(OUTPUTS),data.shape[1]),dtype=cp.int32)
    kernel=cp.RawKernel(CUDA,'rollout')
    def run(policy):
        if policy not in (0,1,2):
            raise ValueError('Unknown policy')
        n=x.shape[1]
        kernel(((n+127)//128,),(128,),(x,options,out,np.int32(n),np.int32(months),np.int32(policy)))
        return out
    return run


def narrative(data,months=240,policy=2):
    """Render the first trajectory after settlement, without logging in the kernel."""
    trace=[]
    simulate(data[:,:1],months,policy,trace)
    labels=('物理科研','合金铸造','采矿','发电')
    actions=('本地调岗','跨星调度','开工')
    lines=['双星球经济实验记录。数值采用情景参数。']
    for month,(order,values) in enumerate(trace,1):
        state=dict(zip(OUTPUTS,values,strict=True))
        if order<0 and month%12 and month!=months:
            continue
        decision='维持' if order<0 else actions[order%3]+' · '+labels[order//3]
        lines.append(f'第 {month:3d} 月  {decision}  矿物 {state["minerals"]}  能量 {state["energy"]}  '
                     f'消费品 {state["goods"]}  合金 {state["alloys"]}  '
                     f'待安排 {state["spare"]}  剩余工期或路程 {state["wait"]} 月  '
                     f'研究等级 {state["levels"]}  累计短缺 {state["shortage"]} 月')
    return '\n'.join(lines)


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seed',type=int,default=2508)
    cli.add_argument('--policy',type=int,choices=range(3),default=2)
    cli.add_argument('--months',type=int,default=240)
    args=cli.parse_args()
    print(narrative(sample(1,args.seed),args.months,args.policy))
