"""SANBAY fog/low-ceiling physics, with no observations at inference.

Uses NWP boundary-layer evidence and named-model visibility as extinction proxies.
No liquid water or droplet number is observed here; never claim a microphysics
retrieval or a calibrated probability. METAR prevailing visibility is not MOR.
All thresholds use strict <3000/<1000 m and <3000/<1000 ft AGL.
"""
from dataclasses import dataclass
from datetime import datetime,timedelta
from math import exp,isfinite,log,log1p,sin,cos,pi
from pathlib import Path
import json
from forecast_engine.regime_visibility import SEA, season, sun_height_sine
from forecast_engine.aviation_diagnostics import lcl_ft

VERSION="fog-physics-v2"
# Preserve diagnostic key for existing web clients; only VVTX product version changes.
VVTX_REVISION="vvtx-drizzle-drying-v1"
@dataclass(frozen=True)
class Profile:
    name:str
    cooling:float
    mixing:float
    marine:float
    upslope:float
    drizzle:float
    water:float

# Transparent hypotheses, terrain and climatology; NOT 22 fitted METAR models.
# cooling scales cold-pool potential; mixing scales the local wind threshold;
# marine, upslope, drizzle and water scale evidence, never trigger alone.
PROFILES={
 "VVTX":Profile("Thung lũng Thọ Xuân",.94,1.03,.00,.68,.93,.72),
 "VVMC":Profile("Bờ biển Đông Bắc",.66,.94,.95,.42,.82,.80),
 "VVYB":Profile("Thung lũng Yên Bái",1.00,1.05,.00,.88,.84,.72),
 "VVKP":Profile("Thung lũng đồi thấp Kép",.88,1.02,.00,.55,.90,.66),
 "VVNB":Profile("Đồng bằng sông Hồng",.78,1.00,.00,.16,.96,.76),
 "VNHL":Profile("Chân đồi Hòa Lạc",.92,1.03,.00,.81,.89,.70),
 "VVGL":Profile("Đồng bằng thấp Gia Lâm",.76,.98,.00,.10,.95,.86),
 "VVCI":Profile("Cửa biển Cát Bi",.68,.96,.96,.26,.92,.92),
 "VVVH":Profile("Đồng bằng ven biển Vinh",.80,.98,.92,.30,.96,.83),
 "VVDH":Profile("Ven biển, đồi phía Tây Đồng Hới",.74,.98,.88,.77,.95,.72),
 "VVDN":Profile("Đồng bằng biển và núi Đà Nẵng",.71,.98,.89,.91,.90,.68),
 "VVCA":Profile("Ven biển đồi Chu Lai",.79,1.00,.87,.80,.87,.72),
 "VVPL":Profile("Cao nguyên Pleiku",.89,1.04,.00,1.00,.76,.64),
 "VVPC":Profile("Thung lũng ven biển Phù Cát",.90,1.01,.85,.98,.85,.70),
 "VVTH":Profile("Ven biển Tuy Hòa",.80,.99,.90,.86,.92,.71),
 "VVBM":Profile("Cao nguyên Buôn Ma Thuột",.86,1.02,.00,.91,.80,.68),
 "VVCR":Profile("Bán đảo Cam Ranh",.57,.93,.86,.38,.62,.63),
 "VVPR":Profile("Ven biển khô Phan Rang",.48,.88,.56,.53,.50,.42),
 "VVPT":Profile("Ven biển khô Phan Thiết",.50,.89,.59,.58,.51,.44),
 "VVBH":Profile("Đồng bằng đồi thấp Biên Hòa",.68,.96,.00,.35,.69,.72),
 "VVTS":Profile("Đồng bằng đô thị Tân Sơn Nhất",.50,.86,.00,.14,.63,.64),
 "VVCT":Profile("Đồng bằng sông Cửu Long",.83,1.01,.00,.08,.72,.98),
}
SAMPLES=json.loads(Path(__file__).with_name("fog_terrain_samples.json").read_text())["stations"]
# Deployment gate: only numerical crossings where evidence warrants. A station
# may be restricted after retrospective validation; risk diagnostics still run.
# No local METAR = explicitly unvalidated, not a calibrated transfer.
OBS_SITES=frozenset(("VVTX","VVTH","VVNB","VVCI","VVDN","VVCR","VVTS","VVCT"))
# Filled only by the fixed retrospective validation; defaults are transparent.
RESTRICT_NUMERIC=frozenset()
RESTRICT_CEILING_3000=OBS_SITES-frozenset(("VVCI",))
RESTRICT_CEILING_1000=OBS_SITES

