"""Causal monthly forecasts and separate retrospective error attribution.

Only correction and forecast run at the prediction boundary. Outcomes, daily
orders, and auxiliary sensor logs are used exclusively after a run has ended.
"""
from statistics import median
from . import reconcile


def correction(history):
    """Single resource, oldest first, ending at the current opening.

    Extrapolate revenue and expenditure separately. Two movements must agree
    in direction, and only the smaller movement carries forward.
    """
    if not isinstance(history,(list,tuple)) or not history:
        raise ValueError('Expected at least one observed opening')
    def movement(field):
        values=[reconcile._number(row[field]) for row in history[-3:]]
        if len(values)<3:
            return 0.0
        return median((0.0,values[1]-values[0],values[2]-values[1]))
    return reconcile._number(movement('revenue')-movement('expenses'))


def forecast(history,base):
    """Return a sealed forecast for the last opening using a sealed base."""
    if not isinstance(history,(list,tuple)) or not history or not isinstance(base,dict):
        raise ValueError('Expected monthly frames and a sealed base prediction')
    current=history[-1]
    tag=base['run_id']
    original=reconcile.freeze_prediction(current,run_id=tag,model=base['model'],deltas=base['deltas'])
    if reconcile._encode(original)!=reconcile._encode(base):
        raise ValueError('Base prediction does not match the last observed opening')
    if len(history)<2:
        return original
    window=reconcile.validate_snapshots(history[-3:],tag)
    if len(window)<3 or window[-1]['days_passed']-window[0]['days_passed']!=60:
        return original
    deltas=original['deltas'].copy()
    for key,value in original['expected'].items():
        delta=correction([f['resources'][key] for f in window])
        if delta:
            deltas[key]=value+delta
    return reconcile.freeze_prediction(current,run_id=tag,model=base['model'],deltas=deltas)
