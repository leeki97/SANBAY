"""Fetch public METAR, preserve source records and publish V3 comparison products.
Never overwrites site-v1-* baseline or source archives. No schema changes.
"""
from datetime import datetime,timedelta,timezone
from pathlib import Path
import argparse
import json
import os
from collections import defaultdict
import requests

from airports import AIRPORT_DATABASE
from central import configured_store, station_key, decode, TZ
import adaptive_mos as m

SITES={v["code"]:v for v in AIRPORT_DATABASE.values()}
PREFIX="adaptive-v3-"
OBS_PREFIX="adaptive-metar-v3-"
USER_AGENT="SANBAY-Adaptive-MOS/3.0 (airport weather research; github.com/leeki97/SANBAY)"


def read(repo, name, limit=1, extra=None):
    params=dict(name="eq."+name,select="captured,body,formula_version,raw_cycle",order="captured.desc",limit=limit)
    params.update(extra or {})
    return repo.request("GET",params=params).json()


def row_time(value):
    dt=datetime.fromisoformat(value.replace("Z","+00:00"))
    if dt.tzinfo is None: dt=dt.replace(tzinfo=TZ)
    return dt.astimezone(timezone.utc)


def indexed(record):
    rows=decode(record["body"])
    if not isinstance(rows,list):raise ValueError("invalid baseline data")
    return {row_time(row["forecast_time"]):row for row in rows if isinstance(row,dict) and "forecast_time" in row}


def fetch_awc(now):
    # One batched request per run. No Supabase credentials are sent externally.
    params={"ids":",".join(SITES),"format":"json","hours":3}
    urls=("https://aviationweather.gov/api/data/metar","https://aviationweather.gov/api/site/metar")
    for url in urls:
        try:
            response=requests.get(url,params=params,headers={"User-Agent":USER_AGENT,"Accept":"application/json"},timeout=(8,25),allow_redirects=False)
            if response.status_code==404 and url==urls[0]:continue
            if response.status_code==204:return [],"no_reports"
            if response.status_code!=200:return [],"http_"+str(response.status_code)
            data=response.json()
            if not isinstance(data,list):return [],"invalid_response"
            received=datetime.now(timezone.utc)
            return [x for r in data if isinstance(r,dict) and (x:=m.parse_metar(r,SITES,received)) is not None],"ok"
        except (requests.RequestException,ValueError):return [],"unavailable"
    return [],"unavailable"


def read_legacy(metar,code,now):
    data=metar.request("GET",params=dict(code="eq."+code,observed="gte."+(now-timedelta(days=7)).isoformat(),
                                         select="code,observed,visibility_m",order="observed.desc",limit=1000)).json()
    return [o for x in data if (o:=m.legacy_observation(x)) is not None and m.timestamp(o["observed"])<=now]


def full_history(repo,code,reports,now,write):
    records=read(repo,OBS_PREFIX+code,limit=8)
    by_time={}
    for row in records:
        try:
            for o in decode(row["body"]):
                if o.get("code")==code:by_time[o["observed"]]=o
        except (ValueError,KeyError,TypeError):continue
    changed=set()
    for o in reports:
        if o["code"]!=code:continue
        key=o["observed"]
        if key not in by_time:
            by_time[key]=o
            changed.add(m.timestamp(key).date())
        # Do not rewrite first receipt or past forecast history on a repeat.
    if write:
        for day in changed:
            stamp=datetime(day.year,day.month,day.day,tzinfo=timezone.utc)
            per_day=[o for k,o in sorted(by_time.items()) if m.timestamp(k).date()==day]
            repo.publish(OBS_PREFIX+code,per_day,stamp,None,m.VERSION)
    return [o for o in by_time.values() if now-timedelta(days=7)<=m.timestamp(o["observed"])<=now]


def saved_prospective(repo,name,now):
    rows=read(repo,name,limit=400,extra={"captured":"gte."+(now-timedelta(days=7)).isoformat()})
    out=[]
    for row in rows:
        try:
            obj=decode(row["body"])
            if isinstance(obj,dict) and obj.get("version")==m.VERSION:
                # Snapshot issue must match the actual archived publication key.
                if abs((m.timestamp(obj["issued_at"])-m.timestamp(row["captured"])).total_seconds())<1:
                    out.append(obj)
        except (ValueError,KeyError,TypeError):continue
    return out