def valid(x,lo,hi):
    return type(x) in (int,float) and isfinite(x) and lo<=x<=hi
def bound(x,lo=0.,hi=1.):return min(hi,max(lo,x))
def m(r):return r.get("mos_values") or {}
def qc(r):return m(r).get("quality_control") or {}
def ens(r):return (m(r).get("aviation_v2") or {}).get("ensemble") or {}
def member_values(r):
    return {k:min(10000.,v) for k,v in (ens(r).get("visibility_members_m") or {}).items()
            if k in ("IFS","ICON","GFS") and valid(v,0,200000)}
def wind(r):
    x=r.get("wind_speed_10m")
    if not valid(x,0,180):return None
    return x/3.6 if r.get("wind_unit") in ("kmh","km/h") else x if r.get("wind_unit") in ("ms","m/s") else None
def gap(r):
    t,td=r.get("temperature_2m"),r.get("dew_point_2m")
    return t-td if valid(t,-40,60) and valid(td,-60,t) else None
def vapor_deficit(r):
    # Saturation vapor pressure difference in hPa, Magnus approximation.
    g=gap(r)
    if g is None:return None
    e=lambda t:6.112*exp(17.62*t/(243.12+t))
    return e(r["temperature_2m"])-e(r["dew_point_2m"])
def usable(r):
    return (qc(r).get("surface_ok") is True and qc(r).get("direct_visibility_only") is False
        and gap(r) is not None and valid(r.get("relative_humidity_2m"),0,100)
        and wind(r) is not None and valid(r.get("weather_code"),0,99)
        and valid(r.get("precipitation"),0,500))
def convection(r):
    return r.get("weather_code") in (95,96,99) or (m(r).get("aviation_v2") or {}).get("precipitation",{}).get("convection") in ("model_thunder","ingredients")
def moist(r,rh,spread):
    return usable(r) and r["relative_humidity_2m"]>=rh and gap(r)<=spread
def stable_direction(rows):
    ds=[r.get("wind_direction_10m") for r in rows]
    return all(valid(d,0,360) for d in ds) and all(abs((d-ds[-1]+180)%360-180)<=45 for d in ds)
def wetness(ctx):
    limits=(("rain6",2),("rain12",4),("rain24",6),("change",.03))
    return bound(max([0]+[ctx[k]/v for k,v in limits if valid(ctx.get(k),0,200)]))

