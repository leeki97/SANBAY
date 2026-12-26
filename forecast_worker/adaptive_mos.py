"""SANBAY Adaptive Physics–MOS V3.0: station-local, causal shadow corrections.

Operational baseline remains immutable. Candidate values have a separate schema.
No current observation may be used as a future verifying observation. METAR
9999/CAVOK is right-censored at 10 km; RVR is never a visibility surrogate.
"""

from datetime import datetime, timedelta, timezone
import math
import re
from collections import defaultdict

VERSION = "adaptive-physics-mos-v3.0"
MAX_AGE = timedelta(minutes=90)
HORIZON = timedelta(hours=3)
VIS_THRESHOLDS = (1000, 3000)
FIELDS = ("visibility_m", "temperature_c", "dewpoint_c", "wind_u_ms", "wind_v_ms", "ceiling_ft")
# Design limits, not climatological fits. The held-out gate must be passed before
# a correction is eligible; coefficients are intentionally conservative.
LIMITS = {"temperature_c": 3., "dewpoint_c": 3., "wind_u_ms": 5., "wind_v_ms": 5., "ceiling_ft": 1200.}
ALPHAS = (.25, .5, .75, 1.)
MIN_TRAIN = 48
MIN_TEST = 48
MIN_TRAIN_DAYS = 3
MIN_TEST_DAYS = 3
MIN_EVENTS = 5


def timestamp(value):
    if isinstance(value, datetime):
        dt = value
    elif type(value) in (float,int):
        dt = datetime.fromtimestamp(value, timezone.utc)
    else:
        dt = datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("timestamp requires timezone")
    return dt.astimezone(timezone.utc)


def number(x,lo,hi):
    if type(x) in (float,int) and math.isfinite(x) and lo <= x <= hi:
        return float(x)
    return None


def vis(x):
    x = number(x,0,200000)
    return None if x is None else min(10000.,10000. if x==9999 else x)


def uv(speed, direction):
    if speed is None or direction is None: return None,None
    angle=math.radians(direction)
    return -speed*math.sin(angle),-speed*math.cos(angle)


