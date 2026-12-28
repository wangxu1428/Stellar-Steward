"""Selective evaluation of a frozen replay19 policy. Never used for fitting."""
from statistics import median
from . import replay19 as r


def _single(index, h, key):
    if len(h)==1 or index==1:
        return 0.
    if index==0:
        if key=='alloys':
            return 0.
        index=3 if key in ('energy','minerals') else 2
    if index==2:
        return r.drift17.correction(h)
    if index==3:
        return r.forecast18.correction(h)

    def changes(field):
        return [b[field]-a[field] for a,b in zip(h,h[1:])]
    if index==7:
        return median(changes('revenue'))-median(changes('expenses'))
    if index==8:
        return median(changes('revenue'))
    if index==9:
        return -median(changes('expenses'))
    net=changes('net')
    if index==4:
        return net[-1]
    if index==5:
        return median(net[-3:])
    if index==6:
        return median(net)
    if index==10:
        return median([0.,*net[-3:]])
    if index==11:
        robust=median(net)
        return robust if net[-1]*robust>0 else 0.
    raise ValueError('Unknown signal')


def predict(model,resource,history,switch=None):
    """Compute only the selected signal, retaining the original input checks."""
    if switch is not None:
        return r.predict(model,resource,history,switch)
    if resource not in r.KEYS or not history:
        raise ValueError('Expected supported resource history')
    h=history[-7:]
    # Fast path for decoded game floats. Send atypical types or extreme
    # magnitudes through the reference checks, including overflow handling.
    for row in h:
        for field in ('net','revenue','expenses'):
            value=row[field]
            if type(value) is not float or not -1e100 <= value <= 1e100:
                return r.predict(model,resource,history)
    index,scale,cap=model['resources'][resource]['rule']
    if type(index) is not int or not 0<=index<12:
        raise ValueError('Unknown signal')
    delta=_single(index,h,resource)*scale
    return h[-1]['net']+(max(-cap,min(cap,delta)) if cap else delta)
