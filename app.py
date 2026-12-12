from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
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
        import logging
        logging.exception("Lỗi dữ liệu %s",code)
        payload["error"]="Chưa tải được dữ liệu. Hãy thử lại hoặc chọn sân bay khác."

event = panel(**payload, key="sb_dashboard", default=None)
if event and event.get("id") != state.get("event_id"):
    state.event_id = event.get("id")
    if event.get("docs") and doc.is_file():
        from ui.presentation import show_model_presentation_modal
        show_model_presentation_modal()
    elif event.get("code") in sites:
        state.active_site = event["code"]
        st.rerun()
