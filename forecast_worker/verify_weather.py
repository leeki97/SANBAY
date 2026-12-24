"""Independent paired verification for temperature, wind, rain, cloud ceiling,
and rain/thunder probability. CSV fields: icao, issued_at, valid_at, observed_at;
optional observed_<field>, baseline_<field>, candidate_<field>.
Fields: temp_c, wind_kmh, direction_deg, rain_mm, ceiling_ft, rainy, thunder,
rain_probability, thunder_probability. Probabilities 0..1; binary observations
0/1; use 'CLR' for explicitly observed/predicted no ceiling, not for missing.
Rain totals must correspond to the same preceding hour; heights AGL.
"""
import argparse,csv,json,math
from collections import defaultdict
from verify_visibility import time,div

LIMIT={"temp_c":(-90,65),"wind_kmh":(0,500),"direction_deg":(0,360),"rain_mm":(0,1000),
       "ceiling_ft":(0,100000),"rainy":(0,1),"thunder":(0,1),"rain_probability":(0,1),"thunder_probability":(0,1)}


def value(r,prefix,field):
    s=(r.get(prefix+"_"+field) or "").strip()
    if not s:return None
    if s=="CLR" and field=="ceiling_ft":return s
    x=float(s);lo,hi=LIMIT[field]
    if not math.isfinite(x) or not lo<=x<=hi or (field in ("rainy","thunder") and x not in (0,1)):
        raise ValueError("invalid "+field)
    return x


def errors(rows,angular=False):
    ds=[((p-o+180)%360-180) if angular else p-o for o,p in rows]
    return {"n":len(ds),"MAE":div(sum(map(abs,ds)),len(ds)),"bias":div(sum(ds),len(ds))}


def events(rows,threshold):
    # CLR explicitly means no reportable ceiling, not a fabricated height.
    hit=lambda v:v!="CLR" and v<threshold
    h=sum(hit(o) and hit(p) for o,p in rows);m=sum(hit(o) and not hit(p) for o,p in rows);f=sum(not hit(o) and hit(p) for o,p in rows)
    return {"hits":h,"misses":m,"false_alarms":f,"POD":div(h,h+m),"FAR":div(f,h+f),"CSI":div(h,h+m+f)}


def verify(reader):
    groups=defaultdict(lambda:defaultdict(list));seen=set()
    for r in reader:
        issue,target,obs=map(time,(r["issued_at"],r["valid_at"],r["observed_at"]))
        key=(r["icao"],issue,target)
        if key in seen or not issue<min(target,obs) or abs((obs-target).total_seconds())>1800:
            raise ValueError("invalid or duplicate chronology")
        seen.add(key)
        lead=(target-issue).total_seconds()/3600
        band="0–6h" if lead<=6 else "6–24h" if lead<=24 else "24–72h" if lead<=72 else ">72h"
        for field in ("temp_c","wind_kmh","direction_deg","rain_mm","ceiling_ft","rain_probability","thunder_probability"):
            obsfield={"rain_probability":"rainy","thunder_probability":"thunder"}.get(field,field)
            o,b,c=value(r,"observed",obsfield),value(r,"baseline",field),value(r,"candidate",field)
            if o is not None:
                for group in ("all",r["icao"],band,r["icao"]+"/"+band):
                    groups[group][field].append((o,b,c))
    res={}
    for g,fields in groups.items():
        res[g]={}
        for field,rs in fields.items():
            common=[(o,b,c) for o,b,c in rs if b is not None and c is not None]
            result={"observed_n":len(rs),"baseline_available":sum(b is not None for o,b,c in rs),
                    "candidate_available":sum(c is not None for o,b,c in rs),"common_n":len(common)}
            for name,i in (("baseline",1),("candidate",2)):
                pairs=[(r[0],r[i]) for r in common]
                if field.endswith("_probability"):
                    result[name]={"Brier":div(sum((p-o)**2 for o,p in pairs),len(pairs))}
                elif field=="ceiling_ft":
                    result[name]={"height_errors":errors([(o,p) for o,p in pairs if o!="CLR" and p!="CLR"]),
                                  "thresholds":{str(x):events(pairs,x) for x in (500,1000,3000)}}
                else:
                    result[name]=errors(pairs,angular=field=="direction_deg")
            res[g][field]=result
    return res


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("csv");a=p.parse_args()
    with open(a.csv,newline="",encoding="utf-8-sig") as f:
        print(json.dumps(verify(csv.DictReader(f)),ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