def evidence(r,prev,prev2,code,site,dt):
    p=PROFILES[code];dem=SAMPLES[code]
    if prev is None or not usable(r) or not usable(prev):
        return {"state":"unknown","mode":"none","strength":0.,"severe":False,"vpd_hpa":vapor_deficit(r)}
    pair=(prev,r); winds=[wind(x) for x in pair]; g=gap(r); rh=r["relative_humidity_2m"]
    ctx=m(r).get("fog_context") or {}
    vd=vapor_deficit(r)
    if any(convection(x) for x in pair):
        return {"state":"convection","mode":"none","strength":0.,"severe":False,"vpd_hpa":vd}
    low=all(valid(x.get("cloud_cover_low"),75,100) for x in pair)
    q850=all(valid(x.get("relative_humidity_850hPa"),78,100) for x in pair)
    current_skin=ctx.get("skin")
    cold=valid(current_skin,-70,r["dew_point_2m"]+.5)
    wet=wetness(ctx)
    cooling=max(0.,prev["temperature_2m"]-r["temperature_2m"])
    if prev2 is not None and usable(prev2):cooling=max(cooling,(prev2["temperature_2m"]-r["temperature_2m"])/2)
    night=all(sun_height_sine(site,dt-timedelta(hours=i))<.03 for i in (0,1))
    period=season(code,dt.month)
    seasonal=period in ("Mùa đông","Cuối đông và xuân","Mùa mưa","Mưa thu đông")
    dry=max(x["precipitation"] for x in pair)<.2
    shelter=dem["shelter_fraction"]
    wcap=site["wind_cap_kmh"]/3.6*p.mixing*(1+.25*shelter)
    near=all(moist(x,89,2.) for x in pair)
    tight=all(moist(x,95,.8) for x in pair)
    # Subgrid cooling index, a potential not a temperature correction or LWC.
    subgrid=bound(.55*p.cooling*bound(cooling/.5)+.32*shelter+.23*p.water*wet,0,.9)
    margin=g-subgrid
    strength=0.;mode="none";severe=False
    # Model fog with persistent humid air is distinct from a derived fog signal.
    if near and all(x["weather_code"] in (45,48) for x in pair) and max(winds)<=6:
        mode="model_fog";strength=.88;severe=tight
    elif (dry and night and near and max(winds)<=wcap and
          (cooling>=.18 or cold or g<=.4) and
          (valid(prev.get("cloud_cover"),0,70) or cold) and
          (wet>.2 or margin<=.5 or cold)):
        mode="radiation";strength=bound(.54+.19*p.cooling+.12*shelter+.10*wet+.04*seasonal)
        severe=tight and (margin<=.25 or cold) and max(winds)<=wcap
    elif (low and q850 and all(moist(x,87,2.5) for x in pair)
          and max(winds)<=5.5 and all(x["precipitation"]<1.5 for x in pair)
          and (all(x["weather_code"] in (51,53,55,56,57) for x in pair)
               or all(0.02<=x["precipitation"]<.7 for x in pair))):
        mode="drizzle_stratus";strength=bound(.53+.24*p.drizzle+.05*seasonal+.06*wet)
        severe=tight and all(x["weather_code"] in (51,53,55,56,57) for x in pair)
    elif (site["terrain"]=="highland" and low and q850 and near and max(winds)<=5):
        mode="highland_cloud";strength=bound(.56+.22*p.upslope+.10*shelter+.05*seasonal)
        severe=tight and min(x["cloud_cover_low"] for x in pair)>=90
    elif near and low and q850 and stable_direction(pair) and 1<=min(winds)<=max(winds)<=7:
        sector=SEA.get(code)
        onshore=sector and all(sector[0]<=x["wind_direction_10m"]<=sector[1] for x in pair)
        upslope=all(dem["center_m"]-max(dem["ring5_m"][round(x["wind_direction_10m"]/45)%8],
                     dem["ring15_m"][round(x["wind_direction_10m"]/45)%8])>=25 for x in pair)
        if onshore and p.marine>=.55 and (cold or (seasonal and p.marine>=.8)):
            mode="marine_advection";strength=bound(.53+.25*p.marine+.10*cold+.06*seasonal)
            severe=tight and cold
        elif upslope and p.upslope>=.5:
            mode="terrain_upslope";strength=bound(.56+.25*p.upslope+.07*shelter)
            severe=tight and g<=.5
        elif cold:
            mode="cold_surface_advection";strength=bound(.61+.14*p.cooling+.07*wet)
            severe=tight
    if mode=="none" and all(x["precipitation"]>=.5 for x in pair) and all(moist(x,82,3.5) for x in pair):
        # Rain extinction is already present in NWP; reconcile models, never add rain opacity again.
        mode="rain_attenuation";strength=.67+.1*p.drizzle;severe=all(x["precipitation"]>=3 for x in pair)
    # Moist haze proxy: aerosol/LWC unavailable. Watch only, cannot trigger a threshold crossing.
    if mode=="none" and all(moist(x,82,3.5) for x in pair) and max(winds)<=2.2 and (low or wet>.4):
        mode="moist_visibility_watch";strength=.42+.10*p.water
    return dict(state="known",mode=mode,strength=round(strength,3),severe=bool(severe),
                vpd_hpa=round(vd,3),saturation_margin_c=round(margin,3),
                wetness=round(wet,3),shelter=shelter,season=period)

def supports(r,threshold):
    a=member_values(r); votes=sorted(v for v in a.values() if v<threshold)
    return a,votes
def supported_target(row,prev,threshold,ev):
    a,votes=supports(row,threshold)
    old,pvotes=supports(prev,threshold) if prev is not None else ({},[])
    if len(votes)<2 or len(pvotes)<2 or ev["strength"]<.67 or ev["mode"]=="moist_visibility_watch":return None
    # Require the less severe of two supporting models; use current + preceding
    # hours, rejecting strongly opposing members and a single transient crash.
    if any(v>3*threshold for v in a.values()) or any(v>3*threshold for v in old.values()):return None
    if threshold==1000 and not ev["severe"]:return None
    target=max(votes[1],pvotes[1])
    return max(50.,target)

