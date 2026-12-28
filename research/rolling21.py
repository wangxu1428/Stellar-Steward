"""Append-only resource-month inference for frozen replay19 policies."""
from collections import deque
from statistics import median
from . import lazy20


class RollingBudget:
    """One policy, resource and country per instance. Rebuild after corrections."""

    def __init__(self, model, resource):
        if resource not in lazy20.r.KEYS:
            raise ValueError("Unsupported resource")
        index, scale, cap = model['resources'][resource]['rule']
        if type(index) is not int or not 0 <= index < 12:
            raise ValueError("Unknown signal")
        if index == 0:
            index = 1 if resource == 'alloys' else (3 if resource in ('energy','minerals') else 2)
        self.rule = (index, scale, cap)
        self.previous = None
        self.month = None
        self.net = deque(maxlen=6)
        self.revenue = deque(maxlen=6)
        self.expenses = deque(maxlen=6)

    def push(self, month, row):
        """Month is an integer ordinal. The first row supplies history only."""
        if type(month) is not int or (self.month is not None and month != self.month + 1):
            raise ValueError("Missing, duplicate or revised month. Rebuild from observations.")
        state = row['net'],row['revenue'],row['expenses']
        for v in state:
            if type(v) is not float or not -1e100 <= v <= 1e100:
                raise ValueError("Expected bounded numeric observations")
        index, scale, cap = self.rule
        if self.previous is None:
            self.previous, self.month = state, month
            return None
        prev = self.previous
        net, revenue, expenses = self.net, self.revenue, self.expenses
        if index in (3,4,5,6,10,11):
            net.append(state[0]-prev[0])
        if index in (2,7,8):
            revenue.append(state[1]-prev[1])
        if index in (2,7,9):
            expenses.append(state[2]-prev[2])
        if index == 1:
            value = 0.
        elif index == 2:
            value = (median((0., revenue[-2], revenue[-1])) -
                     median((0., expenses[-2], expenses[-1]))) if len(revenue)>=2 else 0.
        elif index == 3:
            value = median((0.,0.,net[-3],net[-2],net[-1])) if len(net)>=3 else 0.
        elif index == 4:
            value = net[-1]
        elif index == 5:
            value = median(list(net)[-3:])
        elif index == 6:
            value = median(net)
        elif index == 7:
            value = median(revenue)-median(expenses)
        elif index == 8:
            value = median(revenue)
        elif index == 9:
            value = -median(expenses)
        elif index == 10:
            value = median([0.,*list(net)[-3:]])
        else:
            robust = median(net)
            value = robust if net[-1]*robust>0 else 0.
        self.previous, self.month = state, month
        correction = value * scale
        return state[0]+(max(-cap,min(cap,correction)) if cap else correction)
