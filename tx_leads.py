"""VVTX experimental ordinal visibility categories by lead. No observations at runtime."""
import numpy as np
import pandas as pd

WINDOWS=((12,24),(25,48),(49,72))
LIMITS=(500,1000,3000)

def features(d,a,optical):
    local=(d.utc.dt.hour+7)%24
    gap=(d.t-d.td).clip(0,7)
    def avg(v):
        return v.groupby(d.cycle).transform(lambda s:s.rolling(4,min_periods=2).mean())
    x=pd.DataFrame(index=d.index)
    x["sat"]=np.exp(-gap/1.6)
    x["lasting"]=avg(x.sat)
    x["dawn"]=np.cos((local-6)*np.pi/12)
    x["fog"]=x.dawn*x.lasting
    x["wind"]=d.wind.clip(0,25)/15
    x["vis"]=np.log(d.v.clip(100,20000)/3000)
    x["base"]=np.log(d.base.clip(100,12000)/3000)
    x["wet"]=np.log1p(d.rain.clip(0,12))
    x["recent"]=avg(x.wet)
    x["stratus"]=a.trace
    x["trap"]=a.trap
    x["adv"]=a.inflow.clip(-40,40)/40
    x["moist"]=a.persist
    x["inv"]=a.inv.clip(-7,4)/5
    x["deep"]=a.deep
    x["optics"]=np.log(optical.mix.fillna(d.base).clip(100,12000)/3000)
    return x

def classify(d,a,optical,model):
    x=features(d,a,optical)
    out=np.full(len(d),-1,dtype=int)
    for (lo,hi),spec in zip(WINDOWS,model["windows"],strict=True):
        take=d.lead.between(lo,hi)&a.valid&np.isfinite(x).all(axis=1)
        s=x.loc[take,model["features"]].to_numpy()@np.array(spec["weights"])
        out[take.to_numpy()]=np.select([s>c for c in spec["cuts"]],LIMITS,default=0)
    return out
