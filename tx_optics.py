"""VVTX warm-fog sensitivity experiment. No measured droplet inputs.
All water contents g/m³, extinction km⁻¹, visibility metres. Nd in cm⁻³.
"""
import math
import numpy as np
import pandas as pd

K = -math.log(.05)

def mor(beta):
    return np.clip(1000*K/np.maximum(beta,1e-9),10,50000)

def extinction(lwc,rain,ice=0.,snow=0.):
    # Stoelinga & Warner (1999), as tabulated by Chmielecki & Raftery.
    return 144.7*lwc**.88 + 1.1*rain**.75 + 163.9*ice + 10.4*snow**.78

def optics(lwc,rain,nd=120.):
    cloud=144.7*lwc**.88
    g=K/1.002*(lwc*nd)**.6473 if nd is not None and nd>0 else cloud
    sw=extinction(lwc,rain)
    # Two alternative fog extinctions, never count the same droplets twice.
    return mor(cloud),mor(g),mor(sw),mor(sw+.5*(g-cloud))

def predict(d,a):
    # Hypothetical subgrid cooling in a shallow humid layer. This is NOT
    # a model hydrometeor field. Never use precipitation (mm/h) directly as LWC.
    es=lambda t:6.112*np.exp(17.67*t/(t+243.5))
    spread=(d.t-d.td).clip(lower=0)
    humid=(spread<=1.5)&(d.rain<=.5)&(d.t>1)
    steady=humid.groupby(d.cycle).transform(lambda s:s.rolling(3).sum()>=2)
    sheltered=np.maximum(a.trap,a.cap)
    wet=a.trace*a.persist*(.5+.5*(a.inflow/20).clip(0,1))
    support=np.maximum(sheltered,wet).clip(0,1)
    cool=.35+.9*support
    excess=216.7*(es(d.t-spread)-es(d.t-cool)).clip(lower=0)/(d.t+273.15)
    lwc=(.08*support*excess).where(humid&steady,0.)
    # Hourly mean liquid flux divided by assumed fall speed (m/s).
    speed=np.where(d.wx.isin([51,53,55]),1.,5.)
    rain=d.rain.clip(lower=0)/(3.6*speed)
    k,g,sw,mix=optics(lwc,rain)
    ok=a.valid & d.lead.between(12,72) & (d.t>1) & (d.rain>=0) & (d.td<=d.t+.1)
    # Output is the hydrometeor contribution alone. No invented clear-air
    # visibility or additional extinction applied on top of the IFS product.
    out=pd.DataFrame(dict(k=k,g=g,sw=sw,mix=mix,lwc=lwc),index=d.index)
    out.loc[lwc<=0,["k","g"]]=np.nan
    return out.where(ok & ((lwc>0)|(rain>0)),axis=0)

def score(base,mix):
    # Adjust toward the optical signal on a logarithmic scale.
    return base.clip(lower=10)**.7 * mix.fillna(base).clip(lower=10)**.3

# Rounded down using April–September 2026 only. Labels are upper
# bounds, not a point forecast. 0 means >=3 km.
CUTS=(404.,733.,2675.)
def band(s):
    return np.select([s<x for x in CUTS],[500,1000,3000],default=0)
