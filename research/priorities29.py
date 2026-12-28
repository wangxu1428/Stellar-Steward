"""Player-supplied marginal values. Examples are hypothetical, never market prices."""
import argparse
import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Goal:
    alloy: float
    science: float
    disruption: float
    reserve_gap: float=0.
    science_gap: float=0.

    def __post_init__(self):
        if any(not isfinite(x) or x<0 for x in vars(self).values()):
            raise ValueError('Use finite nonnegative marginal values')

    def __call__(self,s):
        # In the abstract exercise shortages are clipped at zero. Deduct that
        # artificial credit before pricing the player's additional disruption cost.
        # This is not a claim that the live game creates a repayable loan.
        delivered=s.alloy-s.short
        return (self.alloy*(delivered-s.reserve)+self.science*(s.research-s.target)
                -self.disruption*s.short-self.reserve_gap*np.maximum(s.reserve-delivered,0)
                -self.science_gap*np.maximum(s.target-s.research,0))


def compare(change,weights,extra_cost=0.,*,violations=()):
    """Score a measured paired difference; do not impute unmeasured side effects."""
    if not weights or set(weights)-set(change):
        raise ValueError('Missing observations for requested resources')
    if not all(isfinite(w) and w>=0 for w in [*weights.values(),extra_cost]):
        raise ValueError('Invalid cost or weight')
    if not all(isfinite(v) for v in change.values()):
        raise ValueError('Invalid observation')
    terms={k:change[k]*v for k,v in weights.items()}
    margin=sum(terms.values())-extra_cost
    return dict(margin=margin,terms=terms,unpriced=sorted(k for k,v in change.items() if v and k not in weights),
                violations=list(violations),prefer_change=margin>0 and not violations)


def contrast(receipt,weights,extra_cost=0.,preserve_supply=False):
    return {k:compare(receipt[k]['stock_difference'],weights,extra_cost,
             violations=['interrupted supply'] if preserve_supply and k=='stock' else [])
            for k in ('net','stock')}


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('receipt',type=Path)
    cli.add_argument('weights',help='JSON map of marginal values')
    cli.add_argument('--extra-cost',type=float,default=0.)
    cli.add_argument('--preserve-supply',action='store_true')
    args=cli.parse_args()
    print(json.dumps(contrast(json.loads(args.receipt.read_text()),json.loads(args.weights),
        args.extra_cost,args.preserve_supply),allow_nan=False))
