"""Compile one frozen search policy into time/menu tables without approximate actions."""
import numpy as np
from . import dynamic28 as sim, search49 as search


class Compiled:
    def __init__(self, model, *, sparse=True):
        if not isinstance(model, search.Policy):
            raise TypeError("expected a search policy")
        # Take ownership of a frozen snapshot, never share data across model versions.
        self.w = model.w.copy()
        self.w.flags.writeable = False
        self.window = model.window
        self.sparse = sparse
        self.tables = {}

    def _table(self, rem):
        if not 1 <= rem <= 240:
            raise ValueError("outside the 20-year decision horizon")
        if rem not in self.tables:
            (_, _, early, late, industry, lab, rate, discount, efficiency,
             bias, _, _) = self.w
            cards = sim._PICK_TABLE
            future = max(0, rem-self.window)
            staff = max(0, rem-12)
            da = search.FORGE[cards]*future
            dr = search.LAB[cards]*future
            data = (early*(rem/240) + late*(1-rem/240), discount*staff,
                    rate*discount*staff, da*industry, dr*lab,
                    (da+dr)*efficiency + da*bias)
            self.tables[rem] = data
        return self.tables[rem]

    def __call__(self, v):
        if v.cards.ndim != 1:
            return search.decide(v, self.window, self.w)
        duration, tail, _, _, _, _, rate, _, _, _, intercept, urgency = self.w
        rem = v.left
        prior, lab_cost, forge_cost, dx, dy, gain = self._table(rem)
        f, r = sim.gaps(v)
        active = np.minimum(rem, np.maximum(tail, duration-v.age))*v.war/3
        danger = np.maximum(0, (v.war-v.forge)*min(rem, 24) - v.alloy)/3
        a = f/3 + np.where(v.war > 0, active, prior) + intercept + danger*urgency
        b = r/4
        menu = v.cards & 31
        x0, y0 = (a-dx[menu])*rate, b-dy[menu]
        actions = (x0 > y0).astype(np.int64)
        if self.sparse:
            # Both priorities resolve to the same card on many late decisions.
            # The dense tie-break chooses family 0 in that case.
            ix = np.flatnonzero(_DISTINCT[menu])
            if len(ix) == 0:
                return actions
            m, x, y = menu[ix], x0[ix], y0[ix]
        else:
            ix = slice(None)
            m, x, y = menu, x0, y0
        other = m+32
        u, z = (a[ix]-dx[other])*rate, b[ix]-dy[other]
        def score(first, second, cards):
            return np.minimum(np.maximum(first, second-lab_cost),
                              np.maximum(first-forge_cost, second))-gain[cards]
        switch = score(u, z, other) < score(x, y, m)
        actions[ix] = np.where(switch, 2 + (u > z), actions[ix])
        return actions


_DISTINCT = sim._PICK_TABLE[:32] != sim._PICK_TABLE[32:]
_DISTINCT.flags.writeable = False
