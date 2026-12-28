"""Conditional recovery estimates for an already active vanilla shortfall.

Use post-modifier monthly observations. No assumption about trigger day, trades,
automatic conversions, events, or clearing the situation by buying one unit.
"""
from fractions import Fraction
from typing import NamedTuple

RESOURCES=('energy','minerals','food','consumer_goods','alloys',
           'rare_crystals','volatile_motes','exotic_gases')


class Pulse(NamedTuple):
    stock: float
    income: float
    expense: float


def number(x):
    return Fraction(str(x))


def delta(pulse):
    stock,income,expense=map(number,pulse)
    if stock<0 or expense<0:
        raise ValueError('Negative inventory or spending')
    if income>=expense:
        return -5
    if stock>0:
        return -1
    if not expense:
        raise ValueError('Need engine ratio for negative income at zero expenditure')
    return min(5,10*(1-income/expense))


def project(resource,observations,start=15):
    """Flag the boundary conservatively. Zero need not remove modifiers immediately."""
    if resource not in RESOURCES or not 0<number(start)<100:
        raise ValueError('Expected an active monitored situation')
    progress=number(start)
    path=[]
    for row in observations:
        progress=min(100,max(0,progress+delta(row)))
        path.append(float(progress))
        if progress in (0,100):
            break
    return dict(path=path,at_zero=progress==0,default=progress==100,
                crossed_first=max([start,*path])>=25)
