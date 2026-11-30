#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Entrypoint ứng dụng web dự báo mưa, dông & khí tượng sân bay Việt Nam."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta
from pathlib import Path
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

st.set_page_config(
    page_title="Thời tiết Sân bay Việt Nam",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

inject_app_styles()

# --- CẤU HÌNH ẢNH NỀN MÀN HÌNH CHÀO MỪNG ---
# Có thể dùng URL trực tuyến hoặc đường dẫn file nội bộ (ví dụ: "assets/aviation_bg.jpg")
WELCOME_BG_IMAGE = "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?auto=format&fit=crop&w=1920&q=80"


def _resolve_bg_css(image_source: str) -> str:
    """Hỗ trợ cả link ảnh online lẫn file ảnh lưu cục bộ trong thư mục dự án."""
    img_path = Path(image_source)
    if img_path.is_file():
        mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
        b64 = base64.b64encode(img_path.read_bytes()).decode("utf-8")
        return f"url('data:{mime};base64,{b64}')"
    return f"url('{image_source}')"


def render_welcome_screen() -> None:
    """Hiển thị ảnh nền, lời chào giới thiệu và hộp chọn sân bay ban đầu."""
    airport_list = list(AIRPORT_DATABASE.keys())
    bg_css = _resolve_bg_css(WELCOME_BG_IMAGE)

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-image: linear-gradient(rgba(7, 18, 36, 0.72), rgba(7, 18, 36, 0.82)), {bg_css};
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
        }}
        .welcome-card {{
            background: rgba(15, 23, 42, 0.78);
            backdrop-filter: blur(10px);
            border: 1px solid rgba(148, 163, 184, 0.28);
            border-radius: 18px;
            padding: 2.2rem 2rem 1.6rem 2rem;
            margin-top: 4vh;
            color: #f8fafc;
            box-shadow: 0 20px 45px rgba(0, 0, 0, 0.35);
        }}
        .welcome-badge {{
            display: inline-block;
            background: rgba(56, 189, 248, 0.18);
            color: #7dd3fc;
            border: 1px solid rgba(56, 189, 248, 0.35);
            border-radius: 999px;
            padding: 0.25rem 0.85rem;
            font-size: 0.82rem;
            font-weight: 600;
            margin-bottom: 0.85rem;
        }}
        .welcome-title {{
            font-size: 2rem;
            font-weight: 700;
            line-height: 1.25;
            margin: 0 0 0.75rem 0;
            color: #ffffff;
        }}
        .welcome-desc {{
            font-size: 1.02rem;
            line-height: 1.6;
            color: #cbd5e1;
            margin-bottom: 1.4rem;
        }}
        .welcome-prompt {{
            font-size: 1.08rem;
            font-weight: 600;
            color: #38bdf8;
            margin-bottom: 0.2rem;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )

    _, col_center, _ = st.columns([1, 2.2, 1])
    with col_center:
        st.markdown(
            """
            <div class="welcome-card">
                <div class="welcome-badge">✈️ HỆ THỐNG KHÍ TƯỢNG HÀNG KHÔNG VIỆT NAM • v4.38.0</div>
                <div class="welcome-title">Chào mừng đến với Nền tảng Dự báo Thời tiết Sân bay</div>
                <div class="welcome-desc">
                    Cung cấp bản tin dự báo chi tiết từng giờ về <b>mưa, dông đối lưu, tầm nhìn, trần mây và gió bề mặt</b>
                    phục vụ khai thác bay tại các cảng hàng không trên toàn quốc và ngoài ra kèm theo tài liệu Khí tượng hàng không cho phi công.
                </div>
                <div class="welcome-prompt">🧭 Bạn muốn dự báo cho sân bay nào?</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.write("")
        selected_intro_airport = st.selectbox(
            "Chọn sân bay cần tra cứu",
            options=airport_list,
            index=0,
            key="welcome_airport_picker",
        )

        if st.button("🚀 Xem dự báo ngay", type="primary", use_container_width=True):
            st.session_state["selected_airport"] = selected_intro_airport
            st.session_state["airport_confirmed"] = True
            st.rerun()


# Kiểm tra màn hình chào mừng & chọn sân bay ban đầu
if "airport_confirmed" not in st.session_state:
    st.session_state["airport_confirmed"] = False

if not st.session_state["airport_confirmed"]:
    render_welcome_screen()
    st.stop()

# --- GIAO DIỆN DỰ BÁO CHÍNH SAU KHI ĐÃ CHỌN SÂN BAY ---
now_vn = datetime.now(ZoneInfo(TIMEZONE))
current_cycle = get_3h_cycle_key(now_vn)
next_cycle_dt = datetime.strptime(current_cycle, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TIMEZONE)) + timedelta(hours=3)

col_title, col_action = st.columns([3.5, 1])
with col_title:
    st.title("✈️ Dự báo Mưa, Dông & Khí tượng Sân bay Việt Nam")
    st.caption(f"Phiên bản v4.38.0 (Modular) • Giờ hệ thống: {now_vn.strftime('%H:%M %d/%m/%Y')} (UTC+7)")
with col_action:
    st.write("")
    if st.button("📚 KHÍ TƯỢNG KHÔNG QUÂN", use_container_width=True):
        show_model_presentation_modal()

col_f1, col_f2, col_f3, col_f4 = st.columns([2.4, 1.4, 1.1, 1.2])

airport_options = list(AIRPORT_DATABASE.keys())
if st.session_state.get("selected_airport") not in airport_options:
    st.session_state["selected_airport"] = airport_options[0]

with col_f1:
    selected_airport = st.selectbox(
        "Chọn sân bay / khu vực",
        options=airport_options,
        key="selected_airport",
    )

with col_f2:
    horizon_label = st.selectbox(
        "Khoảng thời gian hiển thị",
        options=list(HORIZON_OPTIONS.keys()),
        index=1,
    )

with col_f3:
    wind_unit_label = st.selectbox(
        "Đơn vị gió",
        options=["km/h", "m/s"],
        index=0,
    )

with col_f4:
    cloud_unit_label = st.selectbox(
        "Độ cao mây",
        options=list(CLOUD_UNIT_OPTIONS.keys()),
        index=0,
    )

cloud_unit = CLOUD_UNIT_OPTIONS[cloud_unit_label]
airport_cfg = AIRPORT_DATABASE[selected_airport]
lat = float(airport_cfg["lat"])
lon = float(airport_cfg["lon"])
airport_code = str(airport_cfg.get("code", "VN"))
api_wind_unit = "kmh" if wind_unit_label == "km/h" else "ms"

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
st.markdown(f'<div class="summary-box">{outlook_md.replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)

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
        "💡 Chọn ngày 24h bên cạnh hoặc kích vào **Ngày trong tuần** trên bảng • "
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
else:
    selected_day_24h = selected_day_choice.replace("24h ngày ", "").strip()
    if st.query_params.get("rp5_day") != selected_day_24h:
        st.query_params["rp5_day"] = selected_day_24h

table_forecasts = filter_forecasts_by_day_24h(filtered_forecasts, selected_day_24h)
active_horizon_label = f"24h ngày {selected_day_24h}" if selected_day_24h else horizon_label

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
    ),
    unsafe_allow_html=True,
)
drag_nonce = f"{airport_code}-{horizon_hours}-{selected_day_24h or 'all'}-{wind_unit_label}-{cloud_unit}-{table_group}"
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
    selected_airport, airport_code, len(table_forecasts) if selected_day_24h else horizon_hours
)

st.write("")
st.download_button(
    label=f"⬇️ Tải dữ liệu CSV ({active_horizon_label})",
    data=df_export.to_csv(index=False).encode("utf-8-sig"),
    file_name=csv_filename,
    mime="text/csv",
)
