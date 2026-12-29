"""Offline influence reconciliation. The later pulse must never enter a policy."""
from lab.bound59 import interval
from lab.contact59 import estimate
from lab.phase59 import classify


def diagnose(phase, contact, cap):
    """Check arithmetic compatibility, never event provenance or permission to credit.

    Both pulses precede the snapshot. The following month's net is only used
    to check continuity. Assume a single clamp and amounts scaled by 100000.
    Caller supplies the initiator hypothesis and the effective inventory cap.
    """
    phase_result = classify(phase)
    bounds = interval({
        "opening": phase["primary"],
        "closing": phase["snapshot"],
        "cap": cap,
        "net": 0,
    })
    if phase["mirror"] > cap or phase["following"] > cap:
        raise ValueError("mirror and following must not exceed cap")
    candidate = estimate(contact)
    delta = phase_result["delta"]
    unique_net = bounds["low"] if bounds["low"] is not None and bounds["low"] == bounds["high"] else None
    match = (
        phase_result["state"] == "bridged"
        and candidate is not None
        and candidate > 0
        and unique_net is not None
        and candidate == unique_net
        and candidate == delta
    )
    return {
        "state": phase_result["state"],
        "delta": delta,
        "low": bounds["low"],
        "high": bounds["high"],
        "candidate": candidate,
        "match": match,
    }
