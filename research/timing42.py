"""Daily timing for measured flat country production modifiers.

Inputs are incremental contributions to a matched ledger, not total empire income.
The event command, a due event and an on_monthly_pulse_country callback on the
same date occupy different slots. No implicit days/30 pro-rating.
"""
from dataclasses import dataclass,field
from decimal import Decimal


@dataclass
class Budget:
    weights: dict
    day: int=0
    stock: Decimal=Decimal(0)
    income: Decimal=Decimal(0)
    visible: Decimal=Decimal(0)
    until: dict=field(default_factory=dict)

    def __post_init__(self):
        self.weights={k:Decimal(str(v)) for k,v in self.weights.items()}
        if any(not x.is_finite() for x in self.weights.values()):
            raise ValueError('invalid production modifier')

    def change(self,key,days):
        """A positive duration is half-open, -1 is permanent, 0 explicitly removes."""
        if key not in self.weights or type(days) is not int or days < -1:
            raise ValueError('unsupported action')
        if days==0:
            self.until.pop(key,None)
        elif days==-1:
            self.until[key]=None
        elif self.until.get(key,0) is not None:
            self.until[key]=max(self.day+days,self.until.get(key,0))

    def active(self,key):
        return key in self.until

    def flush(self):
        # The exported aggregate refreshes at an event boundary, not on write.
        self.visible=sum((self.weights[k] for k in self.until),Decimal(0))

    def tick(self,due=None,pulse=None,command=None):
        self.day+=1
        self.until={k:v for k,v in self.until.items() if v is None or self.day<v}
        self.flush()
        if due:
            due(self)
            self.flush()
        if self.day%30==0:
            self.income=self.visible
            self.stock+=self.income
            if pulse:
                pulse(self)
                self.flush()
        if command:
            command(self)
            self.flush()

    def observe(self):
        return self.visible,self.income,self.stock


def clock_trace():
    """Predicted treated-minus-control sequence for the short pulse experiment."""
    b=Budget({'tick':11,'long':7})
    plan={3:[('tick',3)],28:[('long',-1)],31:[('long',-1)],59:[('tick',30)],61:[('long',0)]}
    inspections={2,3,4,5,6,7,8,9,15,25,27,28,29,30,31,32,34,44,57,58,59,60,61,62,65,87,88,89,90,91,92,118,119,120,121,122,145}
    return _trace(b,150,inspections,plan,False)


def phase_trace():
    """Prediction on the distinct expiry, refresh and same-day callback experiment."""
    b=Budget({'edge':13,'other':17})
    plan={3:[('edge',5)],29:[('edge',1)],59:[('edge',2)],150:[('edge',2)],
          178:[('edge',2),('other',3)],208:[('edge',2)],209:[('edge',3)],
          236:[('edge',8)],239:[('edge',1)],269:[('edge',-1),('edge',-1)],270:[('edge',0)]}
    inspections=set(range(2,10))|{13}|{30*m+t for m in range(1,10) for t in range(-4,6)}
    return _trace(b,300,inspections,plan,True)


def _trace(b,days,inspections,plan,edge):
    output=[]

    def observe(label):
        output.append((b.day,label,*b.observe()))
        if edge:
            for k in ('edge','other'):
                output.append((b.day,label+'_'+k,int(b.active(k))))
        else:
            # The same non-economic flag is set in both arms, tested separately.
            output.append((b.day,label+'_flag',0))
            output.append((b.day,label+'_mod',int(b.active('tick'))))

    def due(model):
        if edge:
            observe('due')
            model.change('edge',3)
            observe('due_change')
        else:
            observe('delayed')

    def pulse(model):
        observe('monthly')
        if edge and model.day==120:
            model.change('edge',3)
            observe('pulse_change')

    def command(model):
        observe('before')
        for key,duration in plan.get(model.day,()):
            model.change(key,duration)
        if model.day==3:
            if edge:
                observe('write')
                observe('second')
                observe('nested')
            else:
                output.append((model.day,'call_begin',0))
                observe('instant')
                output.append((model.day,'call_end',0))
            model.flush()
        observe('after')

    for d in range(1,days+1):
        b.tick(due if d==(90 if edge else 6) else None,pulse,command if d in inspections else None)
    return output
