"""Experimental humid mist band. Input from stored forecasts only."""
from datetime import datetime, timedelta
from math import isfinite


def _candidate(fc):
    values = (fc.visibility_m, fc.temperature_2m, fc.dew_point_2m,
              fc.wind_speed_10m, fc.precipitation, fc.cloud_cover_low, fc.cloud_cover)
    if not all(type(x) in (int, float) and isfinite(x) for x in values):
        return False
    v, t, td, speed, rain, low, total = values
    if fc.wind_unit in ("ms", "m/s"):
        speed *= 3.6
    elif fc.wind_unit not in ("kmh", "km/h"):
        return False
    return (3000 <= v <= 5500 and .6 <= t - td <= 2.5 and 0 <= speed <= 9
            and 0 <= rain <= .3 and 60 <= low <= 100 and 80 <= total <= 100)


def mist_hours(rows, cycles, now):
    """Use the IFS cycle for lead time and local timestamps for display."""
    run = datetime.fromisoformat(cycles["ecmwf_ifs"].replace("Z", "+00:00"))
    if not run.tzinfo or run > now:
        return None
    run = run.astimezone(now.tzinfo)
    hours = {}
    for fc in rows:
        dt = datetime.fromisoformat(fc.forecast_time)
        dt = dt.astimezone(now.tzinfo) if dt.tzinfo else dt.replace(tzinfo=now.tzinfo)
        hours[dt] = fc
    hits = []
    first = now.replace(minute=0, second=0, microsecond=0)
    count = 0
    for lead in range(12,73):
        dt = run + timedelta(hours=lead)
        prev = dt - timedelta(hours=1)
        if dt < first or dt not in hours or prev not in hours:
            continue
        count += 1
        if _candidate(hours[dt]) and _candidate(hours[prev]):
            hits.append([dt.strftime("%Hh %d/%m"), lead, round(hours[dt].visibility_m)])
    return dict(run=run.strftime("%Hh %d/%m"), count=count, hits=hits)
