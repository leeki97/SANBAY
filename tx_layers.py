import numpy as np
import pandas as pd
import json
from pathlib import Path

def sat01(v):return v.clip(0,1)
def additions(d):
    pts,e=json.loads(Path(__file__).with_name('tx_terrain.json').read_text())
    z=np.array(e[1:]).reshape(-1,5)-e[0]
    az=np.arange(0,360,22)
    rise=np.mean(z[:,2:]/[15,25,40],axis=1)
    def slope(bearing):
        return np.interp(bearing,az,rise,period=360)
    # Positive for net rising terrain along the wind path, negative for sheltered lee.
    def exposure(bearing):
        return np.tanh((slope(bearing+180)-slope(bearing))/6)
    def mean(a,n):return a.groupby(d.cycle).transform(lambda s:s.rolling(n).mean())
    ok=(d.surface_pressure>925)&(d.surface_pressure<1100)
    x=pd.DataFrame(index=d.index)
    for l in [925,850]:
        t,r,s,a=[d[f'{k}_{l}hPa'] for k in ['temperature','relative_humidity','wind_speed','wind_direction']]
        ok=ok&t.between(-60,50)&r.between(0,100)&s.between(0,300)&a.between(0,360)
        vapor=r/100*6.112*np.exp(17.67*t/(t+243.5))
        q=.622*vapor/(l-.378*vapor)
        x[f'rh{l}']=r
        x[f'fu{l}']=-q*s/3.6*np.sin(np.radians(a))
        x[f'fv{l}']=-q*s/3.6*np.cos(np.radians(a))
        x[f'up{l}']=exposure(a)*s*q/3.6
    x['inv']=d.temperature_850hPa-d.temperature_925hPa
    x['moist']=sat01((x.rh925-72)/23)
    x['deep']=sat01((x.rh850-65)/30)*x.moist
    # Layer integrated vector flux, trapezoidal pressure integral in kg/(m s).
    for k in ['fu','fv']:
        x[k]=(x[k+'925']+x[k+'850'])*.5*7500/9.80665
    x['lift']=(x.up925+x.up850)*.5*7500/9.80665
    x=x.where(ok)
    x['persist']=mean(x.moist,6)
    x['inflow']=mean(x.lift,3)
    x['cap']=sat01((x.rh925-x.rh850)/30)*sat01(x.inv/2)*x.moist
    x['trap']=sat01((2.5-d.wind/3.6)/2)*sat01((2-(d.t-d.td))/2)*sat01((slope(d.wind_direction_10m)+np.mean(rise))/9)
    x['trace']=sat01((d.low-40)/50)*sat01((4.5-(d.t-d.td))/3)*sat01((1.2-d.rain)/1.2)
    x["valid"]=x.persist.notna() & x.inflow.notna() & x.trap.notna()
    return x

def selective(d):
    a=additions(d)
    def sustain(x):return x.groupby(d.cycle).transform(lambda s:s.rolling(3,min_periods=3).sum())>=2
    wet=(a.rh925>=95)&(a.rh850>=95)&(a.inflow>0)&(d.low>=85)&(d.rain<=.5)
    dz=wet&sustain(wet)&(a.inv>=-2.5)&(d.t-d.td<4.5)
    fg=(a.trap>=.45)&(d.wind<6)&(d.t-d.td<.8)&(d.v<4000)&(a.inv>0)&(a.rh925>=85)
    # Remove marginal predictions only in ventilated, unsaturated air.
    dry=(a.rh925<75)&(a.rh850<75)&(d.wind>=7)&(d.t-d.td>1)&(d.rain==0)
    relax=dry&sustain(dry)&(d.base>=1000)
    ok=d.lead.between(12,72)&d.base.notna()&a.valid
    return (d.base<3000).where(~ok,((d.base<3000)&~relax)|dz|(fg&sustain(fg)))
