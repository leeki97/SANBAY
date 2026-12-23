"""Shadow predictions only. Coefficients and audit counts from private calibration store."""
import math
from datetime import datetime

VERSION = "pbl23a"
KEYS = ["visibility","temperature_2m","dew_point_2m","cloud_cover_low",
        "wind_speed_10m","precipitation","weather_code","wind_direction_10m"]
UNITS = ["m","°C","°C","%","km/h","mm","wmo code","°"]


def features(dt, lead, v,t,td,low,speed,pr,wx,wd):
    if not all(math.isfinite(x) for x in (lead,v,t,td,low,speed,pr,wx,wd)):
        raise ValueError
    if min(v,speed,pr,low,wd)<0 or low>100 or wd>360 or td>t+0.5:
        raise ValueError
    gap=max(0,t-td)
    w=speed/3.6
    h=dt.hour*math.pi/12
    m=dt.month*math.pi/6
    a=math.radians(wd)
    return [1,math.log1p(v/1000),t/10,gap,math.log1p(gap),low/100,w,
            math.log1p(pr),float(pr>0),float(wx in (45,48)),float(51<=wx<=57),
            w*math.sin(a),w*math.cos(a),math.sin(h),math.cos(h),
            math.sin(m),math.cos(m),lead/72,low/100*math.exp(-gap),math.exp(-w)]


def predict(x,profile):
    z=[sum(a*b for a,b in zip(x,c,strict=True)) for c in profile['weights']]
    p=[1/(1+math.exp(-max(-40,min(40,r)))) for r in z[:5]]
    p[1]=max(p[0],p[1])
    p[2]=max(p[1],p[2])
    return p


def apply(data,inputs,profile,parse):
    cycle=(inputs.get('_model_cycles') or {}).get('ecmwf_ifs')
    start=datetime.fromisoformat(cycle.replace('Z','+00:00'))
    if not start.tzinfo:
        return
    src=inputs.get('ifs') or {}
    h=src.get('hourly') or {}
    units=src.get('hourly_units') or {}
    idx={s:i for i,s in enumerate(h.get('time',[]))}
    exact=src.get('utc_offset_seconds')==25200 and [units.get(k) for k in KEYS]==UNITS
    for r in data:
        dt=parse(r['forecast_time'])
        lead=(dt-start).total_seconds()/3600
        if not 12<=lead<=72:
            continue
        try:
            i=idx.get(dt.strftime('%Y-%m-%dT%H:%M'))
            direct=exact and i is not None
            if direct:
                values=[h[k][i] for k in KEYS]
            elif r.get('wind_unit')=='kmh':
                values=[r['visibility_raw']]+[r[k] for k in KEYS[1:]]
            else:
                continue
            p=predict(features(dt,lead,*values),profile)
            trial=dict(lead=int(lead),direct=direct,local=profile['local'],
                       prob=[round(100*j,2) for j in p])
            trial['audit']=profile.get('audit',[])
            r['mos_values']=dict(r.get('mos_values') or {},pbl=trial)
        except (KeyError,ValueError,TypeError,IndexError):
            continue
