from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import shared_ifs
import saved_weather as store
import os
from central import Repository, SourceError, resolve
import logging
import streamlit.components.v1 as components

from airports import AIRPORT_DATABASE, TIMEZONE
from dashboard import merge_history, archive, build, last_snapshot
from history_store import init_history_db, save_forecast_snapshots_once_per_hour


st.set_page_config(page_title="SANBAY · Dự báo sân bay",layout="wide",initial_sidebar_state="collapsed")
st.markdown("""<style>
header[data-testid=stHeader], [data-testid=stToolbar], [data-testid=stStatusWidget]{display:none}
.stMainBlockContainer,.block-container{max-width:none!important;padding:0!important}
[data-testid=stElementContainer]:has(> .stMarkdown style){display:none}
[data-testid=stVerticalBlock]{gap:0!important}
iframe[title*="sanbay_panel"]{display:block;height:100vh!important;height:100dvh!important;width:100%!important;border:0}
</style>""",unsafe_allow_html=True)
panel = components.declare_component("sanbay_panel_adaptive_v3",path=str(Path(__file__).parent/"panel"))
sites = {v["code"]: dict(v, name=k.removeprefix("Sân bay ").split(" (")[0])
         for k,v in AIRPORT_DATABASE.items()}
now = datetime.now(ZoneInfo(TIMEZONE))
state = st.session_state
doc = Path(__file__).parent/"ui"/"presentation.py"
payload = dict(sites=sites,now=now.isoformat(),docs=doc.is_file())
def accept(event):
    if not isinstance(event,dict) or event.get("code") not in sites or event.get("id")==state.get("event_id"):
        return False
    state.active_site=event["code"]
    state.event_id=event["id"]
    state.command=event
    return True


accept(state.get("sb_dashboard"))
command=state.pop("command",{})
code=state.get("active_site")
def label(stamp):
    return stamp.strftime("%H:%M %d/%m/%Y")


def setting(name):
    if os.getenv(name):
        return os.environ[name]
    try:
        return st.secrets[name]
    except (KeyError, FileNotFoundError):
        return ""


@st.cache_data(ttl=300, max_entries=48, show_spinner=False)
def cached_regime_v1(url, name, _key):
    return Repository(url, _key).latest(name)


@st.cache_data(ttl=86400, max_entries=64, show_spinner=False)
def prior_run(url, name, midnight, _key):
    return Repository(url, _key).latest(name, before=midnight)


def fetch(name):
    url = setting("SUPABASE_URL")
    key = setting("SUPABASE_PUBLISHABLE_KEY")
    if not key or key.startswith("sb_secret_"):
        raise SourceError("Cần cấu hình khóa đọc Supabase cho SANBAY.")
    if command.get("newAirport"):
        cached_regime_v1.clear(url, name, key)
    return cached_regime_v1(url, name, key)


