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

PLACEHOLDER_AIRPORT = "-- Chọn sân bay để dự báo --"

st.set_page_config(
    page_title="Thời tiết Sân bay Việt Nam",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_app_styles()

now_vn = datetime.now(ZoneInfo(TIMEZONE))
current_cycle = get_3h_cycle_key(now_vn)
next_cycle_dt = datetime.strptime(current_cycle, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TIMEZONE)) + timedelta(hours=3)

# Thanh nút tài liệu nhanh ở góc trên bên phải
_, col_doc_btn = st.columns([4.2, 1.2])
with col_doc_btn:
    if st.button("📚 KHÍ TƯỢNG KHÔNG QUÂN", use_container_width=True):
        show_model_presentation_modal()

# Thẻ lời giới thiệu hệ thống & lời mời chọn sân bay
_, col_hero, _ = st.columns([0.5, 3.0, 0.5])
with col_hero:
    st.markdown(
        """
        <div class="hero-card">
            <div class="hero-badge">✈️ HỆ THỐNG KHÍ TƯỢNG HÀNG KHÔNG VIỆT NAM • v4.41.0</div>
            <div class="hero-heading">Chào mừng đến với Nền tảng Dự báo Thời tiết Sân bay</div>
            <p class="hero-subtext">
                Cung cấp bản tin dự báo chi tiết từng giờ về mưa, dông đối lưu, tầm nhìn,
                trần mây và gió bề mặt phục vụ khai thác bay tại các cảng hàng không
                trên toàn quốc và ngoài ra kèm theo tài liệu Khí tượng hàng không cho phi công.
            </p>
            <div class="hero-prompt">🎯 Bạn muốn dự báo cho sân bay nào?</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    airport_options = [PLACEHOLDER_AIRPORT] + list(AIRPORT_DATABASE.keys())
    selected_airport = st.selectbox(
        "Chọn sân bay / khu vực",
        options=airport_options,
        index=0,
        label_visibility="collapsed",
        key="selected_airport_choice",
    )
    go_clicked = st.button("Xem dự báo ngay", use_container_width=True, key="btn_view_forecast")

if "active_airport" not in st.session_state:
    st.session_state["active_airport"] = None

if selected_airport != PLACEHOLDER_AIRPORT and selected_airport in AIRPORT_DATABASE:
    st.session_state["active_airport"] = selected_airport
elif go_clicked and selected_airport == PLACEHOLDER_AIRPORT:
    st.warning("Vui lòng chọn một sân bay trong danh sách trước khi xem dự báo.")

active_airport = st.session_state.get("active_airport")
if not active_airport or active_airport not in AIRPORT_DATABASE:
    st.stop()

st.markdown("---")
st.title(f"✈️ Dự báo Khí tượng — {active_airport}")
st.caption(f"Phiên bản v4.41.0 (Modular) • Giờ hệ thống: {now_vn.strftime('%H:%M %d/%m/%Y')} (UTC+7)")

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
        options=["km/h", "m/s"],
        index=0,
    )
with col_f3:
    cloud_unit_label = st.selectbox(
        "Độ cao mây",
        options=list(CLOUD_UNIT_OPTIONS.keys()),
        index=0,
    )

cloud_unit = CLOUD_UNIT_OPTIONS[cloud_unit_label]
airport_cfg = AIRPORT_DATABASE[active_airport]
lat = float(airport_cfg["lat"])
lon = float(airport_cfg["lon"])
airport_code = str(airport_cfg.get("code", "VN"))
api_wind_unit = "kmh" if wind_unit_label == "km/h" else "ms"

try:
    with st.spinner(f"Đang tải và xử lý dữ liệu khí tượng cho {active_airport}..."):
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

st.caption(
    f"🕒 Dữ liệu đồng bộ lúc: **{fetched_at}** • Chu kỳ 3h: `{current_cycle[11:]}` "
    f"(Tự động làm mới sau `{next_cycle_dt.strftime('%H:%M')}`) • *Chân/đỉnh mây là ước lượng mô hình NWP, không thay thế METAR/AWOS*"
)

horizon_hours = HORIZON_OPTIONS[horizon_label]
future_forecasts = [
    fc for fc in all_forecasts if parse_local_dt(fc.forecast_time) >= (now_vn - timedelta(hours=1))
]
if not future_forecasts:
    future_forecasts = all_forecasts

filtered_forecasts = future_forecasts[:horizon_hours]
current_fc = filtered_forecasts[0]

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
    "
