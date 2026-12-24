"""VVTX winter NWP postprocessing using a fixed historical station calibration.

No METAR or observation is required at inference. Limit the correction to the
validated calendar month and forecast range. Keep low-visibility/ceiling
threshold indications and missing-data semantics. Never derive a ceiling
from cloud base. Values in this module are statistical forecast estimates.
"""
from datetime import datetime
from math import isfinite

VERSION = "vvtx-historical-v1"


def number(x, lo, hi):
    return type(x) in (float, int) and isfinite(x) and lo <= x <= hi


def bounded(x, lo, hi):
    return min(hi, max(lo, x))


def context(row):
    t, td, p = (row.get(k) for k in ("temperature_2m", "dew_point_2m", "surface_pressure"))
    if not (number(t, 10, 24) and number(td, -10, t)
            and number(t-td, 0, 10) and number(p, 1010, 1028)):
        return None
    if not number(row.get("weather_code"), 0, 99) or row["weather_code"] in (95, 96, 99):
        return None
    return t, t-td, p


def visibility(row):
    """Adjust only the validated, non-extreme visibility domain (metres)."""
    old = row.get("visibility_m")
    qc = (row.get("mos_values") or {}).get("quality_control") or {}
    if not number(old, 3000, 9999.999) or qc.get("direct_visibility_only") is not False or qc.get("surface_ok") is not True:
        return old
    ctx = context(row)
    if ctx is None:
        return old
    t, gap, pressure = ctx
    residual = 10000 * (-.03533 + .18693*gap/5 - .21659*(t-18)/5
                        - .11275*(pressure-1015)/5)
    # Retain the existing <3 km category; do not invent extreme fog or raise it.
    return round(bounded(old + bounded(residual, -4500, 3000), 3000, 10000))


def ceiling(row):
    """Conditional BKN/OVC MOS ceiling height (ft AGL), independent of base.
    None means insufficient evidence, not an assertion of clear sky.
    """
    meta = row.get("mos_values") or {}
    qc = meta.get("quality_control") or {}
    old = meta.get("ceiling")
    if not number(old, 0, 30000) or qc.get("cloud") != "estimated":
        return None
    if old < 1000:
        return old
    ctx = context(row)
    low, rh, bkn = (row.get("cloud_cover_low"), row.get("relative_humidity_850hPa"), meta.get("bkn"))
    if ctx is None or not all((number(low,0,100),number(rh,0,100),number(bkn,0,1))):
        return None
    # Do not infer presence of a BKN/OVC deck from a very thin modeled deck.
    # Never suppress an already modeled very low ceiling indication.
    if old >= 1000 and bkn < .5 and low < 75:
        return None
    _, gap, _ = ctx
    residual = 3000 * (.12033 + .03882*old/3000 - .11121*low/100
                       + .20382*gap/5 + .00351*rh/100)
    new = round(bounded(old + bounded(residual,-2000,2000),1000,30000))
    if old < 3000:
        new = min(new,2999)
    else:
        new = max(new,3000)
    return new


def apply(data, code, captured, parse, *, publication=None):
    """Idempotent last-stage correction; never alter a pre-capture forecast."""
    if code != "VVTX" or not isinstance(captured, datetime) or captured.tzinfo is None:
        return 0
    if publication is not None and (not isinstance(publication, datetime) or publication.tzinfo is None):
        return 0
    n = 0
    for row in data:
        try:
            dt = parse(row["forecast_time"])
            lead = (dt-captured).total_seconds()/3600
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
        if dt.month != 12 or not 0 < lead <= 48 or (publication is not None and dt <= publication):
            continue
        meta = row.get("mos_values") or {}
        if VERSION in meta:
            continue
        old = row.get("visibility_m")
        new = visibility(row)
        c = ceiling(row)
        record = {"version":VERSION,"lead_h":round(lead,2),
                  "visibility_before_m":old,"visibility_after_m":new,
                  "ceiling_before_ft":meta.get("ceiling"),"ceiling_ft":c,
                  "ceiling_state":"estimated" if c is not None else "insufficient_evidence"}
        row["mos_values"] = dict(meta, **{VERSION:record})
        if new != old:
            row["visibility_m"] = new
            row["vis_source"] = str(row.get("vis_source") or "NWP") + " · VVTX-MOS mùa đông"
            n += 1
    return n
