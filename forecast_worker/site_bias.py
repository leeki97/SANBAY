"""Bounded station bias correction on the saved IFS run. No live observations."""
from datetime import datetime
from math import isfinite

VERSION = "site-bias-v1"
UNITS = {"visibility":"m","temperature_2m":"°C","dew_point_2m":"°C",
         "precipitation":"mm","weather_code":"wmo code","cloud_cover_low":"%","cloud_cover":"%"}


def corrected(v, hour, fields, params):
    if not all(type(x) in (int,float) and isfinite(x) for x in (v,*fields)):
        return v
    raw,t,td,rain,wx,low,total,wind = fields
    if not (3000 <= v < 10000 and raw >= 0 and -90 <= td <= t <= 65
            and 0 <= low <= 100 and 0 <= total <= 100 and min(rain,wx,wind)>=0):
        return v
    gap = t-td
    band,limit = (2,5000) if v<5000 else (3,8000) if v<8000 else (4,10000)
    if gap>=2 and (t>=23 or gap>=5) and rain==0 and raw>=5000 and wx<45:
        change = params.get(f"{band}{int(hour<=8 or hour>=20)}",0)
        if type(change) is int and 0<change<=600:
            return v + min(change,(limit-v)/2)
    if v<8000 and gap<=2.5 and t<23 and wind<=2.5 and rain<=.3 and low>=60 and total>=80:
        change = params.get("wet",0)
        if type(change) is int and -600<=change<0:
            return v + max(change,(3000-v)/2)
    return v


def apply(output, inputs, params, parse_local):
    source = inputs.get("ifs") or {}
    units = source.get("hourly_units") or {}
    wu = units.get("wind_speed_10m")
    if source.get("utc_offset_seconds")!=25200 or wu not in ("km/h","m/s"):
        return
    if any(units.get(k)!=u for k,u in UNITS.items()):
        return
    cycle = (inputs.get("_model_cycles") or {}).get("ecmwf_ifs")
    if not isinstance(cycle,str):
        return
    try:
        start = datetime.fromisoformat(cycle.replace("Z","+00:00"))
    except ValueError:
        return
    if not start.tzinfo:
        return
    h = source.get("hourly") or {}
    indices = {t:i for i,t in enumerate(h.get("time") or [])}
    for row in output:
        meta = row.get("mos_values") or {}
        if (meta.get("quality_control") or {}).get("direct_visibility_only"):
            continue
        if "site_bias" in meta or not (row.get("vis_source") or "").startswith(("IFS","MOS")):
            continue
        stamp = row["forecast_time"]
        when = parse_local(stamp)
        if not 12 <= (when-start).total_seconds()/3600 <= 72:
            continue
        try:
            i = indices[stamp]
            fields = [h[k][i] for k in UNITS]
            fields.append(h["wind_speed_10m"][i]/(3.6 if wu=="km/h" else 1))
        except (IndexError,KeyError,TypeError):
            continue
        old = row["visibility_m"]
        new = corrected(old,when.hour,fields,params)
        if old is not None and new != old:
            row["mos_values"] = dict(meta,site_bias=dict(before=old,version=VERSION))
            row["visibility_m"] = new
            row["vis_source"] += " · Hiệu chỉnh sân bay"