def consensus_target(row,prev,old,ev):
    # A less extreme, within-category adjustment only: the second-lowest
    # named-model value in each of two hours must be substantially lower.
    if prev is None or ev["strength"]<.67 or not valid(old,1000,200000):return None
    a,b=member_values(row),member_values(prev)
    if min(len(a),len(b))<2:return None
    target=max(sorted(a.values())[1],sorted(b.values())[1],50.)
    if target>=.85*old or max(*a.values(),*b.values())>min(old,1.8*target):return None
    return target

# VVTX December-only research MOS. Fixed coefficients from the 15 and 17 Dec
# stored forecasts (93 pairs, 14 events); not an operational calibrated probability.
# The 2,200 m target is the median observed <3 km in those training pairs.
VVTX_MOS_WEIGHTS=(-2.5288160937784605,-.2901541926364565,.9669508216793926,
                  6.864307681892828,.11369305654052289,.13418576488444026,
                  -4.070072286927332,.08317342025916694,-1.2876802600386978)
def local_score(row,dt):
    if dt.month!=12 or not usable(row) or convection(row):return None
    t,p,cc,rain=row.get("temperature_2m"),row.get("surface_pressure"),row.get("cloud_cover_low"),row.get("precipitation")
    old=(m(row).get(VERSION) or {}).get("visibility_before_m",row.get("visibility_m"))
    w=wind(row)
    if not (valid(t,10,24) and valid(p,1010,1028) and valid(cc,75,100)
            and valid(rain,0,1.499999) and row["relative_humidity_2m"]>=70
            and gap(row)<=6 and w<=4.2 and valid(old,0,200000)):return None
    hr=dt.hour*pi/12
    x=(log(max(old,50)/3000),vapor_deficit(row),w,cc/100,t,p-1015,log1p(rain),sin(hr),cos(hr))
    return -8.591703668254613+sum(v*k for v,k in zip(x,VVTX_MOS_WEIGHTS))

def local_target(code,row,prev,dt):
    if code!="VVTX" or prev is None:return None
    a,b=local_score(row,dt),local_score(prev,dt-timedelta(hours=1))
    return 2200. if a is not None and b is not None and min(a,b)>=0 else None

def vvtx_drying_evidence(row,prev,site,dt,ev):
    """Conservative exception to local <3 km MOS, not a diagnosis of clear air.

    Daytime drying and distinct models must agree in two consecutive hours.
    WMO 51 is a model code, not measured drizzle intensity. Permit up to
    0.3 mm/h only to veto the statistical 2.2-km collapse (amount/code may
    disagree); numerical recovery additionally needs <=0.1 mm/h now.
    """
    if (site.get("code")!="VVTX" or dt.month!=12 or prev is None
        or ev.get("state")!="known" or ev.get("mode")!="none"
        or sun_height_sine(site,dt)<=0):
        return None
    a,b=member_values(row),member_values(prev)
    if len(set(a)&set(b))<2 or min(a.values())<5000 or min(b.values())<4000:
        return None
    for r in (prev,row):
        if (not usable(r) or convection(r) or r["weather_code"] not in (0,1,2,3,51)
            or r["precipitation"]>.3
            or (r["weather_code"] in (0,1,2,3) and r["precipitation"]>0)
            or (m(r).get("aviation_v2") or {}).get("fog_signal")!="none"):
            return None
    if not (gap(row)>=2.5 and gap(prev)>=2.0 and gap(row)>=gap(prev)
            and row["relative_humidity_2m"]<=85.5 and prev["relative_humidity_2m"]<=88
            and row["relative_humidity_2m"]<=prev["relative_humidity_2m"]
            and valid(row.get("visibility_raw"),5000,200000)):
        return None
    # Low baseline (<3 km), fog, stronger precipitation and any dissenting
    # model must retain protection. The lower named member is an upper bound,
    # not a fixed 10-km floor. No upward correction from a marginal prior hour.
    target=min(a.values()) if min(b.values())>=5000 and row["precipitation"]<=.1 else None
    return {"members_min_m":min(a.values()),"previous_members_min_m":min(b.values()),
            "recovery_target_m":target}


def combine_extinction(old,target,alpha):
    # beta proxy = -log(0.05)/V. Blend extinction, not distance; no added
    # unobserved aerosol/liquid water. Target is the conservative NWP vote.
    if old<=0 or target>=old:return old
    return max(target,1/((1-alpha)/old+alpha/target))