def parse_metar(item, codes, now):
    """Strict international METAR tokens; no inferred RVR, cloud or QNH."""
    code=item.get("icaoId")
    raw=item.get("rawOb")
    if code not in codes or not isinstance(raw,str) or len(raw)>1000: return None
    try:
        when=timestamp(item.get("obsTime"))
    except (TypeError,ValueError,AttributeError,OverflowError): return None
    if when>now or now-when>timedelta(hours=26): return None
    tokens=raw.strip().rstrip("=").split()
    if not tokens: return None
    i=1 if tokens[0] in ("METAR","SPECI") else 0
    if len(tokens)<i+3 or tokens[i]!=code or not re.fullmatch(r"\d{6}Z",tokens[i+1]): return None
    # AWC supplies exact report time. Reject a mismatch rather than guessing day/month.
    if tokens[i+1]!=when.strftime("%d%H%MZ"): return None
    body=tokens[i+2:]
    if "NIL" in body: return None
    # Stop at the first forecast/remarks group; never interpret trend as observation.
    end=next((j for j,x in enumerate(body) if x in ("RMK","TEMPO","BECMG","NOSIG","PROB30","PROB40","TREND")),len(body))
    body=body[:end]
    while body and body[0] in ("AUTO","COR"): body=body[1:]
    out=dict(code=code,observed=when.isoformat(),received=now.isoformat(),source="AWC METAR",raw=raw)
    if not body: return out
    match=re.fullmatch(r"(\d{3}|VRB)(\d{2,3})(?:G(\d{2,3}))?(KT|MPS|KMH)",body[0])
    if match:
        d,s,g,unit=match.groups()
        factor={"KT":.514444,"MPS":1.,"KMH":1/3.6}[unit]
        speed=number(int(s)*factor,0,80)
        direction=number(int(d),0,360) if d!="VRB" else None
        out.update(wind_speed_ms=speed,wind_direction_deg=direction,wind_gust_ms=number(int(g)*factor,0,100) if g else None)
        out["wind_u_ms"],out["wind_v_ms"]=uv(speed,direction)
        j=1
        if len(body)>j and re.fullmatch(r"\d{3}V\d{3}",body[j]): j+=1
        if len(body)>j:
            token=body[j]
            if token=="CAVOK": out.update(visibility_m=10000.,visibility_censored=True,cloud_state="cavok")
            elif re.fullmatch(r"\d{4}",token):
                value=int(token)
                if 0<=value<=9999:
                    out.update(visibility_m=vis(value),visibility_censored=value==9999)
    ceilings=[]; vertical=[]; cloud_codes=[]; wx=[]
    for token in body:
        c=re.fullmatch(r"(FEW|SCT|BKN|OVC)(\d{3}|///)(CB|TCU)?",token)
        if c:
            amount,height,kind=c.groups()
            cloud_codes.append(token)
            if amount in ("BKN","OVC") and height!="///": ceilings.append(int(height)*100)
        if re.fullmatch(r"VV(\d{3}|///)",token):
            vertical.append(token)
        if token in ("NSC","NCD","SKC","CLR"): cloud_codes.append(token)
        temp=re.fullmatch(r"(M?\d{2}|//)/(M?\d{2}|//)",token)
        if temp:
            def degree(x): return None if x=="//" else (-int(x[1:]) if x.startswith("M") else int(x))
            out["temperature_c"]=number(degree(temp[1]),-70,60)
            out["dewpoint_c"]=number(degree(temp[2]),-80,60)
            if out["temperature_c"] is not None and out["dewpoint_c"] is not None and out["dewpoint_c"]>out["temperature_c"]:
                out["dewpoint_c"]=None
        if re.fullmatch(r"Q\d{4}",token): out["qnh_hpa"]=number(int(token[1:]),800,1100)
        if re.fullmatch(r"[-+]?((VC)?(MI|PR|BC|DR|BL|SH|TS|FZ)?)(DZ|RA|SN|SG|IC|PL|GR|GS|UP|BR|FG|FU|VA|DU|SA|HZ|PY|PO|SQ|FC|SS|DS)+",token):
            wx.append(token)
    if ceilings: out.update(ceiling_ft=min(ceilings),cloud_state="bkn_ovc")
    elif vertical: out.update(cloud_state="vertical_visibility",vertical_visibility=vertical)
    elif cloud_codes and "cloud_state" not in out:
        # FEW/SCT are not a measured ceiling. Unknown BKN/OVC is not clear.
        out["cloud_state"]="reported_layers" if any(x.startswith(("BKN","OVC")) for x in cloud_codes) else "no_reported_bkn_ovc"
    out["layers"]=cloud_codes
    out["weather"]=wx
    return out


def legacy_observation(row):
    try:
        when=timestamp(row["observed"])
        v=vis(row["visibility_m"])
        if v is None: return None
        # Imported history lacks receipt time; 15-minute delay is an explicit
        # simulation assumption, not proof of operational availability.
        return dict(code=row["code"],observed=when.isoformat(),received=(when+timedelta(minutes=15)).isoformat(),
                    source="METAR archive (visibility only; simulated receipt)",visibility_m=v,
                    visibility_censored=v>=10000,legacy=True)
    except (KeyError,ValueError,TypeError,AttributeError): return None


def forecast_values(row):
    meta=row.get("mos_values") or {}
    # Reuse the final station-specific Physics–MOS baseline. No second
    # terrain/fog correction, no cloud-base-as-ceiling substitution.
    ceiling=None
    for key in ("fog-physics-v2","vvtx-historical-v1","vvth-historical-v1","terrain-physics-v1"):
        if key in meta:
            ceiling=number((meta[key] or {}).get("ceiling_ft"),0,60000)
            break
    else: ceiling=number(meta.get("ceiling"),0,60000)
    speed=number(row.get("wind_speed_10m"),0,300)
    unit=row.get("wind_unit")
    speed=speed/3.6 if speed is not None and unit=="kmh" else speed if unit in ("ms","m/s") else None
    u,v=uv(speed,number(row.get("wind_direction_10m"),0,360))
    return dict(visibility_m=vis(row.get("visibility_m")),temperature_c=number(row.get("temperature_2m"),-70,60),
                dewpoint_c=number(row.get("dew_point_2m"),-80,60),wind_u_ms=u,wind_v_ms=v,ceiling_ft=ceiling)


def nearest(rows, when, tolerance=1800):
    if not rows:return None
    t=min(rows,key=lambda x:abs((x-when).total_seconds()))
    return rows[t] if abs((t-when).total_seconds())<=tolerance else None


