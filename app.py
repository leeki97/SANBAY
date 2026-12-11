#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entrypoint ứng dụng web dự báo mưa, dông & khí tượng sân bay Việt Nam."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from airports import (
    AIRPORT_DATABASE,
    CLOUD_UNIT_OPTIONS,
    HORIZON_OPTIONS,
    TABLE_GROUP_OPTIONS,
    TIMEZONE,
)
from history_store import (
    get_seamless_24h_forecasts,
    init_history_db,
    save_forecast_snapshots_once_per_hour,
)
from meteorology import (
    convert_cloud_ft,
    format_cloud_height,
    format_temp_signed,
    generate_synoptic_outlook,
    get_3h_cycle_key,
    get_processed_airport_forecasts,
    parse_local_dt,
    slugify_airport_filename,
    wind_deg_to_dir,
)
from ui.charts_tables import (
    enable_horizontal_drag_scroll,
    filter_forecasts_by_day_24h,
    get_available_days_24h,
    get_selected_day_from_query,
    render_aviation_charts,
    render_rp5_horizontal_table,
)
from ui.presentation import show_model_presentation_modal
from ui.styles import inject_app_styles

st.set_page_config(
    page_title="Thời tiết Sân bay Việt Nam",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_app_styles()


@st.cache_resource
def _ensure_history_db_ready() -> bool:
    init_history_db()
    return True


_ensure_history_db_ready()

now_vn = datetime.now(ZoneInfo(TIMEZONE))
current_cycle = get_3h_cycle_key(now_vn)
next_cycle_dt = (
    datetime.strptime(current_cycle, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TIMEZONE))
    + timedelta(hours=3)
)

airport_list = list(AIRPORT_DATABASE.keys())
if "selected_airport" not in st.session_state or st.session_state["selected_airport"] not in AIRPORT_DATABASE:
    st.session_state["selected_airport"] = airport_list[0]
if "page_section" not in st.session_state:
    st.session_state["page_section"] = "intro"
if "show_past_hours" not in st.session_state:
    st.session_state["show_past_hours"] = False