def station(repo,metar,code,site,full,awc_status,write,issue):
    name=station_key(code,site)
    key=PREFIX+name
    records=read(repo,name)
    obs=[]
    full_records=[]
    try:
        full_records=full_history(repo,code,full,issue,write)
    except Exception as exc:
        print(code,"full METAR archive:",type(exc).__name__,flush=True)
        full_records=[o for o in full if o["code"]==code]
    legacy_status="available"
    try:
        obs=read_legacy(metar,code,issue)
    except Exception as exc:
        legacy_status="unavailable"
        print(code,"legacy METAR unavailable:",type(exc).__name__,flush=True)
    # Preserve both: real receipts are preferred for live forecasts and
    # retrospective legacy reports are available for a labelled replay.
    allobs=obs+full_records
    result=dict(version=m.VERSION,code=code,issued_at=issue.isoformat(),status="no_metar",source_status=awc_status,
                baseline_captured=None,baseline_version=None,observation=None,rows=[],
                verification={"legacy_status":legacy_status,"legacy_reports":len(obs)},active_fields=[])
    if not records:
        result["status"]="no_baseline"
        if write:repo.publish(key,result,issue,None,m.VERSION)
        return result
    latest=records[0]
    baseline_version=latest.get("formula_version")
    captured=m.timestamp(latest["captured"])
    result.update(baseline_captured=captured.isoformat(),baseline_version=baseline_version)
    if captured>issue or issue-captured>timedelta(hours=12):
        result["status"]="stale_baseline"
        if write:repo.publish(key,result,issue,latest.get("raw_cycle"),m.VERSION)
        return result
    baseline=indexed(latest)
    known=m.choose_observation(allobs,code,issue)
    result["observation"]=known
    # Read frozen prior V3 forecasts before writing; this ensures the current
    # forecast and its future verification cannot enter the gate.
    prior=[]
    if allobs:
        try:prior=saved_prospective(repo,key,issue)
        except Exception as exc:print(code,"prospective history unavailable:",type(exc).__name__,flush=True)
    result["verification"]["prospective"]=m.prospective_score(code,prior,allobs,baseline_version)
    # Initial/6-hour refresh: independent, labelled historical replay using
    # exactly the current baseline formula version wherever available.
    prev_replay=next((s.get("verification",{}).get("replay") for s in prior if s.get("verification",{}).get("replay",{}).get("checked_at")),None)
    if allobs and (prev_replay is None or issue-m.timestamp(prev_replay["checked_at"])>=timedelta(hours=6)
                   or (prev_replay.get("legacy_reports",0)==0 and len(obs)>0)):
        try:
            archives=read(repo,name,limit=72,extra={"captured":"gte."+(issue-timedelta(days=7)).isoformat(),"formula_version":"eq."+baseline_version} if baseline_version else {"captured":"gte."+(issue-timedelta(days=7)).isoformat()})
            usable=[(m.timestamp(r["captured"]),indexed(r)) for r in archives if r.get("formula_version")==baseline_version]
            replay=m.replay(code,usable,allobs)
            replay["checked_at"]=issue.isoformat()
            replay["archives"]=len(usable)
            replay["legacy_reports"]=len(obs)
            result["verification"]["replay"]=replay
        except Exception as exc:
            print(code,"replay unavailable:",type(exc).__name__,flush=True)
    elif prev_replay:
        result["verification"]["replay"]=prev_replay
    if known:
        observation,rows=m.make_rows(code,baseline,allobs,issue)
        result.update(observation=observation,rows=rows,status="shadow" if rows else "no_matching_hours")
        score=result["verification"]["prospective"]
        # The only field with a defined prospective promotion gate today is
        # visibility. All new full-METAR fields remain explicitly shadow-only.
        if rows and score.get("eligible") and not known.get("legacy") and known.get("visibility_m") is not None:
            result["active_fields"]=["visibility_m"]
            result["status"]="validated_visibility"
    if write:repo.publish(key,result,issue,latest.get("raw_cycle"),m.VERSION)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify-only",action="store_true",help="Read only, no products or full METAR history written.")
    p.add_argument("--output",type=Path,default=Path("adaptive_report.json"))
    args=p.parse_args()
    repo=configured_store("sanbay_runs")
    metar=configured_store("sanbay_metar")
    full,source=fetch_awc(datetime.now(timezone.utc))
    print("AWC reports:",len(full),"status:",source,flush=True)
    report={"version":m.VERSION,"source":source,"stations":{},"mode":"verify-only" if args.verify_only else "publish"}
    for code,site in SITES.items():
        try:
            item=station(repo,metar,code,site,full,source,not args.verify_only,datetime.now(timezone.utc))
            replay=item["verification"].get("replay") or {}
            report["stations"][code]={"status":item["status"],"has_metar":item["observation"] is not None,
                                      "live_fields":sorted(k for k in m.FIELDS if (item["observation"] or {}).get(k) is not None),
                                      "rows":len(item["rows"]),"active_fields":item["active_fields"],"verification":item["verification"]}
            print(code,item["status"],"n=",replay.get("n",0),"MAE:",replay.get("mae_baseline"),"→",replay.get("mae_candidate"),"active:",item["active_fields"],flush=True)
        except Exception as exc:
            report["stations"][code]={"status":"error","error":type(exc).__name__}
            print(code,"adaptive error:",type(exc).__name__,flush=True)
    args.output.write_text(json.dumps(report,ensure_ascii=False,allow_nan=False,indent=2),encoding="utf-8")
    return 1 if all(x["status"]=="error" for x in report["stations"].values()) else 0

if __name__=="__main__":
    raise SystemExit(main())
