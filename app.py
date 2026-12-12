from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import synoptic
import circulation
from meteo_limit import gate
import logging
import streamlit.components.v1 as components

from airports import AIRPORT_DATABASE, TIMEZONE
from dashboard import archive, build, explain_error, last_snapshot
from history_store import init_history_db, save_forecast_snapshots_once_per_hour
from meteorology import get_3h_cycle_key, get_processed_airport_forecasts

st.set_page_config(page_title="SANBAY · Dự báo sân bay",layout="wide",initial_sidebar_state="collapsed")
st.markdown("""<style>
header[data-testid=stHeader], [data-testid=stToolbar], [data-testid=stStatusWidget]{display:none}
.stMainBlockContainer,.block-container{max-width:none!important;padding:0!important}
[data-testid=stElementContainer]:has(> .stMarkdown){display:none}
[data-testid=stVerticalBlock]{gap:0!important}
iframe[title*="sanbay_panel"]{display:block;height:100vh!important;height:100dvh!important;width:100%!important;border:0}
</style>""",unsafe_allow_html=True)
@st.cache_data(ttl=10800, show_spinner=False)
def regional(lat,lon,cycle):
    return synoptic.fetch(lat,lon)


@st.cache_data(ttl=21600,max_entries=2,show_spinner=False)
def shared_grid(cycle):
    return circulation.fetch_grid()


@st.cache_data(ttl=21600,max_entries=48,show_spinner=False)
def scan(cycle,lat,lon,local_cycle,_profile):
    return circulation.diagnose(shared_grid(cycle),dict(lat=lat,lon=lon),_profile)


panel = components.declare_component("sanbay_panel",path=str(Path(__file__).parent/"panel"))
sites = {v["code"]: dict(v, name=k.removeprefix("Sân bay ").split(" (")[0])
         for k,v in AIRPORT_DATABASE.items()}
now = datetime.now(ZoneInfo(TIMEZONE))
state = st.session_state
doc = Path(__file__).parent/"ui"/"presentation.py"
payload = dict(sites=sites,now=now.isoformat(),docs=doc.is_file())
incoming=state.get("sb_dashboard")
if isinstance(incoming,dict) and incoming.get("code") in sites and incoming.get("id") != state.get("event_id"):
    state.active_site=incoming["code"]
    state.event_id=incoming.get("id")
    if incoming.get("scan"):
        state.scan_enabled=True
    if incoming.get("regional"):
        state.loaded_key=incoming["regional"]
code = state.get("active_site")
scan_key=(code,now.date(),now.hour//6)
if state.pop("scan_enabled",False):
    state.scan_key=scan_key
load_key=str(code)+get_3h_cycle_key(now)
if code in sites:
    site = sites[code]
    payload["code"] = code
    try:
        rows, updated = get_processed_airport_forecasts(site["lat"],site["lon"],code,"kmh",get_3h_cycle_key(now))
        if not rows:
            raise ValueError("Dữ liệu trống")
        saved, observations = {}, {}
        try:
            init_history_db()
            save_forecast_snapshots_once_per_hour(rows, code, "kmh", now)
            saved, observations = archive(code,now)
        except Exception:
            payload["historyError"] = True
        hours, pairs = build(rows,site["lat"],now,saved,observations)
        payload.update(hours=hours,pairs=pairs,updated=updated)
    except Exception as exc:
        logging.exception("Lỗi dữ liệu %s",code)
        payload["error"]=code+" · "+explain_error(exc)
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

if payload.get("hours") and not payload.get("backup") and state.get("loaded_key")!=load_key and state.get("scan_key")!=scan_key:
    payload["regionalKey"]=load_key
elif payload.get("hours") and not payload.get("backup"):
    try:
        payload["regional"] = regional(site["lat"],site["lon"],get_3h_cycle_key(now))
    except Exception as exc:
        payload["regionalError"]=explain_error(exc)
        logging.warning("Thiếu trường IFS %s", code, exc_info=True)
        payload["regional"] = {}

if state.get("scan_key")==scan_key and payload.get("hours") and not payload.get("loadRegional") and not payload.get("backup"):
    try:
        cycle=now.replace(hour=now.hour//6*6,minute=0,second=0,microsecond=0).isoformat()
        payload["circulation"]=scan(cycle,site["lat"],site["lon"],get_3h_cycle_key(now),payload.get("regional",{}))
    except Exception as exc:
        logging.warning("Thiếu lưới hoàn lưu",exc_info=True)
        payload["gridError"]=explain_error(exc)
        state.scan_key=None

payload["pause"]=gate.status()
event = panel(**payload, key="sb_dashboard", default=None)
if event and event.get("id") != state.get("event_id"):
    state.event_id = event.get("id")
    if event.get("regional") and event.get("code")==code:
        state.loaded_key=event["regional"]
        st.rerun()
    elif event.get("scan") and event.get("code")==code:
        state.scan_enabled=True
        st.rerun()
    elif event.get("docs") and doc.is_file():
        from ui.presentation import show_model_presentation_modal
        show_model_presentation_modal()
    elif event.get("code") in sites:
        state.active_site = event["code"]
        st.rerun()
