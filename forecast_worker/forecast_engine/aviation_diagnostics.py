"""QC2: independent, explainable diagnostics. No unvalidated correction is applied
to the operational numerical forecast. All heights are above local ground (AGL).
A grid cloud fraction cannot directly report an airport ceiling or vertical visibility.
"""
from datetime import timedelta
from math import atan2, cos, degrees, exp, hypot, log, radians, sin
from statistics import median

from model_fields import EXTRA_MODELS
from .quality_control import valid
from .regime_visibility import SEA, ZONE, season, sun_height_sine, circulation, speed

FOG = (45, 48)
DRIZZLE = (51, 53, 55, 56, 57)
THUNDER = (95, 96, 99)
VERSION = "qc2-shadow"


def lcl_ft(t, td):
    """Bolton-style parcel LCL approximation, not a stratiform ceiling."""
    if not all(valid(x) for x in (t, td)) or not -70 <= td <= t <= 60:
        return None
    tk, dk = t + 273.15, td + 273.15
    tl = 1 / (1 / (dk - 56) + log(tk / dk) / 800) + 56
    return round(max(0., (tk - tl) * 1004 / 9.80665 / .3048))


def _read(src, key, i, units, lo, hi):
    h, u = src.get("hourly") or {}, src.get("hourly_units") or {}
    a = h.get(key) or []
    if i >= len(a) or u.get(key) not in units or not valid(a[i]):
        return None
    v = a[i] * (3.6 if key.startswith("wind_speed_") and u[key] == "m/s" else 1)
    return v if lo <= v <= hi else None


def members_by_hour(inputs):
    """Distinct named NWP members only, never Best Match + the same IFS twice."""
    out = {}
    src = inputs.get("extra") or {}
    if src.get("utc_offset_seconds") == 25200:
        for i, stamp in enumerate((src.get("hourly") or {}).get("time") or []):
            row = out.setdefault(stamp,{})
            for k, name in EXTRA_MODELS.items():
                fields = {
                    "vis": _read(src,"visibility_"+k,i,("m",),0,200000),
                    "t": _read(src,"temperature_2m_"+k,i,("°C",),-90,65),
                    "td": _read(src,"dew_point_2m_"+k,i,("°C",),-100,65),
                    "wind": _read(src,"wind_speed_10m_"+k,i,("km/h","m/s"),0,500),
                    "dir": _read(src,"wind_direction_10m_"+k,i,("°",),0,360)
                }
                if fields["t"] is not None and fields["td"] is not None and fields["td"] > fields["t"]+.5:
                    fields["td"] = None
                row[name] = fields
    src = inputs.get("ifs") or {}
    if src.get("utc_offset_seconds") == 25200:
        for i, stamp in enumerate((src.get("hourly") or {}).get("time") or []):
            v = _read(src,"visibility",i,("m",),0,200000)
            if v is not None:
                row = out.setdefault(stamp,{}).setdefault("IFS",{})
                if row.get("vis") is None:
                    row["vis"] = v
    return out


def ensemble(members):
    vis = {k: min(10000,v["vis"]) for k,v in members.items() if valid(v.get("vis"))}
    temp=[v["t"] for v in members.values() if valid(v.get("t"))]
    winds=[(v["wind"], v["dir"]) for v in members.values() if valid(v.get("wind")) and valid(v.get("dir"))]
    e = {"visibility_members_m": vis, "visibility_n":len(vis),
         "temp_range_c": round(max(temp)-min(temp),2) if len(temp)>=2 else None,
         "wind_n": len(winds)}
    if len(vis)>=2:
        e["visibility_range_m"] = [min(vis.values()),max(vis.values())]
        e["visibility_consensus_m"] = round(exp(median([log(max(v,1)) for v in vis.values()])))
    if len(winds)>=2:
        x=sum(w*cos(radians(d)) for w,d in winds)/len(winds)
        y=sum(w*sin(radians(d)) for w,d in winds)/len(winds)
        avg=sum(w for w,d in winds)/len(winds)
        direction=degrees(atan2(y,x))%360 if hypot(x,y)>.5 else None
        e.update(wind_vector_kmh=round(hypot(x,y),1),wind_direction_deg=round(direction,1)%360 if direction is not None else None,
                 wind_coherence=round(min(1.,hypot(x,y)/avg),3) if avg>0 else None,
                 wind_speed_range_kmh=[round(min(w for w,d in winds),1),round(max(w for w,d in winds),1)])
    return e


