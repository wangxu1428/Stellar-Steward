"""CPU event coordinator for linked22. Market membership is supplied, never guessed."""
from copy import copy
from threading import RLock
import numpy as np
from .linked22 import Cache, FIELDS, GOODS, Planner


class Board:
    """A group is one time slice of one independent market.

    A whole transaction is evaluated off to the side. Publishing a new revision
    cannot expose half-written recommendations. Use a new Board for a change in
    membership, scenario constants or row identity.
    """
    def __init__(self, groups):
        self._lock=RLock()
        self._epoch=0
        self._groups={}
        self._where={}
        p=Planner()
        for group,(ids,raw) in groups.items():
            if group is None:
                raise ValueError("Reserved global scope")
            cache=Cache(p,ids,raw)
            for i,key in enumerate(cache.ids):
                if key in self._where:
                    raise ValueError("Duplicate country snapshot")
                self._where[key]=(group,i)
            self._groups[group]=cache
        if not self._groups:
            raise ValueError("Empty board")

    def read(self,key):
        with self._lock:
            g,i=self._where[key]
            return self._epoch,self._groups[g].decision(i)

    def apply(self,expected,*,changes=None,quotes=()):
        """Replace full input vectors or apply market-wide absolute quotes.

        Each quote is (group or None for global, side, resource, milli-price).
        Existing zero means unavailable and stays closed until a local input
        explicitly changes availability. Overlapping quote scopes are rejected.
        """
        with self._lock:
            if type(expected) is not int or expected!=self._epoch:
                raise ValueError("Stale revision")
            patches={}
            def field(g,k):
                record=patches.setdefault(g,{})
                if k not in record:
                    record[k]=self._groups[g]._state[k].copy()
                return record[k]

            for key,patch in (changes or {}).items():
                g,i=self._where[key]
                for k,v in patch.items():
                    a=np.asarray(v)
                    if k not in FIELDS or a.shape!=(FIELDS[k],) or a.dtype.kind!='i':
                        raise ValueError("Invalid input vector")
                    field(g,k)[i]=a
            seen=set()
            for group,side,good,price in quotes:
                if (side not in ('buy','sell') or good not in GOODS[:-1] or
                        type(price) is not int or not 0<=price<=10**6):
                    raise ValueError("Invalid quote")
                for g in (self._groups if group is None else (group,)):
                    marker=g,side,good
                    if marker in seen:
                        raise ValueError("Ambiguous scope")
                    seen.add(marker)
                    column=field(g,side)[:,GOODS.index(good)]
                    column[column>0]=price
            if not patches:
                raise ValueError("Empty transaction")
            stage={}
            for g,patch in patches.items():
                prior=self._groups[g]
                # Cache.update allocates new values and never mutates its inputs.
                new=copy(prior)
                new.update(prior.ids,{k:patch.get(k,prior._state[k]) for k in FIELDS})
                stage[g]=new
            self._groups.update(stage)
            self._epoch+=1
            return self._epoch,{g:c.counts.copy() for g,c in stage.items()}
