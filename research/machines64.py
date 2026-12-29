"""Independent Contingency inventory audit for confirmed events, no generated combat labels.

Only two combat hull sizes are tracked. Exclude the final core, constructors,
transports, stations and other countries. Counts are not fleet strength.
"""

from dataclasses import dataclass

from .attrition64 import bounds

LARGE = "large_ship_ai"
SMALL = "small_ship_ai"


@dataclass(frozen=True)
class Hulls:
    large: int
    small: int

    def __post_init__(self):
        if any(type(v) is not int or v < 0 for v in (self.large, self.small)):
            raise ValueError("expected nonnegative integer ship counts")

    def counts(self):
        return {LARGE: self.large, SMALL: self.small}


def arrivals(hubs, waves, difficulty):
    """hubs and waves are observed new ordinary hubs and completed 2051 events."""
    if any(type(x) is not int or x < 0 for x in (hubs, waves, difficulty)) or hubs > 4:
        raise ValueError("invalid observations")
    fleets = 2 * hubs + waves * (1 + (difficulty > 3) + (difficulty > 5))
    return Hulls(16 * hubs + 5 * fleets, 35 * hubs + 10 * fleets)


def next_check(signal, ships, bombarded):
    """2050 checks eligibility once. Return event, min days, max days."""
    if type(ships) is not int or ships < 0 or type(bombarded) is not bool:
        raise ValueError("missing 2050 trigger inputs")
    if ships > 2000 or bombarded:
        return (2050, 300, 300)
    if type(signal) is not int or signal not in range(2, 6):
        raise ValueError("no verified schedule")
    low = 1100 + 100 * signal
    return (2051, low, low + 200)


def reconcile(before, after, added, *, closed=False, only_battle=False, simulated=None):
    """Same owner and branch, known additions. Do not infer a battle from a net change.

    closed certifies all movements, births, noncombat sinks and ownership changes
    accounted for. only_battle certifies the encounter in the observation window.
    """
    if not all(isinstance(v, Hulls) for v in (before, after, added)):
        raise TypeError("require complete hull observations")
    if type(closed) is not bool or type(only_battle) is not bool:
        raise ValueError("evidence flags must be boolean")
    if not closed:
        return dict(status="open_inventory", losses=None)
    x, y, z = before.counts(), after.counts(), added.counts()
    if any(x[k] + z[k] < y[k] for k in x):
        raise ValueError("missing source of new ships")
    lost = bounds(x, y, z)
    if not only_battle:
        return dict(status="unattributed", losses=None, departures=lost)
    out = dict(status="confirmed", losses=lost)
    if simulated is not None:
        sim = simulated.counts()
        out["predicted_minus_observed"] = {k: sim[k] - lost[k] for k in lost}
    return out