def moist(f):
    vals = (f.temperature_2m,f.dew_point_2m,f.relative_humidity_2m)
    return all(map(valid,vals)) and 0 <= vals[0]-vals[1] <= 1.3 and vals[2]>=92


def fog_signal(f, prev, site, dt, profile):
    # Season/terrain alone cannot trigger fog. All following are physical evidence.
    if f.mos_values.get("quality_control",{}).get("direct_visibility_only"):
        return "missing"
    if not moist(f):
        return "none" if all(map(valid,(f.temperature_2m,f.dew_point_2m,f.relative_humidity_2m))) else "missing"
    if f.weather_code in THUNDER or not valid(f.precipitation) or f.precipitation>=.5:
        return "precipitation_or_convection"
    if prev is None or not moist(prev):
        return "saturation_only"
    w,wp=speed(f),speed(prev)
    if w is None or wp is None or not valid(prev.precipitation):
        return "saturation_only"
    low=valid(f.cloud_cover_low) and f.cloud_cover_low>=75 and valid(prev.cloud_cover_low) and prev.cloud_cover_low>=75
    if low and f.weather_code in DRIZZLE and prev.weather_code in DRIZZLE:
        return "drizzle_stratus"
    info=f.mos_values.get("fog_context") or {}
    dry=max(f.precipitation,prev.precipitation)<.2
    if (dry and sun_height_sine(site,dt)<=0 and max(w,wp)<=site["wind_cap_kmh"]/3.6
        and prev.temperature_2m-f.temperature_2m>=.3 and valid(prev.cloud_cover) and prev.cloud_cover<=55
        and ((f.temperature_2m-f.dew_point_2m)<=.3 or info.get("rain6",0)>=1 or info.get("change",0)>=.02)):
        return "radiation"
    skin=info.get("skin")
    stable=all(map(valid,(f.wind_direction_10m,prev.wind_direction_10m))) and abs((f.wind_direction_10m-prev.wind_direction_10m+180)%360-180)<=45
    sector=SEA.get(site["code"])
    onshore=sector and stable and all(sector[0]<=d<=sector[1] for d in (f.wind_direction_10m,prev.wind_direction_10m))
    if (dry and stable and min(w,wp)>=1 and max(w,wp)<=6 and f.dew_point_2m>=prev.dew_point_2m and
        ((valid(skin) and skin<=f.dew_point_2m) or (low and onshore and circulation(profile)))):
        return "advection"
    if low and site["terrain"]=="highland":
        return "highland_cloud"
    return "saturation_only"


def ceiling(f, prev):
    qc=f.mos_values.get("quality_control",{})
    lcl=lcl_ft(f.temperature_2m,f.dew_point_2m)
    result={"state":"unknown","estimated_ft":None,"parcel_lcl_ft":lcl}
    # Vertical visibility cannot be inferred from horizontal visibility.
    if valid(f.visibility_m) and f.visibility_m<1000 and moist(f) and f.weather_code in FOG+DRIZZLE:
        result["state"]="possible_obscuration"
    elif qc.get("cloud")=="clear":
        result["state"]="model_clear"
    elif qc.get("cloud")!="estimated":
        result["state"]="unknown"
    elif valid(f.cloud_cover_low) and f.cloud_cover_low>=75:
        persistent=prev is not None and valid(prev.cloud_cover_low) and prev.cloud_cover_low>=75
        if persistent and valid(f.estimated_cloud_base_ft) and f.weather_code not in THUNDER:
            result.update(state="low_deck_estimate",estimated_ft=round(f.estimated_cloud_base_ft))
        else:
            result["state"]="low_deck_signal"
    elif valid(f.cloud_cover_low) and f.cloud_cover_low>=50:
        result["state"]="uncertain_low_cover"
    elif valid(f.cloud_cover_low) and f.cloud_cover_low<50:
        result["state"]="no_low_deck_signal"
    return result


