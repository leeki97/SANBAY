"""Publish a complete, independent comparison from the latest common model cycle."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from central import configured_store

NAME = "trial-v1-VVTX-12-72"

def publish_trial(products):
    now = datetime.now(timezone.utc)
    previous = products.request("GET", params=dict(name="eq."+NAME, select="raw_cycle,formula_version",
        order="raw_cycle.desc.nullslast",limit=1)).json()
    polls = configured_store("sanbay_poll_log").request("GET",params=dict(
        select="details",order="started.desc",limit=1,
        started="gte."+(now-timedelta(minutes=40)).isoformat())).json()
    if not polls:
        return
    meta = polls[0].get("details") or {}
    cycles = meta.get("cycles") or {}
    if meta.get("retry_at") or not all(cycles.get(k) for k in ("ecmwf_ifs","gfs_global")):
        return
    cycle=min(datetime.fromisoformat(cycles[k]).astimezone(timezone.utc)
              for k in ("ecmwf_ifs","gfs_global"))
    if not now-timedelta(hours=24)<cycle<=now or cycle.hour%6 or cycle.minute or cycle.second:
        return
    if previous:
        saved=datetime.fromisoformat(previous[0]["raw_cycle"])
        if saved>cycle or (saved==cycle and previous[0].get("formula_version")=="tx-lead-v3"):
            return
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from tx_preview import download, frame, UNITS, GFS, compute
    key=cycle.strftime("%Y-%m-%dT%H:%M")
    sources=[]
    for model,units in (("ecmwf_ifs",UNITS),("gfs_global",GFS)):
        data=download(key,model)
        if frame(data,units,key).iloc[1:].isna().any().any():
            raise ValueError("incomplete source")
        sources.append(data)
    params=configured_store("sanbay_calibration").request("GET",params={
        "select":"parameters","id":"eq.vvtx-lead-v3","limit":1}).json()
    if not params or not params[0]["parameters"]:
        raise ValueError("Thiếu cấu hình hạn VVTX")
    rows=compute(key,*sources,model=params[0]["parameters"])
    if len(rows)!=61 or any(r[1]!=i or r[2] is None for i,r in enumerate(rows,12)):
        raise ValueError("incomplete trial")
    data=[[t,i,event,float(v),float(r),float(s),optic] for t,i,event,v,r,s,optic in rows]
    products.publish(NAME,data,cycle,cycle.isoformat(),"tx-lead-v3")
    print("VVTX thử nghiệm",key,"UTC · 61/61",flush=True)
