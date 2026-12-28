"""Causal monthly trend adjustment, selected on the two opening-year panels.

Apply to an opening forecast, never to the outcome. A one-time expense is
not a recurring rate. Net income already accounts for simultaneous increases
in production and consumption. Only three consecutive moves in the same
direction qualify, and the smallest move bounds the extrapolation.
"""
from statistics import median
from . import reconcile


def correction(history):
    """Single resource's opening budgets, oldest first. Return an additive delta."""
    if not isinstance(history,(list,tuple)) or not history:
        raise ValueError('Need at least one observed opening')
    net=[reconcile._number(row['net']) for row in history[-4:]]
    if len(net)<4:
        return 0.0
    changes=[b-a for a,b in zip(net,net[1:])]
    return reconcile._number(median([0.0,0.0,*changes]))


def forecast(history,base):
    """Use up to four consecutive monthly openings through the dated base."""
    if not isinstance(history,(list,tuple)) or not history or not isinstance(base,dict):
        raise ValueError('Need monthly frames and a sealed base prediction')
    current=history[-1]
    tag=base['run_id']
    original=reconcile.freeze_prediction(current,run_id=tag,model=base['model'],deltas=base['deltas'])
    if reconcile._encode(original)!=reconcile._encode(base):
        raise ValueError('Base prediction does not match the current opening')
    if len(history)<2:
        return original
    window=reconcile.validate_snapshots(history[-4:],tag)
    if len(window)!=4 or window[-1]['days_passed']-window[0]['days_passed']!=90:
        return original
    deltas=original['deltas'].copy()
    for key,expected in original['expected'].items():
        drift=correction([frame['resources'][key] for frame in window])
        if drift:
            deltas[key]=expected+drift
    return reconcile.freeze_prediction(current,run_id=tag,model=base['model'],deltas=deltas)