def visibility_trial(f, ens, fog):
    """Shadow-only: bounded consensus when independently named members agree.
    Protect existing low estimates and never invent a value from missing data."""
    v=f.visibility_m
    if not valid(v) or f.mos_values.get("quality_control",{}).get("direct_visibility_only"):
        return None,"missing"
    members=list(ens["visibility_members_m"].values())
    if len(members)<2:
        return v,"single_model"
    if v<3000:
        return v,"protect_low_visibility"
    target=ens["visibility_consensus_m"]
    if target<v and max(members)<min(v,5000) and fog in ("radiation","advection","drizzle_stratus","highland_cloud"):
        return round(max(target,(v*target)**.5)), "agree_lower_and_physical"
    if (3000<=v<10000 and min(members)>=10000 and fog=="none" and valid(f.relative_humidity_2m)
        and f.relative_humidity_2m<=85 and valid(f.precipitation) and f.precipitation<.1
        and f.weather_code in (0,1,2,3)):
        return round((v*10000)**.5),"agree_clear_and_dry"
    return v,"keep_baseline"


def precipitation_signals(f):
    # Source WMO code is not a probability; any contradiction is shown explicitly.
    if not valid(f.precipitation) or not valid(f.weather_code):
        return {"rain":"unknown","convection":"unknown"}
    code=f.weather_code
    rain="drizzle" if code in DRIZZLE else "rain" if code in (61,63,65,66,67,80,81,82) or f.precipitation>0 else "dry_signal"
    if code in DRIZZLE and f.precipitation>=1:
        rain="inconsistent_drizzle_amount"
    if code in THUNDER:
        convection="model_thunder"
    elif all(map(valid,(f.cape,f.vertical_velocity_700hPa,f.relative_humidity_700hPa))):
        convection="ingredients" if f.cape>=500 and f.vertical_velocity_700hPa>=.03 and f.relative_humidity_700hPa>=70 else "no_ingredients_signal"
    else:
        convection="unknown"
    return {"rain":rain,"convection":convection}


def enrich(rows,inputs,site,profiles,parse):
    if site.get("code") not in ZONE:
        return
    member_hours=members_by_hour(inputs)
    prev=None
    for f in rows:
        dt=parse(f.forecast_time)
        if prev is not None and (dt-parse(prev.forecast_time)!=timedelta(hours=1) or
                                  prev.mos_values.get("quality_control",{}).get("direct_visibility_only")):
            prev=None
        ens=ensemble(member_hours.get(f.forecast_time,{}))
        region=profiles.get(f.forecast_time,{})
        point=region.get("point_interpolation",{})
        # Keep coarse-grid derivative signals, use interpolated local moisture/wind
        # only for the QC2 diagnostic; do not use below-ground pressure levels.
        diag_region=dict(region)
        for k in ("rh850","rh700","s850","d850","w700"):
            if k in point:diag_region[k]=point[k]
        signal=fog_signal(f,prev,site,dt,diag_region)
        candidate, reason=visibility_trial(f,ens,signal)
        f.mos_values=dict(f.mos_values,aviation_v2={"version":VERSION,"season":season(site["code"],dt.month),
            "terrain":site["terrain"],"ensemble":ens,"regional_point":{k:point[k] for k in ("rh925","rh850","rh700","s850","d850") if k in point},"fog_signal":signal,"ceiling":ceiling(f,prev),
            "visibility_baseline_m":f.visibility_m,"visibility_trial_m":candidate,"visibility_trial_reason":reason,
            "precipitation":precipitation_signals(f)})
        prev=f


def refresh_product(data, inputs, site, profiles, parse):
    """Refresh diagnostics after the optional station/PBL calibrations."""
    from types import SimpleNamespace
    rows=[SimpleNamespace(**r) for r in data]
    enrich(rows,inputs,site,profiles,parse)
    for r, f in zip(data,rows,strict=True):
        r["mos_values"]=f.mos_values
