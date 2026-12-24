"""Post-process the 12–72 h main forecast using archived IFS and station MOS."""
import math
from datetime import datetime

VERSION = "pbl23main1"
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
        qc=(r.get('mos_values') or {}).get('quality_control') or {}
        if qc and (qc.get('direct_visibility_only') or qc.get('cloud')!='estimated' or not qc.get('probability_ok')):
            continue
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
            x=features(dt,lead,*values)
            key='pbl_main'
            meta=r.get('mos_values') or {}
            if key in meta:
                continue
            old=[r['visibility_m'],r['estimated_cloud_base_ft'],r['pop_calibrated']]
            new=adjust(old,r['estimated_cloud_top_ft'],r['thunder_probability'],
                       predict(x,profile),profile,direct)
            patch=dict(zip(['visibility_m','estimated_cloud_base_ft','pop_calibrated'],new))
            patch['mos_values']=dict(meta,pbl_main=dict(before=old,local=profile['local'],
                                         direct=direct,lead=int(lead),version=VERSION))
            if new[0]!=old[0]:
                patch['vis_source']=str(r.get('vis_source') or 'NWP')+' + PBL'
            if r.get('rain_level')!='Mưa phùn nhẹ / Mù ẩm':
                patch['rain_level']=('Rất cao' if new[2]>=80 else 'Cao' if new[2]>=60
                                     else 'Trung bình' if new[2]>=40 else 'Thấp')
            r.update(patch)
        except (KeyError,ValueError,TypeError,IndexError,OverflowError):
            continue


def vector(old,p):
    v,b,r=old
    return [1,min(v,10000)/10000,math.log1p(b/1000),r/100,*p]


def adjust(old,top,ts,p,profile,direct):
    v,b,r=old
    if not all(math.isfinite(a) and a>=0 for a in [v,b,r,top,ts,*p]) or r>100 or top<b:
        raise ValueError
    x=vector(old,p)
    z=[sum(i*j for i,j in zip(x,w,strict=True)) for w in profile['reg']]
    if not all(math.isfinite(i) for i in z):
        raise ValueError
    # Conservative blend policy. Do not raise low visibility or low cloud bases.
    alpha=.5 if direct and profile['local'] else .25
    def blend(a,target):
        return a+alpha*(target-a)
    nv=v
    if 3000<=v<10000:
        lo,hi=(3000,5000) if v<5000 else (5000,8000) if v<8000 else (8000,10000)
        nv=min(hi-1,round(blend(v,min(hi,max(lo,10000*z[0])))))
    nb=b
    if b>1000:
        nb=min(top,round(blend(b,max(1000,1000*math.expm1(min(5,z[1]))))))
    nr=round(blend(r,max(0,min(100,z[2]*100))),1)
    nr=max(nr,min(r,ts))
    if (r>=50)!=(nr>=50):
        nr=r
    return [nv,nb,nr]

