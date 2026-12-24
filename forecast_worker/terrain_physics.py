"""Conservative station terrain refinement, NO live observations or fitted skill claim.
Sampled DEM context is not runway elevation, and cloud coverage is not a ceiling.
The existing historical VVTX/VVTH rules are deliberately outside this module.
"""
import json
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from forecast_engine.regime_visibility import SEA, season, sun_height_sine

VERSION = "terrain-physics-v1"
# Independent local labels and heuristic regime weights, not METAR regression.
PROFILES = {
    "VVMC": ("Ven biển Đông Bắc", .65),
    "VVYB": ("Thung lũng và đồi núi Yên Bái", .85),
    "VVKP": ("Thung lũng, đồi thấp Kép", .77),
    "VVNB": ("Đồng bằng sông Hồng", .65),
    "VNHL": ("Chân đồi Hòa Lạc", .80),
    "VVGL": ("Đồng bằng thấp Gia Lâm", .67),
    "VVCI": ("Đồng bằng cửa biển Hải Phòng", .69),
    "VVVH": ("Đồng bằng ven biển Vinh", .70),
    "VVDH": ("Ven biển, đồi phía Tây Đồng Hới", .76),
    "VVDN": ("Đồng bằng biển và núi Đà Nẵng", .78),
    "VVCA": ("Ven biển có đồi Chu Lai", .78),
    "VVPL": ("Cao nguyên Pleiku", .84),
    "VVPC": ("Thung lũng ven biển Phù Cát", .82),
    "VVBM": ("Cao nguyên Buôn Ma Thuột", .81),
    "VVCR": ("Bán đảo ven biển Cam Ranh", .64),
    "VVPR": ("Ven biển khô Phan Rang", .53),
    "VVPT": ("Ven biển khô Phan Thiết", .54),
    "VVBH": ("Đồng bằng và đồi thấp Biên Hòa", .61),
    "VVTS": ("Đồng bằng đô thị Tân Sơn Nhất", .55),
    "VVCT": ("Đồng bằng sông Cửu Long", .68),
}
SAMPLES = json.loads(Path(__file__).with_name("terrain_samples.json").read_text())["stations"]

def valid(x, lo, hi):
    return type(x) in (int,float) and isfinite(x) and lo <= x <= hi

def meta(r):
    return r.get("mos_values") or {}

def moist(r):
    t,td,rh = (r.get(k) for k in ("temperature_2m","dew_point_2m","relative_humidity_2m"))
    return valid(t,-40,60) and valid(td,-60,t) and valid(rh,92,100) and t-td <= 1.3

def wind(r):
    v=r.get("wind_speed_10m")
    if not valid(v,0,180): return None
    if r.get("wind_unit") in ("kmh","km/h"): return v/3.6
    if r.get("wind_unit") in ("ms","m/s"): return v

def usable(r):
    q=meta(r).get("quality_control") or {}
    return q.get("surface_ok") is True and q.get("direct_visibility_only") is False

def mode(pair, code, site, dt):
    a,b=pair
    if not all(usable(r) and moist(r) for r in pair): return "none"
    if not all(valid(r.get("weather_code"),0,99) and r["weather_code"] not in (95,96,99)
               and valid(r.get("precipitation"),0,.49) and wind(r) is not None for r in pair): return "none"
    if any((meta(r).get("aviation_v2") or {}).get("precipitation",{}).get("convection") in
           ("model_thunder","ingredients") for r in pair): return "none"
    w,wp=wind(b),wind(a)
    low=all(valid(r.get("cloud_cover_low"),75,100) for r in pair)
    period=season(code,dt.month)
    wet=period in ("Mùa mưa","Mưa thu đông","Mùa đông","Cuối đông và xuân")
    ctx=meta(b).get("fog_context") or {}
    skin=ctx.get("skin")
    cold=valid(skin,-70,b["dew_point_2m"])
    damp=valid(ctx.get("rain6"),1,200) or valid(ctx.get("change"),.02,1)
    sample=SAMPLES[code]
    # A modest local shelter modifier; fraction is based on 16 sparse samples.
    cap=site["wind_cap_kmh"]/3.6*(1+.15*sample["shelter_fraction"])
    if low and all(r["weather_code"] in (51,53,55,56,57) for r in pair) and max(w,wp)<=5:
        return "drizzle_stratus"
    if (all(sun_height_sine(site,dt-timedelta(hours=i))<=0 for i in (0,1)) and
        max(w,wp)<=cap and a["temperature_2m"]-b["temperature_2m"]>=.2 and
        valid(a.get("cloud_cover"),0,55) and max(r["precipitation"] for r in pair)<.1 and
        (damp or b["temperature_2m"]-b["dew_point_2m"]<=.3)):
        return "radiation"
    rh850=all(valid(r.get("relative_humidity_850hPa"),80,100) for r in pair)
    if site["terrain"]=="highland" and low and rh850 and max(w,wp)<=4:
        return "highland_cloud"
    ds=[r.get("wind_direction_10m") for r in pair]
    stable=all(valid(d,0,360) for d in ds) and abs((ds[0]-ds[1]+180)%360-180)<=45
    if not (stable and 1<=min(w,wp)<=max(w,wp)<=6 and low and rh850 and
            b["dew_point_2m"]>=a["dew_point_2m"]): return "none"
    sector=SEA.get(code)
    onshore=sector and all(sector[0]<=d<=sector[1] for d in ds)
    if onshore and (cold or (wet and code not in ("VVPR","VVPT"))):
        return "marine_advection"
    # Direction FROM which moist air arrives: only a corroborating proxy for
    # upslope, not resolved airflow. Both upstream samples must be lower.
    if all(sample["center_m"]-max(sample["ring5_m"][round(d/45)%8],
                                  sample["ring15_m"][round(d/45)%8])>=30 for d in ds):
        return "terrain_upslope"
    if cold: return "cold_surface_advection"
    return "none"

