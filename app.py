from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
import synoptic
import circulation
import logging
import streamlit.components.v1 as components

from airports import AIRPORT_DATABASE, TIMEZONE
from dashboard import archive, build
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
code = state.get("active_site")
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
        payload["error"]="Chưa tải được dữ liệu. Hãy thử lại hoặc chọn sân bay khác."

if payload.get("hours"):
    try:
        payload["regional"] = regional(site["lat"],site["lon"],get_3h_cycle_key(now))
    except Exception:
        logging.warning("Thiếu trường IFS %s", code, exc_info=True)
        payload["regional"] = {}

if state.get("scan_enabled") and payload.get("hours"):
    try:
        cycle=now.replace(hour=now.hour//6*6,minute=0,second=0,microsecond=0).isoformat()
        payload["circulation"]=scan(cycle,site["lat"],site["lon"],get_3h_cycle_key(now),payload.get("regional",{}))
    except Exception:
        logging.warning("Thiếu lưới hoàn lưu",exc_info=True)
        payload["gridError"]=True

event = panel(**payload, key="sb_dashboard", default=None)
if event and event.get("id") != state.get("event_id"):
    state.event_id = event.get("id")
    if event.get("scan") and event.get("code")==code:
        state.scan_enabled=True
        st.rerun()
    elif event.get("docs") and doc.is_file():
        from ui.presentation import show_model_presentation_modal
        show_model_presentation_modal()
    elif event.get("code") in sites:
        state.active_site = event["code"]
        st.rerun()
