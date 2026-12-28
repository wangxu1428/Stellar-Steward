"""Synthetic, fully observed mobilization curriculum. Four 60-month orders."""
import numpy as np
if __package__:
    from . import sandbox25 as s
else:
    import sandbox25 as s


def scenarios(n,seed,hard=False):
    x=s.sample(n,seed)
    rng=np.random.default_rng(seed+1001)
    x[0]=rng.integers(400,1800,n)
    x[4]=rng.integers(2,8,n)
    x[6]=rng.integers(10,32,n)
    x[7]=rng.integers(4,18,n)
    x[8]=rng.integers(3,12,n)
    x[9]=rng.integers(25,90,n)
    x[10]=rng.integers(100,225,n)
    x[11]=rng.integers(100,165,n)
    x[12]=rng.integers(30,70,n)
    x[13]=rng.integers(3,7,n)
    if hard:
        x[10]=rng.integers(230,320,n)
        x[11]=rng.integers(55,95,n)
        x[12]=rng.integers(65,100,n)
    # Independent mission requirements, visible at decision time.
    science=240*x[9]+rng.integers(1600,4200,n)
    reserve=x[3]+240*x[13]-12*x[12]+rng.integers(350,1550,n)
    return x,science.astype(np.int32),np.maximum(250,reserve).astype(np.int32)


def features(task):
    x,sci,res=task
    return np.vstack((x/np.array([1800,1300,500,600,8,255,32,18,12,90,250,180,100,7])[:,None],
           ((x[5]>>np.arange(8)[:,None])&1),(sci-240*x[9])/4200,
           (res-x[3]-240*x[13]+12*x[12])/1550)).T.copy().astype(np.float32)


def teacher(task):
    # A staged heuristic from the research/industrial pivot pattern.
    # No human replay labels are claimed. Later stages rebuild reserves.
    x,sci,res=task
    guard=(x[11]<90)|(x[3]<100)|(x[8]<4)
    return np.where(guard,1+4*2+16,2+4+16).astype(np.int64)


def grade(xp,output,science,reserve):
    """Unclipped shortages fail even if later recovery refills the stockpile."""
    a,points,short=output[3],output[18],output[12]
    capital=400*output[13]+150*output[14]
    success=(a>=reserve)&(points>=science)&(short==0)
    distance=(xp.maximum(reserve-a,0)/1500+xp.maximum(science-points,0)/4200+short/120)
    # Lexicographic separation: every success dominates every failure.
    reward=xp.where(success,2-capital/12000,-xp.minimum(2,distance))
    return success,capital,reward.astype(xp.float32)


class Engine:
    def __init__(self,cp):
        self.cp=cp
        self.menu=cp.asarray(s.table(240))
        self.kernel=cp.RawKernel(s.CUDA,'rollout')

    def run(self,x,plans):
        cp=self.cp
        n=plans.size
        if x.shape!=(14,n) or x.dtype!=cp.int32 or plans.dtype!=cp.int32:
            raise ValueError('Malformed device batch')
        augmented=cp.concatenate((x,plans.reshape(1,n)),axis=0)
        out=cp.empty((len(s.OUTPUTS),n),cp.int32)
        self.kernel(((n+127)//128,),(128,),(augmented,self.menu,out,np.int32(n),np.int32(240),np.int32(3)))
        return out

    def scores(self,task):
        cp=self.cp
        state,science,reserve=map(cp.asarray,task)
        parts=[]
        for start in range(0,state.shape[1],2048):
            x=state[:,start:start+2048]
            n=x.shape[1]
            out=self.run(cp.repeat(x,256,axis=1),cp.tile(cp.arange(256,dtype=cp.int32),n))
            result=grade(cp,out.reshape(out.shape[0],n,256),
                         science[start:start+n,None],reserve[start:start+n,None])
            parts.append(cp.stack(result).astype(cp.float32))
        return cp.concatenate(parts,axis=1)


def parity(engine):
    cp=engine.cp
    for hard in (False,True):
        task=scenarios(512,877+int(hard),hard)
        x,sci,res=task
        plans=np.arange(512,dtype=np.int32)%256
        expected=s.simulate(x,plans=plans)
        actual=cp.asnumpy(engine.run(cp.asarray(x),cp.asarray(plans)))
        np.testing.assert_array_equal(actual,expected)
        for a,b in zip(grade(np,expected,sci,res),grade(cp,cp.asarray(actual),cp.asarray(sci),cp.asarray(res)),strict=True):
            np.testing.assert_allclose(cp.asnumpy(b),a,rtol=1e-6,atol=1e-6)
    return 1024