def signal(r,prev,ev,threshold,new):
    a,v=supports(r,threshold);_,pv=supports(prev,threshold) if prev is not None else ({},[])
    if valid(new,0,200000) and new<threshold:return "forecast_below"
    if ev["state"]=="unknown":return "unknown"
    if ev["state"]=="convection":return "watch" if v else "no_signal"
    if supported_target(r,prev,threshold,ev) is not None:return "strong"
    if v or (ev["strength"]>=.67 and (threshold==3000 or ev["severe"])):return "watch"
    return "no_signal"

def legacy_height(r):
    # Respect the existing station MOS; a cloud fraction or parcel LCL alone
    # is not a ceiling. Historical conditional height gets precedence.
    mm=m(r)
    for key in ("vvtx-historical-v1","vvth-historical-v1","terrain-physics-v1"):
        h=mm.get(key)
        if isinstance(h,dict):
            x=h.get("ceiling_ft")
            return x if valid(x,0,30000) else None
    old,bkn,low=mm.get("ceiling"),mm.get("bkn"),r.get("cloud_cover_low")
    if qc(r).get("cloud")=="estimated" and valid(old,0,30000) and (old<3000 or valid(bkn,.5,1) or valid(low,75,100)):return old
    return None

def deck(r,prev,ev,code):
    h=legacy_height(r)
    # Classification proxy independent of cloud-base height displayed in UI.
    # Low-cloud fraction is grid evidence, not BKN/OVC measured at the runway.
    if qc(r).get("cloud")!="estimated":
        return h,"no_signal" if qc(r).get("cloud")=="clear" else "unknown","no_signal" if qc(r).get("cloud")=="clear" else "unknown",None
    if prev is None or qc(prev).get("cloud")!="estimated" or not usable(r) or not usable(prev):
        return h, "forecast_below" if h is not None and h<3000 else "unknown", "forecast_below" if h is not None and h<1000 else "unknown",None
    pair=(prev,r)
    low=all(valid(x.get("cloud_cover_low"),78,100) for x in pair)
    lower_layer=all(valid(x.get("relative_humidity_850hPa"),78,100) for x in pair)
    # Use LCL and model base only as a *risk* bracket, not a numeric BKN/OVC height.
    bases=[x.get("estimated_cloud_base_ft") for x in pair]
    lcls=[lcl_ft(x.get("temperature_2m"),x.get("dew_point_2m")) for x in pair]
    bracket=max(bases+lcls) if all(valid(x,0,30000) for x in bases+lcls) else None
    hist=m(r).get("vvth-historical-v1") or {}
    def for_threshold(th):
        if h is not None and h<th:return "forecast_below"
        if th==3000 and hist.get("ceiling_low_signal") is True:return "strong"
        if code not in (RESTRICT_CEILING_3000 if th==3000 else RESTRICT_CEILING_1000) and low and lower_layer and all(moist(x,88,2.5) for x in pair) and bracket is not None and bracket<th:
            # 1000-ft flag requires a much stronger near-surface moisture/deck condition.
            if th==3000 or (ev["strength"]>=.67 and all(moist(x,93,1.2) for x in pair) and min(x["cloud_cover_low"] for x in pair)>=90):
                return "strong"
        if valid(r.get("cloud_cover_low"),50,100) and (th==3000 or (bracket is not None and bracket<1500)):
            return "watch"
        return "no_signal"
    return h,for_threshold(3000),for_threshold(1000),round(bracket) if bracket is not None else None

