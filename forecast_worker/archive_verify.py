"""Offline verification of QC2 using archived raw JSON exports and hourly METAR.
No network, no writes to production. Each raw JSON file contains code, captured,
cycle, body (the archive's zlib/base64 JSON). Observations JSON contains code,
observed, visibility_m. Excludes model issues after the target/nowcast issue.
"""
import argparse
import base64
import json
import zlib
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from airports import AIRPORT_DATABASE
from forecast_engine.meteorology import calculate_airport_forecasts, parse_local_dt
from forecast_engine.nowcast_trial import candidate
from verify_visibility import time, compare, number

SITES={a["code"]:a for a in AIRPORT_DATABASE.values()}


def build(files):
    by_target=defaultdict(list)
    seen=set()
    for file in files:
        r=json.loads(file.read_text(encoding="utf-8"))
        code=r["code"]
        issue=time(r["captured"])
        if code not in SITES or time(r["cycle"])>issue or (code,issue) in seen:
            raise ValueError("unknown station, duplicate run or invalid chronology")
        seen.add((code,issue))
        d=json.loads(zlib.decompress(base64.b64decode(r["body"],validate=True)))
        if any(time(v)>issue for v in (d.get("_model_cycles") or {}).values()):
            raise ValueError("model cycle after archived capture")
        rows,_=calculate_airport_forecasts(d,SITES[code]["lat"],code)
        for f in rows:
            target=parse_local_dt(f.forecast_time)
            if target>issue:
                trial=f.mos_values["aviation_v2"]
                by_target[code,target].append((issue,f.visibility_m,trial["visibility_trial_m"]))
    return by_target


def run(files, obs):
    by_target=build(files)
    measurements={}
    for r in obs:
        key=(r["code"],time(r["observed"]))
        if key in measurements:
            raise ValueError("duplicate METAR")
        if key[1].minute or key[1].second or key[1].microsecond:
            continue
        v=number(str(r["visibility_m"])) if r["visibility_m"] is not None else None
        if v is not None:
            measurements[key]=10000 if v==9999 else v

    nwp=[];short={str(h):[] for h in (1,2,3)}
    clamp=lambda v:min(10000,v) if v is not None else None
    for (code,target),actual in measurements.items():
        runs=by_target.get((code,target),[])
        if not runs:
            continue
        issued,base,trial=max(runs,key=lambda r:r[0])
        nwp.append((code,(target-issued).total_seconds()/3600,actual,clamp(base),clamp(trial)))
        for h in (1,2,3):
            issue=target-timedelta(hours=h)
            prior=measurements.get((code,issue))
            eligible=[r for r in runs if r[0]<=issue]
            if prior is None or not eligible:
                continue
            _,base,_=max(eligible,key=lambda r:r[0])
            short[str(h)].append((code,h,actual,clamp(base),candidate(base,prior,h)))
    return {"observation_hours":len(measurements),"nwp":compare(nwp),
            "nowcast":{h:compare(rows) for h,rows in short.items()},
            "limitations":"Station-only raw engine; no shared grid, PBL or site bias store. Exact hourly METAR; not a seasonal independent validation."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw_dir",type=Path);p.add_argument("obs",type=Path)
    a=p.parse_args()
    print(json.dumps(run(sorted(a.raw_dir.glob("raw_*.json")),json.loads(a.obs.read_text())),ensure_ascii=False,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