# ==============================================================================
# PHẦN 1: PHẦN MỞ ĐẦU (GIỚI THIỆU & CHỌN SÂN BAY)
# ==============================================================================
if st.session_state["page_section"] == "intro":
    _, col_center, _ = st.columns([0.6, 2.8, 0.6])
    with col_center:
        st.markdown(
            """
            <div class="hero-card">
                <div class="hero-badge">✈️ HỆ THỐNG KHÍ TƯỢNG HÀNG KHÔNG VIỆT NAM • v4.41.0</div>
                <div class="hero-heading">Chào mừng đến với Nền tảng Dự báo Thời tiết Sân bay</div>
                <p class="hero-subtext">
                    Cung cấp bản tin dự báo chi tiết từng giờ về mưa, dông đối lưu, tầm nhìn,
                    trần mây và gió bề mặt phục vụ khai thác bay tại các cảng hàng không
                    trên toàn quốc.
                </p>
                <div class="hero-prompt">🎯 Bạn muốn dự báo cho sân bay nào?</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        default_idx = airport_list.index(st.session_state["selected_airport"])
        picked_airport = st.selectbox(
            "Chọn sân bay / khu vực",
            options=airport_list,
            index=default_idx,
            label_visibility="collapsed",
            key="intro_airport_select",
        )

        if st.button("Xem dự báo ngay", type="primary", use_container_width=True, key="btn_enter_forecast"):
            st.session_state["selected_airport"] = picked_airport
            st.session_state["page_section"] = "forecast"
            st.rerun()

    st.stop()


# ==============================================================================
# PHẦN 2: PHẦN DỰ BÁO CHỌN SÂN BAY
# ==============================================================================
col_hdr, col_switch, col_doc = st.columns([2.4, 2.0, 1.3])
with col_hdr:
    st.title("✈️ Dự báo Khí tượng Sân bay")
    st.caption(f"Phiên bản v4.41.0 (Modular) • Giờ hệ thống: {now_vn.strftime('%H:%M %d/%m/%Y')} (UTC+7)")
with col_switch:
    current_idx = airport_list.index(st.session_state["selected_airport"])
    switched_airport = st.selectbox(
        "Đổi sân bay dự báo",
        options=airport_list,
        index=current_idx,
        key="forecast_airport_switcher",
    )
    if switched_airport != st.session_state["selected_airport"]:
        st.session_state["selected_airport"] = switched_airport
        st.rerun()
with col_doc:
    st.write("")
    if st.button("📚 KHÍ TƯỢNG KHÔNG QUÂN", use_container_width=True, key="btn_top_doc"):
        show_model_presentation_modal()

selected_airport = st.session_state["selected_airport"]

col_f1, col_f2, col_f3 = st.columns([1.4, 1.1, 1.2])
with col_f1:
    horizon_label = st.selectbox(
        "Khoảng thời gian hiển thị",
        options=list(HORIZON_OPTIONS.keys()),
        index=1,
    )
with col_f2:
    wind_unit_label = st.selectbox(
        "Đơn vị gió",
        options=["m/s", "km/h"],
        index=0,
    )
with col_f3:
    cloud_unit_label = st.selectbox(
        "Độ cao mây",
        options=["Mét (m)", "Feet (ft)"],
        index=0,
    )

cloud_unit = CLOUD_UNIT_OPTIONS.get(cloud_unit_label, "m")
airport_cfg = AIRPORT_DATABASE[selected_airport]
lat = float(airport_cfg["lat"])
lon = float(airport_cfg["lon"])
airport_code = str(airport_cfg.get("code", "VN"))
api_wind_unit = "ms" if wind_unit_label == "m/s" else "kmh"

try:
    with st.spinner(f"Đang tải và xử lý dữ liệu khí tượng cho {selected_airport}..."):
        all_forecasts, fetched_at = get_processed_airport_forecasts(
            lat=lat,
            lon=lon,
            airport_code=airport_code,
            api_wind_unit=api_wind_unit,
            current_cycle=current_cycle,
        )
except Exception as exc:
    st.error(f"Không thể lấy dữ liệu từ Open-Meteo lúc này: {exc}")
    st.stop()

if not all_forecasts:
    st.warning("Không có dữ liệu dự báo hợp lệ.")
    st.stop()

save_forecast_snapshots_once_per_hour(
    forecasts=all_forecasts,
    airport_code=airport_code,
    wind_unit=api_wind_unit,
    captured_at=now_vn,
    record_type="snapshot",
)

st.caption(
    f"🕒 Dữ liệu đồng bộ lúc: **{fetched_at}** • Chu kỳ 3h: `{current_cycle[11:]}` "
    f"(Tự động làm mới sau `{next_cycle_dt.strftime('%H:%M')}`) • *Chân/đỉnh mây là ước lượng mô hình NWP, không thay thế METAR/AWOS*"
)

horizon_hours = HORIZON_OPTIONS[horizon_label]
today_str = now_vn.strftime("%Y-%m-%d")

today_24h_forecasts = get_seamless_24h_forecasts(
    airport_code=airport_code,
    wind_unit=api_wind_unit,
    day_str=today_str,
    now_dt=now_vn,
    live_forecasts=all_forecasts,
)
later_forecasts = [
    fc for fc in all_forecasts if parse_local_dt(fc.forecast_time).strftime("%Y-%m-%d") > today_str
]
combined_forecasts = (today_24h_forecasts + later_forecasts)[:horizon_hours]
filtered_forecasts = combined_forecasts if combined_forecasts else all_forecasts[:horizon_hours]

near_now = [
    fc for fc in filtered_forecasts if parse_local_dt(fc.forecast_time) >= (now_vn - timedelta(hours=1))
]
current_fc = near_now[0] if near_now else filtered_forecasts[0]

wind_fmt = f"{current_fc.wind_speed_10m:.1f}" if wind_unit_label == "m/s" else f"{current_fc.wind_speed_10m:.0f}"
gust_fmt = f"{current_fc.wind_gusts_10m:.1f}" if wind_unit_label == "m/s" else f"{current_fc.wind_gusts_10m:.0f}"

m1, m2, m3, m4, m5, m6 = st.columns(6)
m1.metric(
    "Nhiệt độ",
    format_temp_signed(current_fc.temperature_2m),
    f"Điểm sương {current_fc.dew_point_2m:.1f}°C",
    delta_color="off",
)
m2.metric(
    "Tầm nhìn",
    f"{current_fc.visibility_m / 1000:.1f} km",
    f"Gốc {current_fc.visibility_raw / 1000:.1f} km",
    delta_color="off",
)
m3.metric(
    "Chân mây",
    format_cloud_height(current_fc.estimated_cloud_base_ft, cloud_unit),
    f"Đỉnh {format_cloud_height(current_fc.estimated_cloud_top_ft, cloud_unit)}",
    delta_color="off",
)
m4.metric(
    "Gió 10m",
    f"{wind_deg_to_dir(current_fc.wind_direction_10m)} {wind_fmt} {wind_unit_label}",
    f"Giật {gust_fmt} {wind_unit_label}",
    delta_color="off",
)
m5.metric(
    "PoP Hiệu chỉnh",
    f"{current_fc.pop_calibrated:.0f}%",
    f"Mức: {current_fc.rain_level}",
    delta_color="off",
)
m6.metric(
    "Nguy cơ Dông",
    f"{current_fc.thunder_probability:.0f}%",
    f"CAPE {current_fc.cape:.0f} J/kg",
    delta_color="off",
)

outlook_md = generate_synoptic_outlook(
    filtered_forecasts,
    lat=lat,
    airport_name=selected_airport,
    horizon_label=horizon_label,
)
outlook_html = outlook_md.replace("\r\n", "\n").replace("\n", "<br>")
st.markdown(f'<div class="summary-box">{outlook_html}</div>', unsafe_allow_html=True)

available_days_24h = get_available_days_24h(filtered_forecasts)
query_day = get_selected_day_from_query()
day_options = ["Tất cả ngày"] + [f"24h ngày {d_key}" for d_key, _ in available_days_24h]

default_day_idx = 0
if query_day:
    target_opt = f"24h ngày {query_day}"
    if target_opt in day_options:
        default_day_idx = day_options.index(target_opt)

col_tbl_hdr, col_day_flt, col_tbl_flt = st.columns([2.2, 1.3, 1.3])
with col_tbl_hdr:
    st.subheader("📋 Bảng số liệu chi tiết từng giờ")
    st.caption(
        "💡 Chọn ngày 24h bên cạnh • "
        "Nhấn giữ chuột trái và kéo ngang trực tiếp trên bảng."
    )
with col_day_flt:
    selected_day_choice = st.selectbox(
        "Chế độ xem ngày (24h)",
        options=day_options,
        index=default_day_idx,
        key="rp5_day_24h_select",
    )
with col_tbl_flt:
    table_group = st.selectbox(
        "Nhóm chỉ tiêu hiển thị",
        options=TABLE_GROUP_OPTIONS,
        index=0,
    )

if selected_day_choice == "Tất cả ngày":
    selected_day_24h = None
    if "rp5_day" in st.query_params:
        st.query_params.pop("rp5_day", None)
    table_forecasts = filtered_forecasts
else:
    selected_day_24h = selected_day_choice.replace("24h ngày ", "").strip()
    if st.query_params.get("rp5_day") != selected_day_24h:
        st.query_params["rp5_day"] = selected_day_24h

    try:
        day_part, month_part = [int(x) for x in selected_day_24h.split("/")]
        iso_day_str = f"{now_vn.year:04d}-{month_part:02d}-{day_part:02d}"
        day_seamless = get_seamless_24h_forecasts(
            airport_code=airport_code,
            wind_unit=api_wind_unit,
            day_str=iso_day_str,
            now_dt=now_vn,
            live_forecasts=all_forecasts,
        )
        table_forecasts = day_seamless if day_seamless else filter_forecasts_by_day_24h(filtered_forecasts, selected_day_24h)
    except Exception:
        table_forecasts = filter_forecasts_by_day_24h(filtered_forecasts, selected_day_24h)

active_horizon_label = f"24h ngày {selected_day_24h}" if selected_day_24h else horizon_label

col_past_toggle, _ = st.columns([1.5, 3.5])
with col_past_toggle:
    past_btn_text = "🙈 Ẩn giờ đã qua" if st.session_state["show_past_hours"] else "🕒 Hiện giờ đã qua"
    if st.button(past_btn_text, key="btn_toggle_past_hours"):
        st.session_state["show_past_hours"] = not st.session_state["show_past_hours"]
        st.rerun()

st.markdown(
    '<div class="legend-strip">'
    '<span class="legend-pill" style="background:#fef08a;">Tầm nhìn &lt; 5.0 km</span>'
    '<span class="legend-pill" style="background:#fed7aa;">Tầm nhìn &lt; 1.6 km</span>'
    '<span class="legend-pill" style="background:#fecaca;">Tầm nhìn &lt; 0.8 km / Chân mây &lt; 500 ft / Cb cao</span>'
    '<span class="legend-pill" style="background:#ffedd5;">Gió giật / Đối lưu mạnh</span>'
    '</div>',
    unsafe_allow_html=True,
)

st.markdown(
    render_rp5_horizontal_table(
        table_forecasts,
        wind_unit_text=wind_unit_label,
        cloud_unit=cloud_unit,
        group_filter=table_group,
        selected_day=selected_day_24h,
        reference_now=now_vn,
        show_past_hours=st.session_state["show_past_hours"],
    ),
    unsafe_allow_html=True,
)
drag_nonce = (
    f"{airport_code}-{horizon_hours}-{selected_day_24h or 'all'}-"
    f"{wind_unit_label}-{cloud_unit}-{table_group}-{st.session_state['show_past_hours']}"
)
enable_horizontal_drag_scroll("rp5-container", render_nonce=drag_nonce)

st.subheader(f"📈 Biểu đồ Nhiệt độ, Tầm nhìn & Lượng mưa ({active_horizon_label})")
render_aviation_charts(table_forecasts, airport_name=selected_airport)

df_export = pd.DataFrame([
    {
        "thoi_gian": fc.forecast_time,
        "nhiet_do_c": fc.temperature_2m,
        "diem_suong_c": fc.dew_point_2m,
        "do_am_2m_pct": fc.relative_humidity_2m,
        "do_am_850hpa_pct": fc.relative_humidity_850hPa,
        "pop_hieu_chinh_pct": fc.pop_calibrated,
        "nguy_co_dong_pct": fc.thunder_probability,
        "luong_mua_mm": max(fc.precipitation, fc.rain, fc.showers),
        f"chan_may_{cloud_unit}": convert_cloud_ft(fc.estimated_cloud_base_ft, cloud_unit),
        f"dinh_may_{cloud_unit}": convert_cloud_ft(fc.estimated_cloud_top_ft, cloud_unit),
        "dang_may_goi_y": fc.cloud_type_hint,
        "canh_bao_doi_luu": fc.convection_alert,
        "tam_nhin_hieu_chinh_km": round(fc.visibility_m / 1000.0, 2),
        f"gio_{wind_unit_label}": fc.wind_speed_10m,
        f"gio_giat_{wind_unit_label}": fc.wind_gusts_10m,
    }
    for fc in table_forecasts
])

csv_filename = slugify_airport_filename(
    selected_airport,
    airport_code,
    len(table_forecasts) if selected_day_24h else horizon_hours,
)

st.write("")
st.download_button(
    label=f"⬇️ Tải dữ liệu CSV ({active_horizon_label})",
    data=df_export.to_csv(index=False).encode("utf-8-sig"),
    file_name=csv_filename,
    mime="text/csv",
    use_container_width=True,
)