def candidate(field, base, at_obs, measured, lead_h, alpha=.5):
    vals=(base,at_obs,measured,lead_h,alpha)
    if not all(type(x) in (int,float) and math.isfinite(x) for x in vals) or not 0<lead_h<=3 or not 0<=alpha<=1: return None
    # Decay from the actual observation time, including its age.
    w=alpha*math.exp(-lead_h/1.5)
    if field=="visibility_m":
        if min(base,at_obs,measured)<0:return None
        base,at_obs,measured=map(vis,(base,at_obs,measured))
        delta=max(-math.log(2),min(math.log(2),math.log((measured+50)/(at_obs+50))))
        proposed=max(0,min(10000.,(base+50)*math.exp(w*delta)-50))
        # A clear METAR must never erase a modeled low visibility signal.
        if base<3000 and proposed>base: proposed=base
        return round(proposed)
    limit=LIMITS.get(field)
    if limit is None:return None
    change=max(-limit,min(limit,measured-at_obs))
    proposed=base+w*change
    if field=="ceiling_ft":
        if base<1000 and proposed>base: proposed=base
        proposed=max(0,min(60000,proposed))
    if field=="temperature_c": proposed=max(-70,min(60,proposed))
    if field=="dewpoint_c": proposed=max(-80,min(60,proposed))
    return round(proposed,2)


def choose_observation(observations, code, issue, *, allow_legacy=True):
    eligible=[]
    for item in observations:
        if item.get("code")!=code or (item.get("legacy") and not allow_legacy):continue
        try:
            obs,received=timestamp(item["observed"]),timestamp(item["received"])
        except (KeyError,ValueError,TypeError,AttributeError):continue
        if obs<=received<=issue and issue-obs<=MAX_AGE: eligible.append(item)
    return max(eligible,key=lambda x:(timestamp(x["observed"]),not x.get("legacy",False)),default=None)


def make_rows(code, rows, observations, issue, alpha=.5):
    # rows keys are UTC datetimes, matching the app's timestamp conversion.
    obs=choose_observation(observations,code,issue)
    if not obs:return None,[]
    observed=timestamp(obs["observed"])
    baseline_at_obs=nearest(rows,observed)
    if baseline_at_obs is None:return obs,[]
    old=forecast_values(baseline_at_obs)
    result=[]
    for when,row in sorted(rows.items()):
        if not issue<when<=observed+HORIZON:continue
        base=forecast_values(row)
        trial={}
        for field in FIELDS:
            value=candidate(field,base.get(field),old.get(field),obs.get(field),(when-observed).total_seconds()/3600,alpha)
            if value is not None:trial[field]=value
        # Both temperature and dew point must be physically consistent.
        if "dewpoint_c" in trial and trial["dewpoint_c"]>trial.get("temperature_c",base.get("temperature_c") if base.get("temperature_c") is not None else 60):
            trial.pop("dewpoint_c")
        if "temperature_c" in trial and base.get("dewpoint_c") is not None and trial["temperature_c"]<trial.get("dewpoint_c",base["dewpoint_c"]):
            trial.pop("temperature_c")
        if not {"wind_u_ms","wind_v_ms"}<=trial.keys():
            trial.pop("wind_u_ms",None);trial.pop("wind_v_ms",None)
        if trial:
            result.append(dict(valid_at=when.isoformat(),baseline={k:base[k] for k in trial},candidate=trial))
    return obs,result


def metrics(pairs):
    n=len(pairs)
    maeb=sum(abs(o-b) for o,b,c in pairs)/n if n else None
    maec=sum(abs(o-c) for o,b,c in pairs)/n if n else None
    out=dict(n=n,mae_baseline=round(maeb,2) if n else None,mae_candidate=round(maec,2) if n else None)
    for t in VIS_THRESHOLDS:
        def stat(i):
            return dict(misses=sum(o<t and x>=t for o,x in ((p[0],p[i]) for p in pairs)),
                        false_alarms=sum(o>=t and x<t for o,x in ((p[0],p[i]) for p in pairs)),
                        hits=sum(o<t and x<t for o,x in ((p[0],p[i]) for p in pairs)))
        out[str(t)]=dict(events=sum(o<t for o,b,c in pairs),baseline=stat(1),candidate=stat(2))
    return out


