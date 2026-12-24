"""Research-only model weighting, never automatically used in production.
Input CSV fields: icao, issued_at, valid_at, observed_at, observed_m, ifs_m,
gfs_m, icon_m. Train on observations strictly before cutoff; test afterwards.
Groups by site, season and lead band; insufficient events => no fitted weights.
"""
import argparse,csv,json
from collections import defaultdict
from verify_visibility import time,number,scores
from forecast_engine.regime_visibility import season,ZONE
from zoneinfo import ZoneInfo

MODELS=("ifs","gfs","icon")


def fit(reader,cutoff):
    groups=defaultdict(list);seen=set()
    for r in reader:
        issued,valid,obs=map(time,(r["issued_at"],r["valid_at"],r["observed_at"]))
        if r["icao"] not in ZONE:raise ValueError("unknown airport")
        key=(r["icao"],issued,valid)
        if key in seen or not issued<min(valid,obs) or abs((obs-valid).total_seconds())>1800:
            raise ValueError("duplicate or invalid chronology")
        seen.add(key)
        if issued<cutoff<=max(valid,obs): # no leakage from a run straddling the cutoff
            continue
        y=number(r["observed_m"])
        if y is None:continue
        y=10000 if y==9999 else y
        lead=(valid-issued).total_seconds()/3600
        band="0–6h" if lead<=6 else "6–24h" if lead<=24 else "24–72h" if lead<=72 else ">72h"
        values={m:number(r.get(m+"_m","")) for m in MODELS}
        groups[(r["icao"],season(r["icao"],valid.astimezone(ZoneInfo("Asia/Bangkok")).month),band)].append((obs,y,values))
    out={}
    for group,rows in groups.items():
        key="/".join(group);train=[r for r in rows if r[0]<cutoff];test=[r for r in rows if r[0]>=cutoff]
        allmodels=[m for m in MODELS if sum(r[2][m] is not None for r in train)>=100]
        if len(allmodels)<2:
            out[key]={"status":"insufficient_models","train_n":len(train),"test_n":len(test)};continue
        train=[r for r in train if all(r[2][m] is not None for m in allmodels)]
        test=[r for r in test if all(r[2][m] is not None for m in allmodels)]
        def sufficient(rs):return len(rs)>=100 and sum(y<3000 for _,y,_ in rs)>=20 and sum(y>=3000 for _,y,_ in rs)>=20
        if not sufficient(train) or not sufficient(test):
            out[key]={"status":"insufficient_events","train_n":len(train),"test_n":len(test)};continue
        skill={m:sum(abs(x[m]-y) for _,y,x in train)/len(train) for m in allmodels}
        w={m:1/max(500,e) for m,e in skill.items()};total=sum(w.values());w={m:v/total for m,v in w.items()}
        # Holdout compare on exactly common samples; no deployment configuration is emitted.
        baseline=scores([(y,x.get("ifs") if "ifs" in allmodels else x[allmodels[0]]) for _,y,x in test])
        trial=scores([(y,sum(w[m]*x[m] for m in allmodels)) for _,y,x in test])
        ok=trial["mae_capped_m"]<=.98*baseline["mae_capped_m"] and all(
            trial["thresholds"][k]["misses"]<=baseline["thresholds"][k]["misses"] and
            trial["thresholds"][k]["false_alarms"]<=baseline["thresholds"][k]["false_alarms"] for k in ("500","1000","3000","5000"))
        out[key]={"status":"review_only" if ok else "holdout_failed","training_n":len(train),"test_n":len(test),
                  "research_weights":w,"baseline":baseline,"candidate":trial}
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("csv");p.add_argument("--cutoff",required=True);a=p.parse_args()
    with open(a.csv,newline="",encoding="utf-8-sig") as f:
        print(json.dumps(fit(csv.DictReader(f),time(a.cutoff)),ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
