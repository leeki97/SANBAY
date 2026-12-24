"""MOS thực nghiệm. Cùng một hàm đặc trưng cho học và sử dụng."""
import math
import json
from pathlib import Path
from functools import lru_cache

from model_fields import IFS_STATION_FIELDS as FIELDS
def station(code):
    return "VVPK" if code=="VVPL" else code

def humidity(t,td):
    return min(100.,100*math.exp(17.625*(td/(243.04+td)-t/(243.04+t))))

def features(dt,row):
    v,t,td,cl,w,r,wc,angle,gust,total,press=row
    if not all(math.isfinite(x) for x in row) or min(w,gust,r,v)<0 or not (0<=angle<=360 and 0<=cl<=100 and 0<=total<=100):
        raise ValueError('Đầu vào IFS thiếu hoặc sai miền')
    gap=max(0,t-td)
    hr=dt.hour*math.pi/12
    day=dt.timetuple().tm_yday*math.pi*2/365.25
    rad=math.radians(angle)
    return [round(a,6) for a in (1,(t-25)/5,(td-20)/5,gap/5,min(2,gap),cl/100,w/10,
            math.log1p(r),min(r*5,1),math.log1p(v/1000),min(v/5000,1),math.cos(hr),math.sin(hr),
            math.sin(2*hr),math.cos(2*hr),math.sin(day),math.cos(day),math.sin(rad),math.cos(rad),
            math.sin(rad)*w/10,math.cos(rad)*w/10,gust/20,total/100,(press-1010)/10,
            wc in (95,96,99),wc in (45,48),wc in (51,53,55))]

@lru_cache(maxsize=1)
def models():
    return json.loads(Path(__file__).with_name("mos_models.json").read_text(encoding="utf-8"))

def infer(model,dt,row):
    x=features(dt,row)
    v,t,td,cl,w,r,wc,angle,gust,total,press=row
    pred={}
    for k,coef in model.items():
        z=sum(a*b for a,b in zip(x,coef))
        if k in ('ts','wet','dz','bkn'):
            pred[k]=1/(1+math.exp(-max(-30,min(z,30))))
        elif k in ('base','ceiling'):
            pred[k]=min(30000,max(0,math.exp(min(z,11))-100))
        elif k=='vis':
            target=max(0,min(10000,z))
            alpha=min(1,max(0,(v-1000)/7000))
            fitted=(1-alpha)*v+alpha*target
            pred[k]=min(fitted,v+0.8*(5000-v)) if v<5000 else fitted
        elif k=='deg':
            pred[k]=(angle+max(-45,min(45,z)))%360
        elif k=='wind':
            pred[k]=max(0,w+max(-12,min(12,z)))
        elif k in ('t','td'):
            pred[k]=(t if k=='t' else td)+max(-4,min(4,z))
    pred['td']=min(pred['td'],pred['t'])
    pred['rh']=humidity(pred['t'],pred['td'])
    if 'dz' in pred:pred['dz']=min(pred['wet'],pred['dz'])
    if 'ceiling' in pred:pred['ceiling']=max(pred['base'],pred['ceiling'])
    return pred

def hourly_mos(code,dt,h,i):
    model=models().get(station(code))
    if not model:return {}
    return infer(model,dt,[h[k][i] for k in FIELDS])

VIS_SITES = {"VVPK","VVBM","VVVH"}
DEW_SITES = {"VVTS","VVCT","VVDN","VVNB","VVTX","VVVH"}
DIR_SITES = {"VVTS","VVBM","VVCI","VVDN","VVNB","VVPC","VVPK","VVTH","VVTX"}


def applied(code, dt, h, i, units):
    """Kết quả phụ dùng đơn vị gốc °C, km/h, ft, m và xác suất 0–1."""
    code = station(code)
    if code not in models():
        return {}
    if units.get("pressure_msl")!="hPa" or units.get("wind_direction_10m")!="°":
        return {}
    from .quality_control import SPECS, WMO_CODES, valid
    row=[h[k][i] for k in FIELDS]
    for k,v in zip(FIELDS,row,strict=True):
        if k=="pressure_msl":
            lo,hi,allowed=800,1100,("hPa",)
        else:
            lo,hi,allowed=SPECS[k]
        if units.get(k) not in allowed or not valid(v) or not lo<=v<=hi:
            return {}
        if k=="weather_code" and v not in WMO_CODES:
            return {}
        if k in ("wind_speed_10m","wind_gusts_10m") and units[k]=="m/s" and v>500/3.6:
            return {}
    if row[2]>row[1]+.5:
        return {}
    for index in (4,8):
        u=units.get(FIELDS[index])
        if u not in ("km/h","m/s"):return {}
        if u=="m/s":row[index]=round(row[index]*3.6,6)
    p=infer(models()[code],dt,row)
    if code not in DEW_SITES:
        p["td"]=min(p["t"],row[2])
        p["rh"]=humidity(p["t"],p["td"])
    if code not in DIR_SITES or row[4]<3:p["deg"]=row[7]
    return p


def use_mos_visibility(code):
    return station(code) in VIS_SITES

