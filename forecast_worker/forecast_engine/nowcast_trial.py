"""Observation-assisted 1–3 hour visibility candidate for independent verification.
Never modifies the NWP product or uses an observation after the issue time."""
from math import isfinite


def candidate(baseline, observed, lead):
    if lead not in (1,2,3):
        raise ValueError("lead must be 1–3 hours")
    if not all(type(x) in (int,float) and isfinite(x) and x>=0 for x in (baseline,observed)):
        return None
    base=min(10000,baseline)
    obs=10000 if observed==9999 else min(10000,observed)
    # Protect a model low-visibility signal when the previous METAR is clear.
    if base<3000 and obs>base:
        return base
    w=(.85,.65,.45)[lead-1]
    if obs<1000:
        # Visibility changes are more appropriately blended on a log scale near fog.
        return round((obs+50)**w*(base+50)**(1-w)-50)
    return round(w*obs+(1-w)*base)