def apply(data,code,site,captured,parse,*,publication=None):
    if code not in PROFILES or site.get("code")!=code or not isinstance(captured,datetime) or captured.tzinfo is None:return 0
    if publication is not None and (not isinstance(publication,datetime) or publication.tzinfo is None):return 0
    prev=prev2=None;dt_prev=None;count=0
    for row in data:
        try:dt=parse(row["forecast_time"]);lead=(dt-captured).total_seconds()/3600
        except (TypeError,ValueError,AttributeError,KeyError):prev=prev2=dt_prev=None;continue
        if dt_prev is None or dt-dt_prev!=timedelta(hours=1):prev=prev2=None
        mm=m(row)
        if VERSION not in mm and 0<lead<=48 and (publication is None or dt>publication):
            ev=evidence(row,prev,prev2,code,site,dt)
            old=row.get("visibility_m");new=old;reason="keep_baseline";target=None;alpha=None
            local_veto=False;score=local_score(row,dt) if code=="VVTX" else None
            target1=supported_target(row,prev,1000,ev) if prev is not None else None
            target3=supported_target(row,prev,3000,ev) if prev is not None else None
            drying=vvtx_drying_evidence(row,prev,site,dt,ev) if code=="VVTX" else None
            # No double attenuation: v9, local MOS, rain and mist stay in old;
            # reconcile in extinction only if another stricter threshold has model support.
            if code in RESTRICT_NUMERIC:reason="validation_hold"
            elif usable(row) and valid(old,0,200000) and old>=1000:
                target=target1 if target1 is not None else target3 if old>=3000 else None
                if target is not None and target<old:
                    alpha=bound(.52+.34*ev["strength"],.70,.88)
                    candidate=combine_extinction(min(old,10000),target,alpha)
                    threshold=1000 if target1 is not None else 3000
                    if threshold==3000:candidate=max(1000,candidate)
                    # Only apply when the independently supported category is reached.
                    candidate=max(target,round(candidate,1))
                    if candidate<threshold and candidate<old:
                        new=candidate;reason="persistent_model_extinction"
                if new==old:
                    t=consensus_target(row,prev,old,ev)
                    if t is not None:
                        alpha=bound(.30+.28*ev["strength"],.45,.60)
                        floor=3000 if old>=3000 else 1000
                        candidate=max(floor,round(combine_extinction(old,t,alpha),1))
                        if candidate<old:
                            new=candidate;target=t;reason="consensus_extinction_within_category"
                local=local_target(code,row,prev,dt)
                if local is not None and old>=3000 and new>=3000:
                    if drying is None:
                        new=local;target=local;alpha=None;reason="local_mos_3km"
                    else:
                        reason="local_mos_veto_drying";local_veto=True
                # Do not lift any independently supported low forecast, nor
                # undo a prior extinction reduction. Conditional recovery uses
                # the conservative lower of current named models, capped 10 km.
                if local_veto and new==old and old>=3000:
                    recovery=drying["recovery_target_m"]
                    if recovery is not None and recovery>old:
                        new=recovery;target=recovery;alpha=None;reason="vvtx_drying_model_recovery"
            if new!=old:
                row["visibility_m"]=new
                row["vis_source"]=str(row.get("vis_source") or "NWP")+" · FogPhysics"
                count+=1
            h,c3,c1,bracket=deck(row,prev,ev,code)
            if (m(row).get("vvth-historical-v1") or {}).get("ceiling_low_signal") is True and c3!="forecast_below":c3="strong"
            s3,s1=signal(row,prev,ev,3000,new),signal(row,prev,ev,1000,new)
            # Nested threshold signals: a forecast <1000 always also <3000.
            if c1=="forecast_below":c3="forecast_below"
            elif c1=="strong" and c3 not in ("strong","forecast_below"):c3="strong"
            if s1=="forecast_below":s3="forecast_below"
            elif s1=="strong" and s3 not in ("strong","forecast_below"):s3="strong"
            rec=dict(version=VERSION,profile=PROFILES[code].name,lead_h=round(lead,2),
                     validation="local_archive_checked" if code in OBS_SITES else "physics_only_no_local_METAR",
                     sample_relief_m=SAMPLES[code]["relief_m"],sample_shelter=SAMPLES[code]["shelter_fraction"],
                     evidence=ev,visibility_before_m=old,visibility_after_m=new,visibility_reason=reason,
                     members_m=member_values(row),applied_target_m=target,local_mos_score=score,target3_m=target3,target1_m=target1,extinction_alpha=round(alpha,3) if alpha is not None else None,
                     visibility_3km_signal=s3,visibility_1km_signal=s1,ceiling_ft=h,
                     ceiling_state="legacy_mos_conditional" if h is not None else "no_numeric_ceiling",
                     ceiling_3000ft_signal=c3,ceiling_1000ft_signal=c1,deck_proxy_ft=bracket)
            if code=="VVTX":
                rec.update(revision=VVTX_REVISION,drying_evidence=drying,
                           local_mos_veto=local_veto)
            row["mos_values"]=dict(mm,**{VERSION:rec})
        prev2,prev,dt_prev=prev,row,dt
    return count