if code in sites:
    site = sites[code]
    payload["code"] = code
    try:
        rows,stamp,msg = resolve(store.station_key(code,site), now, fetch)
        try:
            from humid_mist import mist_hours
            payload["mistTrial"] = mist_hours(rows, (rows[0].mos_values or {}).get("model_cycles", {}), now)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
            logging.warning("Thiếu dữ liệu thử nghiệm mù ẩm %s", code)
        updated=stamp.strftime("%H:%M %d/%m")
        cycles=(getattr(rows[0], "mos_values", None) or {}).get("model_cycles", {})
        if isinstance(cycles, dict) and cycles:
            labels=[]
            for source,title in (("ecmwf_ifs","IFS"),("icon_global","ICON"),("gfs_global","GFS")):
                try:
                    run=datetime.fromisoformat(cycles[source].replace("Z","+00:00")).astimezone(now.tzinfo)
                    labels.append(title + run.strftime(" %Hh" if run.date()==stamp.date() else " %Hh %d/%m"))
                except (KeyError, AttributeError, ValueError, TypeError):
                    labels.append(title+" —")
            updated+=" · Phiên "+" / ".join(labels)
        payload["savedAirport"]=True
        payload["adaptiveBaselineCaptured"]=stamp.isoformat()
        if (now-stamp).total_seconds() >= 10800:
            msg += " Bản dự báo đã lưu từ 3 giờ trở lên."
        payload["airportMessage"]=msg.strip()
        saved, observations = {}, {}
        try:
            init_history_db()
            save_forecast_snapshots_once_per_hour(rows,code,"kmh",stamp)
            saved, observations = archive(code,now)
        except Exception:
            payload["historyError"] = True
        snapshots = [(rows, stamp)]
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if stamp >= midnight and not msg.endswith("Đang dùng bản lưu cục bộ."):
            try:
                key = setting("SUPABASE_PUBLISHABLE_KEY")
                if key and not key.startswith("sb_secret_"):
                    prior = prior_run(setting("SUPABASE_URL"), store.station_key(code,site), midnight, key)
                    if prior and prior[1] < midnight:
                        snapshots.append(prior)
            except Exception:
                payload["historyError"] = True
        rows = merge_history(rows, saved, now, snapshots)
        hours, pairs = build(rows,site["lat"],now,saved,observations)
        for row in hours:
            if row["kind"]=="Dự báo":
                row["kind"]="Dự báo đã lưu"
        payload.update(hours=hours,pairs=pairs,updated=updated)
    except Exception as exc:
        logging.exception("Lỗi dữ liệu %s",code)
        reason=str(exc) if isinstance(exc,SourceError) else "Không xử lý được dự báo."
        payload["error"]=code+" · "+reason
        try:
            backup,stamp=last_snapshot(code,now)
            if backup:
                hours,_=build(backup,site["lat"],now,{}, {})
                for row in hours:
                    row["kind"]="Dự báo đã lưu"
                if hours:
                    payload.update(hours=hours,pairs=[],updated=stamp,backup=payload.pop("error"))
        except Exception:
            logging.warning("Không có bản lưu khả dụng",exc_info=True)

@st.cache_data(ttl=120, max_entries=48, show_spinner=False)
def metar_rows(url, code, _key):
    import requests
    if not _key or _key.startswith("sb_secret_"):
        raise SourceError("Thiếu khóa đọc")
    repo = Repository(url, _key)
    response = requests.get(url.rstrip("/") + "/rest/v1/sanbay_metar",
        headers=repo.headers, params={"code": "eq."+code, "order":"observed.desc",
        "select":"code,observed,visibility_m","limit":24}, timeout=(3,5), allow_redirects=False)
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=90,max_entries=48,show_spinner=False)
def adaptive_v3_snapshot(url,name,_key):
    import base64,json,zlib
    if not _key or _key.startswith("sb_secret_"):
        raise SourceError("Thiếu khóa đọc")
    records=Repository(url,_key).request("GET",params=dict(
        name="eq.adaptive-v3-"+name,select="captured,body",order="captured.desc",limit=1)).json()
    if not records:return None
    result=json.loads(zlib.decompress(base64.b64decode(records[0]["body"],validate=True)))
    if not isinstance(result,dict) or result.get("version")!="adaptive-physics-mos-v3.0":
        return None
    return result