def replay(code, archives, obs, *, prospective=False):
    """Compare one latest eligible forecast per target; no target used as input.

    Replay archive capture is not publication time. Use +60min conservative
    assumed availability and explicitly never promote from replay.
    Prospective evidence is supplied separately from immutable issue snapshots.
    """
    measurements={}
    for o in obs:
        if o.get("code")!=code or o.get("visibility_m") is None:continue
        t=timestamp(o["observed"])
        if t.minute or t.second:continue
        measurements[t]=o["visibility_m"]
    sample=[]
    for target,actual in sorted(measurements.items()):
        issue=target-timedelta(hours=1)
        usable=[(captured,rows) for captured,rows in archives if captured+timedelta(hours=1)<=issue and target in rows]
        if not usable:continue
        _,rows=max(usable,key=lambda pair:pair[0])
        _,trials=make_rows(code,rows,obs,issue)
        trial=next((r for r in trials if timestamp(r["valid_at"])==target and "visibility_m" in r["candidate"]),None)
        if trial:
            sample.append((target,actual,trial["baseline"]["visibility_m"],trial["candidate"]["visibility_m"]))
    data=[(o,b,c) for _,o,b,c in sample]
    res=metrics(data)
    # This is a pre-registered replay, not an independently calibrated MOS.
    res.update(days=len({t.date() for t,*_ in sample}),method="archived replay, 1h target; capture +60m; retrospective receipt +15m",
               activation=False,reason="replay_not_prospective")
    return res


def prospective_score(code,snapshots,observations,current_version):
    """Frozen forecast candidates, later independent observations, chronological
    split and no leakage. This gate is intentionally visibility-only.
    """
    measured={}
    for o in observations:
        if o.get("code")!=code or o.get("visibility_m") is None: continue
        t=timestamp(o["observed"])
        if t.minute==0 and t.second==0: measured[t]=o["visibility_m"]
    # One prediction per target, chosen by predefined nearest issue >=1 h prior.
    pairs={}
    for snap in snapshots:
        if snap.get("code")!=code or snap.get("version")!=VERSION or snap.get("baseline_version")!=current_version:continue
        issue=timestamp(snap["issued_at"])
        input_obs=snap.get("observation") or {}
        if input_obs.get("legacy") or input_obs.get("code")!=code:continue
        try:
            if not timestamp(input_obs["received"])<=issue:continue
        except (KeyError,ValueError,TypeError):continue
        for r in snap.get("rows",[]):
            target=timestamp(r["valid_at"])
            if target not in measured or not 1<=((target-issue).total_seconds()/3600)<=2:continue
            b=(r.get("baseline") or {}).get("visibility_m");c=(r.get("candidate") or {}).get("visibility_m")
            if b is None or c is None: continue
            old=pairs.get(target)
            if old is None or issue>old[0]:pairs[target]=(issue,measured[target],b,c)
    ordered=sorted(pairs.items())
    days=sorted({t.date() for t,_ in ordered})
    split=max(0,len(days)-MIN_TEST_DAYS)
    train=[(o,b,c) for t,(_,o,b,c) in ordered if t.date() in days[:split]]
    test=[(o,b,c) for t,(_,o,b,c) in ordered if t.date() in days[split:]]
    s=metrics(test)
    # Fixed candidate is not optimized on this held-out period. Training
    # partition is a separate coverage check; no post-hoc threshold tuning.
    ready=(len(days[:split])>=MIN_TRAIN_DAYS and len(days[split:])>=MIN_TEST_DAYS and len(train)>=MIN_TRAIN and len(test)>=MIN_TEST
           and all(s[str(t)]["events"]>=MIN_EVENTS for t in VIS_THRESHOLDS))
    improved=ready and s["mae_baseline"] is not None and s["mae_baseline"]>0 and s["mae_candidate"]<=.95*s["mae_baseline"] and all(
        s[str(t)]["candidate"][k]<=s[str(t)]["baseline"][k] for t in VIS_THRESHOLDS for k in ("misses","false_alarms"))
    s.update(train_n=len(train),train_days=len(days[:split]),test_days=len(days[split:]),eligible=bool(improved),
             reason="passed" if improved else "insufficient_or_no_improvement")
    return s
