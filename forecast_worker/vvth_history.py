"""VVTH coastal historical NWP calibration: visibility and low-ceiling signal.

Uses fixed, station-specific estimates, not live METAR. Operational domain is
October–December, 0–48 h from capture. The ceiling score is an experimental
classification signal, not a measured ceiling or calibrated probability.
Do not override the legacy height model or suppress a pre-existing low signal.
"""
from datetime import datetime
from math import cos, exp, isfinite, log1p, radians, sin

VERSION = "vvth-historical-v1"
RISK_THRESHOLD = 0.30
RISK_INTERCEPT = -.5135481730
RISK_WEIGHTS = (-1.9465525904, .5461185872, -1.8972532519, 1.3083011642,
                .7248835223, .5834235039, .3420307627, -.1715191531,
                -.9546929703, .7462225466, .3757003906)
THUNDER = (95, 96, 99)
# No upward correction in fog, significant rain or convective weather.
WET_OR_FOG = (45, 48, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, *THUNDER)


def valid(x, lo, hi):
    return type(x) in (int, float) and isfinite(x) and lo <= x <= hi


def visibility(row):
    old = row.get("visibility_m")
    qc = (row.get("mos_values") or {}).get("quality_control") or {}
    if not valid(old, 3000, 9999.999) or qc.get("surface_ok") is not True or qc.get("direct_visibility_only") is not False:
        return old
    t, td, rain, low, wx = (row.get(k) for k in ("temperature_2m", "dew_point_2m", "precipitation", "cloud_cover_low", "weather_code"))
    if not (valid(t, 18, 38) and valid(td, -20, t) and valid(t-td, 1.5, 15)
            and valid(rain, 0, 25) and rain < .5 and valid(low, 0, 100)
            and valid(wx, 0, 99) and wx not in WET_OR_FOG):
        return old
    return round(min(10000, old + 3000))


def ceiling(row):
    """Return (conditional legacy MOS height, low-deck score, signal)."""
    meta = row.get("mos_values") or {}
    qc = meta.get("quality_control") or {}
    old, bkn = meta.get("ceiling"), meta.get("bkn")
    if qc.get("cloud") != "estimated" or not valid(old, 0, 30000):
        return None, None, None
    t, td, low, total, rh, rain, speed, direction, wx = (
        row.get(k) for k in ("temperature_2m", "dew_point_2m", "cloud_cover_low",
        "cloud_cover", "relative_humidity_850hPa", "precipitation",
        "wind_speed_10m", "wind_direction_10m", "weather_code"))
    # Never suppress the legacy below-3000-ft indication. Higher heights are
    # conditional on modeled BKN/OVC or substantial low-cover evidence.
    height = old if old < 3000 or (valid(bkn, 0, 1) and bkn >= .35) or (valid(low, 0, 100) and low >= 60) else None
    if not (valid(t, 10, 45) and valid(td, -20, t) and valid(t-td, 0, 15)
            and valid(low, 0, 100) and valid(total, 0, 100) and valid(rh, 0, 100)
            and valid(bkn, 0, 1) and valid(rain, 0, 25)
            and valid(speed, 0, 150) and valid(direction, 0, 360)
            and row.get("wind_unit") == "kmh" and valid(wx, 0, 99) and wx not in THUNDER):
        return height, None, True if old < 3000 else None
    angle = radians(direction)
    x = (old/3000, low/100, (t-td)/5, rh/100, bkn, log1p(rain),
         total/100, (t-27)/5, speed/20, cos(angle), sin(angle))
    z = RISK_INTERCEPT + sum(a*b for a,b in zip(x, RISK_WEIGHTS, strict=True))
    score = 1/(1+exp(-max(-40, min(40, z))))
    return height, score, old < 3000 or score >= RISK_THRESHOLD


def apply(data, code, captured, parse, *, publication=None):
    """Last-stage, idempotent station calibration for valid future hours only."""
    if code != "VVTH" or not isinstance(captured, datetime) or captured.tzinfo is None:
        return 0
    if publication is not None and (not isinstance(publication, datetime) or publication.tzinfo is None):
        return 0
    changed = 0
    for row in data:
        try:
            dt = parse(row["forecast_time"])
            lead = (dt-captured).total_seconds()/3600
        except (TypeError, ValueError, AttributeError, KeyError):
            continue
        if dt.month not in (10,11,12) or not 0 < lead <= 48 or (publication is not None and dt <= publication):
            continue
        meta = row.get("mos_values") or {}
        if VERSION in meta:
            continue
        old = row.get("visibility_m")
        new = visibility(row)
        height, score, signal = ceiling(row)
        record = dict(version=VERSION, lead_h=round(lead,2), visibility_before_m=old,
                      visibility_after_m=new, ceiling_before_ft=meta.get("ceiling"),
                      ceiling_ft=height, ceiling_state="estimated" if height is not None else "insufficient_evidence",
                      ceiling_low_risk_score=round(score,5) if score is not None else None,
                      ceiling_low_signal=signal)
        row["mos_values"] = dict(meta, **{VERSION:record})
        if new != old:
            row["visibility_m"] = new
            row["vis_source"] = str(row.get("vis_source") or "NWP") + " · VVTH-MOS thu đông"
            changed += 1
    return changed