if payload.get("hours"):
    # One shared adaptive product, separate from the NWP history. Require the
    # exact parent baseline, correct station, fresh issue and valid targets.
    try:
        v3=adaptive_v3_snapshot(setting("SUPABASE_URL"),store.station_key(code,site),setting("SUPABASE_PUBLISHABLE_KEY"))
        if v3 and v3.get("code")==code and v3.get("baseline_captured") and payload.get("adaptiveBaselineCaptured"):
            issue=datetime.fromisoformat(v3["issued_at"])
            base=datetime.fromisoformat(v3["baseline_captured"])
            original=datetime.fromisoformat(payload["adaptiveBaselineCaptured"])
            if 0 <= (now-issue).total_seconds() <= 5400 and base==original:
                v3=dict(v3)
                v3["local_issue"]=issue.astimezone(now.tzinfo).strftime("%Y-%m-%dT%H:%M")
                observation=v3.get("observation") or {}
                if observation and observation.get("observed"):
                    v3["local_observation"]=datetime.fromisoformat(observation["observed"]).astimezone(now.tzinfo).strftime("%Y-%m-%dT%H:%M")
                v3["rows"]=[dict(r,stamp=datetime.fromisoformat(r["valid_at"]).astimezone(now.tzinfo).strftime("%Y-%m-%dT%H:%M"))
                            for r in v3.get("rows",[]) if issue < datetime.fromisoformat(r["valid_at"]) and datetime.fromisoformat(r["valid_at"])>now]
                payload["adaptiveV3"]=v3
    except Exception:
        logging.warning("Adaptive V3 unavailable %s",code)
    payload["metar"] = []
    try:
        for item in metar_rows(setting("SUPABASE_URL"), code, setting("SUPABASE_PUBLISHABLE_KEY")):
            when_obs = datetime.fromisoformat(item["observed"].replace("Z", "+00:00"))
            metres = item["visibility_m"]
            if (item["code"] == code and when_obs.tzinfo and type(metres) is int
                    and 0 <= metres <= 10000 and 0 <= (now-when_obs).total_seconds() <= 9000):
                payload["metar"].append(dict(s=when_obs.astimezone(now.tzinfo).strftime("%Y-%m-%dT%H:%M"), a=metres))
    except Exception:
        payload["metarError"] = True
        logging.warning("Không đọc được METAR %s", code)

    try:
        frames,when,msg = resolve(store.GRID, now, fetch)
        payload["regional"],payload["circulation"]=shared_ifs.report(frames,site["lat"],site["lon"])
        note="Lưới 25 điểm · "+label(when)+" · UTC+7"
        if (now-when).total_seconds() >= 43200:
            note+=" · Đã từ 12 giờ trở lên."
        payload["gridStamp"]=note+" "+msg
    except Exception as exc:
        payload["regionalError"]=str(exc) if isinstance(exc, SourceError) else "Không xử lý được lưới."
        logging.warning("Thiếu trường IFS %s",code)

event=panel(**payload,key="sb_dashboard",default=None)
if accept(event):
    st.rerun()
if command.get("docs") and doc.is_file():
    from ui.presentation import show_model_presentation_modal
    show_model_presentation_modal()


@st.cache_data(ttl=120,max_entries=2,show_spinner=False)
def read_trial(url,_key):
    import base64,json,zlib
    from datetime import timezone
    rows=Repository(url,_key).request("GET",params=dict(
        name="eq.trial-v1-VVTX-12-72",select="raw_cycle,body",
        order="raw_cycle.desc.nullslast",limit=1)).json()
    if not rows:
        raise SourceError("Chưa có bản thử nghiệm")
    cycle=datetime.fromisoformat(rows[0]["raw_cycle"]).astimezone(timezone.utc)
    data=json.loads(zlib.decompress(base64.b64decode(rows[0]["body"],validate=True)))
    if len(data)!=61 or any(r[1]!=i or not isinstance(r[2],bool) for i,r in enumerate(data,12)):
        raise ValueError("Thiếu giờ")
    return cycle,data

def trial_snapshot():
    try:
        cycle,data=read_trial(setting("SUPABASE_URL"),setting("SUPABASE_PUBLISHABLE_KEY"))
        if data[-1][0] >= now.strftime("%Y-%m-%dT%H:00"):
            return cycle,data
    except Exception:
        logging.warning("VVTX trial unavailable")
    return None,[]

if code!="VVTX" or command.get("docs") or command.get("newAirport"):
    state.tx_open=False
elif command.get("txTrial"):
    state.tx_open=True

if state.get("tx_open") and payload.get("hours"):
    from tx_preview import show
    show(st,now,payload["hours"],trial_snapshot)