def consensus(r):
    values=(meta(r).get("aviation_v2") or {}).get("ensemble",{}).get("visibility_members_m",{})
    vals=[v for k,v in values.items() if k in ("IFS","GFS","ICON") and valid(v,0,10000)]
    return max(vals) if len(vals)>=2 else None

def height_and_signal(r, prev, mechanism):
    m=meta(r); qc=m.get("quality_control") or {}
    old,bkn,low=m.get("ceiling"),m.get("bkn"),r.get("cloud_cover_low")
    h=None
    if qc.get("cloud")=="estimated" and valid(old,0,30000) and (
        old<3000 or valid(bkn,.5,1) or valid(low,75,100)):
        h=old
    # Signal represents potential low deck, not altitude or probability.
    if h is not None and h<3000: return h,"strong","legacy_mos_low"
    if qc.get("cloud")=="clear": return h,"no_signal","model_clear"
    if qc.get("cloud")!="estimated" or not valid(low,0,100):
        return h,"unknown","missing_cloud"
    if (prev is not None and usable(r) and usable(prev) and moist(r) and moist(prev)
        and low>=75 and valid(prev.get("cloud_cover_low"),75,100)
        and mechanism!="none"):
        return h,"strong","persistent_low_cover_and_physics"
    if low>=50: return h,"watch","model_low_cover"
    return h,"no_signal","no_model_low_cover_signal"

def apply(data, code, site, captured, parse, *, publication=None):
    if code not in PROFILES or code not in SAMPLES or site.get("code")!=code: return 0
    if not isinstance(captured,datetime) or captured.tzinfo is None: return 0
    if publication is not None and (not isinstance(publication,datetime) or publication.tzinfo is None): return 0
    label,weight=PROFILES[code]; sample=SAMPLES[code]
    changed=0; prev=None; prev_dt=None
    for r in data:
        try:
            dt=parse(r["forecast_time"]); lead=(dt-captured).total_seconds()/3600
        except (TypeError,ValueError,AttributeError,KeyError):
            prev=prev_dt=None; continue
        pair=prev if prev_dt is not None and dt-prev_dt==timedelta(hours=1) else None
        prev,prev_dt=r,dt
        m=meta(r)
        if VERSION in m or not 0<lead<=48 or (publication is not None and dt<=publication): continue
        mechanism=mode((pair,r),code,site,dt) if pair is not None else "none"
        v=r.get("visibility_m"); new=v; reason="keep_baseline"
        target=consensus(r)
        if not usable(r) or not valid(v,0,200000): reason="missing_or_qc"
        elif v<3000: reason="protect_low_visibility"
        elif any(k in m for k in ("regime_visibility","mist_adjust","dense_mist")): reason="already_adjusted"
        elif mechanism!="none" and target is not None and target<min(v,8000) and v<=10000:
            drop=min(600., .09*v, weight*(.22+.08*sample["shelter_fraction"])*(v-target))
            if drop>=50:
                new=max(3000,v-int(drop))
                reason="physical_consensus" if new<v else "protect_low_visibility"
        h,risk,cloud_reason=height_and_signal(r,pair,mechanism)
        record=dict(version=VERSION, validation="physics_only_no_local_METAR", profile=label,
                    season=season(code,dt.month), lead_h=round(lead,2),
                    sample_relief_m=sample["relief_m"], sample_shelter=sample["shelter_fraction"],
                    mechanism=mechanism, visibility_before_m=v,visibility_after_m=new,
                    visibility_reason=reason,consensus_upper_m=target,ceiling_ft=h,
                    ceiling_state="legacy_mos_conditional" if h is not None else "no_numeric_ceiling",
                    low_cloud_signal=risk,cloud_reason=cloud_reason)
        r["mos_values"]=dict(m,**{VERSION:record})
        if new!=v:
            r["visibility_m"]=new
            r["vis_source"]=str(r.get("vis_source") or "NWP")+" · địa hình"
            changed+=1
    return changed
