#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WEB APP DỰ BÁO MƯA & DÔNG HỆ THỐNG SÂN BAY VIỆT NAM - HOÀN CHỈNH v4.38.0
(Cache 3h theo mốc :30 + cache tầng xử lý mô hình/hình thế, đổi đơn vị mây ft/m & gió km/h - m/s,
nhận diện hình thế hiện tại & gộp dải ngày biến đổi hình thế theo chuẩn synop,
nhận diện tầng/loại mây khả dĩ & đối lưu Cu/Cb,
tự động nạp các tab thuyết trình từ thư mục docs_Khi_tuong_hang_khong/,
bảng ngang ghim Ngày/Giờ + phân tách ngày + cảnh báo ngưỡng + lọc nhóm thông số + kéo chuột ngang ổn định,
3 biểu đồ tối ưu mobile + đồng bộ hover + đường tham chiếu tầm nhìn, thuật toán chuyển tiếp mượt & đặc thù sân bay)
"""

from __future__ import annotations

import html
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import streamlit.components.v1 as components

# =========================
# 1. DANH SÁCH SÂN BAY & CẤU HÌNH ĐẶC THÙ
# =========================

AIRPORT_DATABASE: Dict[str, Dict[str, Any]] = {
    "Sân bay Thọ Xuân (VVTX)": {"lat": 19.9017, "lon": 105.4678, "code": "VVTX", "terrain": "valley_basin", "fog_bias_km": -0.8, "wind_cap_kmh": 4.0},
    "Sân bay Hòa Lạc (Hà Nội)": {"lat": 21.0167, "lon": 105.5167, "code": "VNHL", "terrain": "valley_basin", "fog_bias_km": -0.7, "wind_cap_kmh": 4.5},
    "Sân bay Nội Bài (VVNB)": {"lat": 21.2212, "lon": 105.8072, "code": "VVNB", "terrain": "delta", "fog_bias_km": -0.4, "wind_cap_kmh": 5.5},
    "Sân bay Tân Sơn Nhất (VVTS)": {"lat": 10.8188, "lon": 106.6519, "code": "VVTS", "terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 6.0},
    "Sân bay Đà Nẵng (VVDN)": {"lat": 16.0439, "lon": 108.1994, "code": "VVDN", "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.0},
    "Sân bay Cát Bi (VVCI)": {"lat": 20.8234, "lon": 106.7219, "code": "VVCI", "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 6.5},
    "Sân bay Phú Bài (VVPB)": {"lat": 16.4014, "lon": 107.7028, "code": "VVPB", "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 5.5},
    "Sân bay Cam Ranh (VVCR)": {"lat": 11.9981, "lon": 109.2194, "code": "VVCR", "terrain": "coastal", "fog_bias_km": 0.2, "wind_cap_kmh": 7.5},
    "Sân bay Cần Thơ (VVCT)": {"lat": 10.0850, "lon": 105.7120, "code": "VVCT", "terrain": "delta", "fog_bias_km": -0.2, "wind_cap_kmh": 5.5},
    "Sân bay Vinh (VVVH)": {"lat": 18.7360, "lon": 105.6710, "code": "VVVH", "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 6.0},
    "Sân bay Phù Cát (VVPC)": {"lat": 13.9542, "lon": 109.0433, "code": "VVPC", "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 6.5},
    "Sân bay Pleiku (VVPL)": {"lat": 14.0020, "lon": 108.0160, "code": "VVPL", "terrain": "highland", "fog_bias_km": -0.5, "wind_cap_kmh": 6.5},
    "Sân bay Buôn Ma Thuột (VVBM)": {"lat": 12.6660, "lon": 108.1210, "code": "VVBM", "terrain": "highland", "fog_bias_km": -0.4, "wind_cap_kmh": 6.0},
    "Sân bay Chu Lai (VVCA)": {"lat": 15.4050, "lon": 108.7060, "code": "VVCA", "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 6.5},
    "Sân bay Đồng Hới (VVDH)": {"lat": 17.5110, "lon": 106.5910, "code": "VVDH", "terrain": "coastal", "fog_bias_km": -0.2, "wind_cap_kmh": 6.0},
    "Sân bay Tuy Hòa (VVTH)": {"lat": 13.0450, "lon": 109.3230, "code": "VVTH", "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.0},
    "Sân bay Gia Lâm (VVGL)": {"lat": 21.0420, "lon": 105.8920, "code": "VVGL", "terrain": "delta", "fog_bias_km": -0.4, "wind_cap_kmh": 5.5},
    "Sân bay Kép (Bắc Giang)": {"lat": 21.3650, "lon": 106.2650, "code": "VVKP", "terrain": "valley_basin", "fog_bias_km": -0.6, "wind_cap_kmh": 4.5},
    "Sân bay Biên Hòa (Đồng Nai)": {"lat": 10.9620, "lon": 106.8630, "code": "VVBH", "terrain": "delta", "fog_bias_km": -0.1, "wind_cap_kmh": 5.5},
    "Sân bay Yên Bái": {"lat": 21.7167, "lon": 104.8833, "code": "VVYB", "terrain": "valley_basin", "fog_bias_km": -0.8, "wind_cap_kmh": 4.0},
    "Sân bay Móng Cái (Quảng Ninh)": {"lat": 21.5200, "lon": 107.9700, "code": "VVMC", "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 6.5},
    "Sân bay Phan Rang (Ninh Thuận)": {"lat": 11.5600, "lon": 108.9800, "code": "VVPR", "terrain": "coastal", "fog_bias_km": 0.2, "wind_cap_kmh": 7.5},
    "Sân bay Phan Thiết (Bình Thuận)": {"lat": 10.9200, "lon": 108.1000, "code": "VVPT", "terrain": "coastal", "fog_bias_km": 0.1, "wind_cap_kmh": 7.0},
}

TIMEZONE = "Asia/Bangkok"
FORECAST_DAYS = 10
REQUEST_TIMEOUT = 60
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
PRESENTATION_DIR = Path(__file__).resolve().parent / "docs_Khi_tuong_hang_khong"

HORIZON_OPTIONS: Dict[str, int] = {
    "48 giờ tới": 48,
    "72 giờ tới": 72,
    "5 ngày tới (120h)": 120,
    "10 ngày tới (240h)": 240,
}

CLOUD_UNIT_OPTIONS: Dict[str, str] = {
    "Feet (ft)": "ft",
    "Mét (m)": "m",
}

TABLE_GROUP_OPTIONS: List[str] = [
    "Tất cả thông số",
    "Mưa & Dông",
    "Mây, Tầm nhìn & Gió",
]

HOURLY_VARIABLES = [
    "temperature_2m",
    "relative_humidity_2m",
    "dew_point_2m",
    "precipitation_probability",
    "precipitation",
    "rain",
    "showers",
    "weather_code",
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "visibility",
    "surface_pressure",
    "cape",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
    "relative_humidity_850hPa",
    "relative_humidity_700hPa",
    "vertical_velocity_700hPa",
]

st.set_page_config(
    page_title="Thời tiết Sân bay Việt Nam",
    page_icon="✈️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# =========================
# CẤU HÌNH PHÔNG CHỮ & GIAO DIỆN (CSS)
# =========================
st.markdown(
"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif !important;
}

.main { background-color: #f8fafc; }

.summary-box {
    background-color: #ffffff;
    border-left: 5px solid #1e3a8a;
    padding: 16px 20px;
    border-radius: 6px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08);
    margin-bottom: 16px;
    font-size: 14.5px;
    line-height: 1.65;
    color: #1e293b;
}

.legend-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
    font-size: 12.5px;
    color: #334155;
}

.legend-pill {
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
}

.rp5-container {
    width: 100%;
    max-height: 580px;
    overflow: auto;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #ffffff;
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
    cursor: grab;
}

.rp5-table {
    border-collapse: separate;
    border-spacing: 0;
    width: max-content;
    font-family: 'Inter', sans-serif;
    font-size: 13px;
    text-align: center;
}

.rp5-table th, .rp5-table td {
    border-right: 1px solid #e2e8f0;
    border-bottom: 1px solid #e2e8f0;
    padding: 6px 10px;
    white-space: nowrap;
}

.day-start-col {
    border-left: 2.5px solid #475569 !important;
}

.sticky-col {
    position: sticky;
    left: 0;
    background-color: #f1f5f9 !important;
    z-index: 3;
    text-align: left !important;
    font-weight: 600;
    color: #1e293b;
    border-right: 2px solid #94a3b8 !important;
}

.sticky-top-day {
    position: sticky;
    top: 0;
    z-index: 4;
    height: 34px;
    box-sizing: border-box;
}

.sticky-col.sticky-top-day {
    z-index: 6 !important;
}

.sticky-top-hour {
    position: sticky;
    top: 34px;
    z-index: 4;
    border-bottom: 2px solid #94a3b8 !important;
}

.sticky-col.sticky-top-hour {
    z-index: 6 !important;
}

.day-header {
    background-color: #1e3a8a;
    color: white;
    font-size: 13px;
    padding: 7px 8px;
}

.hour-cell {
    background-color: #f8fafc;
    font-weight: bold;
    color: #334155;
}

.stButton>button {
    border-radius: 6px;
    font-weight: 600;
}
</style>
""",
    unsafe_allow_html=True,
)

if "logged_in" not in st.session_state:
    st.session_state["logged_in"] = False


def render_login_screen():
    col1, col2, col3 = st.columns([1, 1.2, 1])
    with col2:
        st.markdown("### ✈️ Đăng nhập Hệ thống Khí tượng Sân bay")
        st.caption("Tài khoản: admin | Mật khẩu: 123")
        with st.form("login_form"):
            username = st.text_input("Tên đăng nhập", value="admin")
            password = st.text_input("Mật khẩu", type="password")
            submit = st.form_submit_button("Truy cập hệ thống", width="stretch")
            if submit:
                if username == "admin" and password == "123":
                    st.session_state["logged_in"] = True
                    st.rerun()
                else:
                    st.error("Sai mật khẩu! Mật khẩu hiện tại là: 123")


if not st.session_state["logged_in"]:
    render_login_screen()
    st.stop()


# =========================
# 2. HÀM CHUYỂN ĐỔI AN TOÀN, ĐƠN VỊ & THỜI GIAN
# =========================

def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(value) or value is None or str(value).lower() == "nan":
            return default
        val = float(value)
        return default if (math.isnan(val) or math.isinf(val)) else val
    except (TypeError, ValueError):
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        if pd.isna(value) or value is None or str(value).lower() == "nan":
            return default
        val = float(value)
        return default if (math.isnan(val) or math.isinf(val)) else int(val)
    except (TypeError, ValueError):
        return default


def _extract_series_with_fallback(
    series: List[Any],
    index: int,
    fallback_series: List[Any] | None = None,
    scale: float = 1.0,
    default: float = 0.0,
) -> float:
    """Lấy giá trị an toàn từ chuỗi giờ; nếu thiếu/NaN thì dùng chuỗi dự phòng hoặc giá trị hợp lệ gần nhất."""
    if 0 <= index < len(series):
        raw = series[index]
        if raw is not None and not (isinstance(raw, float) and (math.isnan(raw) or math.isinf(raw))) and str(raw).lower() != "nan":
            try:
                return float(raw)
            except (TypeError, ValueError):
                pass

    if fallback_series and 0 <= index < len(fallback_series):
        fb = fallback_series[index]
        if fb is not None and not (isinstance(fb, float) and (math.isnan(fb) or math.isinf(fb))) and str(fb).lower() != "nan":
            try:
                return round(float(fb) * scale, 1)
            except (TypeError, ValueError):
                pass

    for offset in range(1, len(series)):
        for candidate_idx in (index - offset, index + offset):
            if 0 <= candidate_idx < len(series):
                cand = series[candidate_idx]
                if cand is not None and not (isinstance(cand, float) and (math.isnan(cand) or math.isinf(cand))) and str(cand).lower() != "nan":
                    try:
                        return float(cand)
                    except (TypeError, ValueError):
                        pass

    return default


def parse_local_dt(dt_text: str) -> datetime:
    dt = datetime.fromisoformat(dt_text.replace("Z", ""))
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo(TIMEZONE))
    return dt.astimezone(ZoneInfo(TIMEZONE))


def get_3h_cycle_key(now_dt: datetime) -> str:
    shifted = now_dt - timedelta(minutes=30)
    cycle_hour = (shifted.hour // 3) * 3
    cycle_dt = shifted.replace(hour=cycle_hour, minute=30, second=0, microsecond=0)
    if cycle_dt > now_dt:
        cycle_dt -= timedelta(hours=3)
    return cycle_dt.strftime("%Y-%m-%d %H:%M")


def convert_cloud_ft(cloud_ft: float, cloud_unit: str) -> float:
    if cloud_unit == "m":
        return round(cloud_ft * 0.3048, 0)
    return round(cloud_ft, 0)


def format_cloud_height(cloud_ft: float, cloud_unit: str) -> str:
    val = convert_cloud_ft(cloud_ft, cloud_unit)
    return f"{val:.0f} {cloud_unit}"


def format_temp_signed(val: float) -> str:
    return f"{val:+.1f}°C" if val < 0 else f"{val:.1f}°C"


def slugify_airport_filename(airport_name: str, airport_code: str, horizon_hours: int) -> str:
    cleaned = re.sub(r"\([^)]*\)", "", airport_name).strip().lower()
    cleaned = re.sub(r"[^a-z0-9]+", "_", cleaned).strip("_")
    base = cleaned or airport_code.lower()
    return f"thoitiet_{airport_code.lower()}_{base}_{horizon_hours}h.csv"


# =========================
# 3. HÀM PHÂN TÍCH, NHẬN DIỆN HÌNH THẾ, PHÂN LOẠI MÂY & DỮ LIỆU
# =========================

@dataclass
class HourlyForecast:
    forecast_time: str
    temperature_2m: float
    relative_humidity_2m: float
    dew_point_2m: float
    precipitation_probability_model: float
    precipitation: float
    rain: float
    showers: float
    weather_code: int
    cloud_cover: float
    cloud_cover_low: float
    cloud_cover_mid: float
    cloud_cover_high: float
    visibility_raw: float
    visibility_m: float
    surface_pressure: float
    cape: float
    wind_speed_10m: float
    wind_direction_10m: float
    wind_gusts_10m: float
    relative_humidity_850hPa: float
    relative_humidity_700hPa: float
    vertical_velocity_700hPa: float

    estimated_cloud_base_ft: float = 0.0
    estimated_cloud_top_ft: float = 0.0
    cloud_type_hint: str = ""
    convection_alert: str = "Bình thường"

    moisture_score: float = 0.0
    cloud_score: float = 0.0
    model_rain_score: float = 0.0
    instability_score: float = 0.0
    lifting_score: float = 0.0
    pop_calibrated: float = 0.0
    thunder_probability: float = 0.0
    rain_level: str = ""
    confidence_note: str = ""


def clamp(value: float, minimum: float = 0.0, maximum: float = 100.0) -> float:
    return max(minimum, min(maximum, value))


def sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    z = math.exp(value)
    return z / (1.0 + z)


def normalize(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.0
    return clamp((value - low) / (high - low) * 100.0)


def smooth_weight(value: float, low: float, high: float) -> float:
    if high <= low:
        return 1.0 if value >= high else 0.0
    t = clamp((value - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def dewpoint_spread(temperature: float, dewpoint: float) -> float:
    return max(0.0, temperature - dewpoint)


def wind_deg_to_dir(deg: float) -> str:
    dirs = ["B", "ĐB", "Đ", "ĐN", "N", "TN", "T", "TB"]
    idx = int((deg + 22.5) // 45) % 8
    return dirs[idx]


def classify_cloud_and_convection(fc: HourlyForecast) -> tuple[str, str]:
    """
    Phân loại định hướng tầng/loại mây khả dĩ (theo mốc độ cao quy đổi mét)
    và mức cảnh báo đối lưu (Cu / Cu con / Cb) phục vụ khai thác bay.
    """
    base_m = fc.estimated_cloud_base_ft * 0.3048
    top_m = fc.estimated_cloud_top_ft * 0.3048
    rain_amt = max(fc.precipitation, fc.rain, fc.showers)
    lift = max(0.0, -fc.vertical_velocity_700hPa)

    if fc.weather_code in (95, 96, 99) or (fc.cape >= 900.0 and lift >= 0.15 and top_m >= 8000.0):
        conv_alert = "Nguy cơ Cb cao (dông/giông mạnh, cần vòng tránh)"
    elif fc.cape >= 450.0 and (lift >= 0.08 or rain_amt >= 0.5):
        conv_alert = "Đối lưu mạnh (Cu con / khả năng phát triển Cb)"
    elif fc.cape >= 180.0 and lift >= 0.05:
        conv_alert = "Đối lưu vừa (Cu / Cumed — chú ý dòng thăng giáng)"
    else:
        conv_alert = "Ít đối lưu"

    if fc.cloud_cover < 15.0 and fc.cloud_cover_low < 15.0 and fc.cloud_cover_mid < 15.0:
        cloud_hint = "Ít mây / quang mây"
    elif (fc.weather_code in (95, 96, 99) or fc.cape >= 800.0) and top_m >= 7500.0:
        cloud_hint = "Nghi mây đối lưu sâu / Cb"
    elif base_m < 300.0 and fc.cloud_cover_low >= 50.0:
        if 0.0 < rain_amt < 0.6 and fc.relative_humidity_2m >= 85.0:
            cloud_hint = "Nghi mây St (trần mây thấp / mưa phùn)"
        else:
            cloud_hint = "Nghi mây St / Cufra thấp (ảnh hưởng hạ cánh)"
    elif 300.0 <= base_m <= 750.0 and fc.cloud_cover_low >= 45.0:
        if fc.cape >= 300.0 or lift >= 0.08:
            cloud_hint = "Nghi mây Cu / Cu con (chân thấp)"
        else:
            cloud_hint = "Nghi mây Cu / Cufra (chân thấp)"
    elif 750.0 < base_m <= 2500.0 and fc.cloud_cover_low >= 40.0:
        if rain_amt >= 0.8 and fc.cloud_cover_mid >= 50.0:
            cloud_hint = "Nghi mây Ns / Sc mưa"
        else:
            cloud_hint = "Nghi mây Sc (tầng thấp–trung)"
    elif fc.cloud_cover_mid >= 45.0 and fc.cloud_cover_low < 45.0:
        if rain_amt >= 0.5 or fc.relative_humidity_700hPa >= 75.0:
            cloud_hint = "Nghi mây As / Ns (tầng trung)"
        else:
            cloud_hint = "Nghi mây Ac / As (tầng trung)"
    elif fc.cloud_cover_high >= 45.0 and fc.cloud_cover_low < 35.0 and fc.cloud_cover_mid < 35.0:
        cloud_hint = "Nghi mây cao (Ci / Cs / Cc)"
    else:
        cloud_hint = "Mây hỗn hợp nhiều tầng"

    return cloud_hint, conv_alert


def _climate_zone_by_lat(lat: float) -> str:
    if lat >= 17.5:
        return "north_central"
    if lat >= 12.0:
        return "central_highlands"
    return "south"


def _analyze_day_synoptic(slice_forecasts: List[HourlyForecast], lat: float) -> Dict[str, Any]:
    """Phân tích cấu trúc hình thế trong một lát cắt thời gian (1 ngày hoặc ngắn hạn)."""
    if not slice_forecasts:
        return {
            "main_system": "Trường áp suy yếu, hoàn lưu gió nhẹ",
            "p_avg": 0.0,
            "p_delta": 0.0,
            "ne_ratio": 0.0,
            "cold_surge_wet": 0,
            "e_hits": 0,
            "strong_hits": 0,
            "fog_hits": 0,
            "sw_hits": 0,
            "hot_hits": 0,
            "itcz_active": False,
            "patterns": ["Trường áp suy yếu, hoàn lưu gió nhẹ."],
        }

    months = [parse_local_dt(fc.forecast_time).month for fc in slice_forecasts]
    dominant_month = max(set(months), key=months.count)
    zone = _climate_zone_by_lat(lat)
    n = len(slice_forecasts)

    pressures = [fc.surface_pressure for fc in slice_forecasts if fc.surface_pressure > 0]
    p_avg = (sum(pressures) / len(pressures)) if pressures else 0.0
    p_delta = (pressures[-1] - pressures[0]) if len(pressures) >= 2 else 0.0

    ne_count = sum(1 for fc in slice_forecasts if 330.0 <= fc.wind_direction_10m or fc.wind_direction_10m <= 60.0)
    ne_ratio = ne_count / n

    cold_surge_wet = sum(
        1
        for fc in slice_forecasts
        if (20.0 <= fc.wind_direction_10m <= 115.0)
        and fc.relative_humidity_850hPa >= 78.0
        and (fc.cloud_cover_low >= 60.0 or max(fc.precipitation, fc.rain, fc.showers) >= 0.3)
    )

    sw_hits = sum(
        1
        for fc in slice_forecasts
        if 195.0 <= fc.wind_direction_10m <= 265.0
        and (fc.relative_humidity_850hPa >= 72.0 or max(fc.precipitation, fc.rain, fc.showers) >= 0.2)
    )

    hot_hits = 0
    if zone in ("north_central", "central_highlands"):
        temp_hot_min = 32.5 if zone == "north_central" else 33.0
        rh_hot_max = 70.0 if zone == "north_central" else 68.0
        spread_hot_min = 5.5 if zone == "north_central" else 6.0
        for fc in slice_forecasts:
            dt_fc = parse_local_dt(fc.forecast_time)
            sp_day = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
            is_w_sw = 180.0 <= fc.wind_direction_10m <= 295.0
            if (
                dt_fc.month in (4, 5, 6, 7, 8)
                and 9 <= dt_fc.hour <= 17
                and fc.temperature_2m >= temp_hot_min
                and fc.relative_humidity_2m <= rh_hot_max
                and sp_day >= spread_hot_min
                and max(fc.precipitation, fc.rain, fc.showers) < 0.2
                and (is_w_sw or fc.temperature_2m >= 35.0)
            ):
                hot_hits += 1

    e_hits = sum(
        1
        for fc in slice_forecasts
        if (60.0 <= fc.wind_direction_10m <= 135.0)
        and fc.relative_humidity_850hPa >= 76.0
        and (fc.vertical_velocity_700hPa <= -0.07 or max(fc.precipitation, fc.rain, fc.showers) >= 0.8)
    )

    strong_hits = sum(
        1
        for fc in slice_forecasts
        if max(fc.precipitation, fc.rain, fc.showers) >= 2.5
        and (fc.wind_gusts_10m >= 38.0 or fc.relative_humidity_850hPa >= 85.0)
    )

    itcz_hits = sum(
        1
        for fc in slice_forecasts
        if fc.relative_humidity_850hPa >= 80.0
        and fc.relative_humidity_700hPa >= 70.0
        and fc.vertical_velocity_700hPa <= -0.12
        and (fc.cape >= 400.0 or max(fc.precipitation, fc.rain, fc.showers) >= 1.0)
    )
    itcz_active = itcz_hits >= 2 or (
        dominant_month in (4, 5, 6, 7, 8, 9, 10) and any(fc.cape >= 750.0 for fc in slice_forecasts)
    )

    rh_fog_min = 86.0 if zone in ("north_central", "central_highlands") else 88.0
    spread_fog_max = 1.5 if zone == "north_central" else 1.2
    fog_hits = sum(
        1
        for fc in slice_forecasts
        if fc.relative_humidity_2m >= rh_fog_min
        and dewpoint_spread(fc.temperature_2m, fc.dew_point_2m) <= spread_fog_max
        and (fc.visibility_m / 1000.0) < 6.0
        and (parse_local_dt(fc.forecast_time).hour <= 8 or parse_local_dt(fc.forecast_time).hour >= 21)
    )

    synoptic_found: List[str] = []
    main_system = "Trường áp suy yếu, hoàn lưu gió nhẹ"

    if zone in ("north_central", "central_highlands") and dominant_month in (9, 10, 11, 12, 1, 2, 3, 4):
        ne_min = 0.20 if zone == "north_central" else 0.25
        p_high_min = 1014.0 if zone == "north_central" else 1013.0
        if ne_ratio >= ne_min or (pressures and max(pressures) >= p_high_min):
            if p_delta >= 1.2:
                main_system = "KKL / Áp cao lục địa tăng cường"
                trend_txt = f"nội ngày {p_delta:+.1f} hPa"
            elif p_delta <= -1.2:
                main_system = "KKL / Áp cao lục địa suy yếu dần"
                trend_txt = f"nội ngày {p_delta:+.1f} hPa"
            else:
                main_system = "KKL / Áp cao lục địa duy trì ổn định"
                trend_txt = f"nội ngày {p_delta:+.1f} hPa"

            sub_parts = [f"gió B–ĐB ~{ne_ratio * 100:.0f}%", trend_txt]
            if cold_surge_wet >= 2:
                sub_parts.append(f"lệch Đông ẩm ({cold_surge_wet} mốc mây thấp/mưa rải rác)")
            synoptic_found.append(f"{main_system} ({', '.join(sub_parts)})")
        elif cold_surge_wet >= 2:
            main_system = "KKL lệch Đông / gió ĐB ẩm"
            synoptic_found.append(f"{main_system} ({cold_surge_wet} mốc mây thấp/mưa rải rác)")

    if zone == "south" and dominant_month in (11, 12, 1, 2, 3) and ne_ratio >= 0.25:
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "Gió Đông Bắc mùa khô"
        synoptic_found.append(f"Gió Đông Bắc mùa khô (gió B–ĐB ~{ne_ratio * 100:.0f}%)")

    if dominant_month in (5, 6, 7, 8, 9, 10) and sw_hits >= (2 if zone == "south" else 3):
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "Gió mùa Tây Nam"
        synoptic_found.append(f"Gió mùa Tây Nam ({sw_hits} mốc ẩm/mưa chiều tối)")

    if hot_hits >= 2:
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "Áp thấp nóng phía Tây"
        synoptic_found.append(f"Áp thấp nóng phía Tây ({hot_hits} mốc nắng nóng, khô ban ngày)")

    if e_hits >= 2:
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "Nhiễu động đới gió Đông"
        synoptic_found.append(f"Nhiễu động đới gió Đông ({e_hits} mốc ẩm/nâng/mưa)")

    if strong_hits >= 2:
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "Mưa lớn / nhiễu động mạnh"
        synoptic_found.append(f"Mưa lớn / nhiễu động mạnh ({strong_hits} mốc mưa đáng kể)")

    if itcz_active:
        if main_system == "Trường áp suy yếu, hoàn lưu gió nhẹ":
            main_system = "ITCZ / Đối lưu nhiệt ẩm mạnh"
        synoptic_found.append("ITCZ / Đối lưu nhiệt ẩm mạnh (mưa rào, dông chiều tối)")

    if not synoptic_found:
        synoptic_found.append("Trường áp suy yếu, hoàn lưu gió nhẹ")

    if fog_hits >= 2:
        synoptic_found.append(f"Sương mù / mù ẩm giảm tầm nhìn ({fog_hits} mốc đêm–sáng)")

    return {
        "main_system": main_system,
        "p_avg": p_avg,
        "p_delta": p_delta,
        "ne_ratio": ne_ratio,
        "cold_surge_wet": cold_surge_wet,
        "e_hits": e_hits,
        "strong_hits": strong_hits,
        "fog_hits": fog_hits,
        "sw_hits": sw_hits,
        "hot_hits": hot_hits,
        "itcz_active": itcz_active,
        "patterns": synoptic_found,
    }


def _detect_slice_patterns(slice_forecasts: List[HourlyForecast], lat: float) -> List[str]:
    return _analyze_day_synoptic(slice_forecasts, lat)["patterns"]


def _format_day_span(day_keys: List[str]) -> str:
    if not day_keys:
        return ""
    if len(day_keys) == 1:
        return day_keys[0]
    first_d, first_m = day_keys[0].split("/")
    last_d, last_m = day_keys[-1].split("/")
    if first_m == last_m:
        return f"{first_d}–{last_d}/{first_m}"
    return f"{day_keys[0]} – {day_keys[-1]}"


def _summarize_horizon_transitions(forecasts: List[HourlyForecast], lat: float) -> str:
    days_map: Dict[str, List[HourlyForecast]] = {}
    for fc in forecasts:
        day_key = parse_local_dt(fc.forecast_time).strftime("%d/%m")
        days_map.setdefault(day_key, []).append(fc)

    day_entries = list(days_map.items())[:10]
    if not day_entries:
        return "• <b>Điểm chuyển giao nổi bật:</b> Chưa đủ dữ liệu."

    highlights: List[str] = []
    prev_p_avg: float | None = None
    prev_main: str | None = None

    for day_key, day_fcs in day_entries:
        info = _analyze_day_synoptic(day_fcs, lat)
        p_avg = info["p_avg"]
        curr_main = info["main_system"]

        events: List[str] = []
        if prev_p_avg is not None and p_avg > 0 and prev_p_avg > 0:
            dp = p_avg - prev_p_avg
            if dp >= 1.5:
                events.append(f"tăng áp {dp:+.1f} hPa")
            elif dp <= -1.5:
                events.append(f"giảm áp {dp:+.1f} hPa")

        if prev_main is not None and curr_main != prev_main:
            events.append(f"chuyển sang {curr_main}")

        if info["strong_hits"] >= 2:
            events.append("mưa lớn / nhiễu động mạnh")
        elif info["e_hits"] >= 2:
            events.append("kết hợp nhiễu động đới gió Đông")
        elif info["itcz_active"]:
            events.append("đối lưu / dông chiều tối")

        if events:
            highlights.append(f"<b>{day_key}</b> ({', '.join(events)})")

        prev_p_avg = p_avg if p_avg > 0 else prev_p_avg
        prev_main = curr_main

    if not highlights:
        return "• <b>Điểm chuyển giao nổi bật:</b> Trường khí áp và hình thế duy trì tương đối ổn định qua các ngày."

    return "• <b>Điểm chuyển giao nổi bật:</b> " + "; ".join(highlights[:6]) + "."


def _build_pattern_evolution(forecasts: List[HourlyForecast], lat: float) -> str:
    """Gộp các ngày liên tiếp có cùng hình thế chính thành dải ngày chuẩn synop."""
    days_map: Dict[str, List[HourlyForecast]] = {}
    for fc in forecasts:
        day_key = parse_local_dt(fc.forecast_time).strftime("%d/%m")
        days_map.setdefault(day_key, []).append(fc)

    day_records: List[Dict[str, Any]] = []
    for day_key, day_fcs in list(days_map.items())[:10]:
        info = _analyze_day_synoptic(day_fcs, lat)
        info["day_key"] = day_key
        day_records.append(info)

    if not day_records:
        return "▪ Chưa đủ dữ liệu."

    groups: List[List[Dict[str, Any]]] = []
    for rec in day_records:
        if not groups:
            groups.append([rec])
            continue
        last_rec = groups[-1][-1]
        same_main = rec["main_system"] == last_rec["main_system"]
        same_disturbance = (rec["e_hits"] >= 2) == (last_rec["e_hits"] >= 2)
        same_heavy = (rec["strong_hits"] >= 2) == (last_rec["strong_hits"] >= 2)
        if same_main and same_disturbance and same_heavy:
            groups[-1].append(rec)
        else:
            groups.append([rec])

    group_lines: List[str] = []
    prev_group_p_end: float | None = None
    prev_group_main: str | None = None

    for grp in groups:
        span_label = _format_day_span([r["day_key"] for r in grp])
        main_sys = grp[0]["main_system"]

        p_vals = [r["p_avg"] for r in grp if r["p_avg"] > 0]
        if p_vals:
            p_min, p_max = min(p_vals), max(p_vals)
            if len(grp) == 1 or abs(p_max - p_min) < 0.8:
                p_txt = f" [Áp TB ~{p_vals[-1]:.0f} hPa]"
            else:
                if p_vals[-1] < p_vals[0]:
                    p_txt = f" [Áp TB giảm từ {p_vals[0]:.0f} xuống {p_vals[-1]:.0f} hPa]"
                else:
                    p_txt = f" [Áp TB {p_min:.0f}–{p_max:.0f} hPa]"
        else:
            p_txt = ""

        detail_parts: List[str] = []
        ne_vals = [r["ne_ratio"] * 100.0 for r in grp if r["ne_ratio"] > 0]
        if ne_vals and ("KKL" in main_sys or "Đông Bắc" in main_sys):
            if len(grp) == 1 or abs(max(ne_vals) - min(ne_vals)) < 4.0:
                detail_parts.append(f"gió B–ĐB ~{ne_vals[0]:.0f}%")
            else:
                detail_parts.append(f"gió B–ĐB ~{min(ne_vals):.0f}–{max(ne_vals):.0f}%")

        if len(grp) == 1 and abs(grp[0]["p_delta"]) >= 0.2 and "KKL" in main_sys:
            detail_parts.append(f"nội ngày {grp[0]['p_delta']:+.1f} hPa")
        elif len(grp) > 1 and len(p_vals) >= 2:
            step_dp = (p_vals[-1] - p_vals[0]) / (len(grp) - 1)
            if abs(step_dp) >= 0.8:
                detail_parts.append(f"áp biến đổi {step_dp:+.1f} hPa/ngày")

        extras: List[str] = []
        wet_list = [r["cold_surge_wet"] for r in grp if r["cold_surge_wet"] >= 2]
        if wet_list and "lệch Đông" not in main_sys:
            wet_txt = f"{wet_list[0]}" if len(wet_list) == 1 else f"{min(wet_list)}–{max(wet_list)}"
            extras.append(f"đới gió ĐB ẩm gây mây thấp/mưa rải rác ({wet_txt} mốc)")

        e_list = [r["e_hits"] for r in grp if r["e_hits"] >= 2]
        if e_list and "Nhiễu động" not in main_sys:
            e_txt = f"{e_list[0]}" if len(e_list) == 1 else f"{min(e_list)}–{max(e_list)}"
            extras.append(f"kết hợp nhiễu động đới gió Đông ({e_txt} mốc ẩm/mưa)")

        strong_list = [r["strong_hits"] for r in grp if r["strong_hits"] >= 2]
        if strong_list and "Mưa lớn" not in main_sys:
            s_txt = f"{strong_list[0]}" if len(strong_list) == 1 else f"{min(strong_list)}–{max(strong_list)}"
            extras.append(f"có {s_txt} mốc mưa đáng kể")

        if any(r["itcz_active"] for r in grp) and "ITCZ" not in main_sys:
            extras.append("đối lưu nhiệt ẩm chiều tối")

        fog_list = [r["fog_hits"] for r in grp if r["fog_hits"] >= 2]
        if fog_list:
            f_txt = f"{fog_list[0]}" if len(fog_list) == 1 else f"{min(fog_list)}–{max(fog_list)}"
            extras.append(f"sương mù/mù ẩm đêm–sáng ({f_txt} mốc)")

        change_notes: List[str] = []
        if prev_group_p_end is not None and p_vals:
            dp_phase = p_vals[0] - prev_group_p_end
            if dp_phase >= 1.5:
                change_notes.append(f"so với hôm trước áp tăng {dp_phase:+.1f} hPa")
            elif dp_phase <= -1.5:
                change_notes.append(f"so với hôm trước áp giảm {dp_phase:+.1f} hPa")

        if prev_group_main is not None and main_sys != prev_group_main:
            change_notes.append(f"chuyển từ {prev_group_main} sang {main_sys}")

        head_str = f"<b>{main_sys}</b>" + (f" ({', '.join(detail_parts)})" if detail_parts else "")
        extra_str = f", {', '.join(extras)}" if extras else ""
        change_str = f" — <i>Biến đổi: {', '.join(change_notes)}</i>" if change_notes else ""

        group_lines.append(f"▪ <b>{span_label}{p_txt}:</b> {head_str}{extra_str}.{change_str}")

        if p_vals:
            prev_group_p_end = p_vals[-1]
        prev_group_main = main_sys

    return "\n".join(group_lines)


def _summarize_weather_slice(slice_forecasts: List[HourlyForecast]) -> Dict[str, Any]:
    temps = [fc.temperature_2m for fc in slice_forecasts]
    day_temps = [
        fc.temperature_2m for fc in slice_forecasts if 7 <= parse_local_dt(fc.forecast_time).hour <= 17
    ]
    night_temps = [
        fc.temperature_2m
        for fc in slice_forecasts
        if parse_local_dt(fc.forecast_time).hour < 7 or parse_local_dt(fc.forecast_time).hour >= 18
    ]

    rains = [max(fc.precipitation, fc.rain, fc.showers) for fc in slice_forecasts]
    pops = [fc.pop_calibrated for fc in slice_forecasts]
    thunders = [fc.thunder_probability for fc in slice_forecasts]
    vis_km_list = [fc.visibility_m / 1000.0 for fc in slice_forecasts]

    rainy_slots: List[str] = []
    low_vis_candidates: List[tuple[float, str]] = []
    cloud_hints: List[str] = []
    conv_alerts: List[str] = []

    for fc in slice_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)

        if fc.cloud_type_hint:
            cloud_hints.append(fc.cloud_type_hint)
        if fc.convection_alert and fc.convection_alert != "Ít đối lưu":
            conv_alerts.append(f"{dt.strftime('%d/%m %H:%M')} ({fc.convection_alert})")

        if fc.pop_calibrated >= 45 or rain_val >= 0.5 or fc.thunder_probability >= 35:
            rainy_slots.append(f"{dt.strftime('%d/%m %H:%M')} ({rain_val:.1f}mm, PoP {fc.pop_calibrated:.0f}%)")

        if vis_km < 6.0:
            fog_tag = " - mù/sương" if (spread <= 1.2 and fc.relative_humidity_2m >= 88) else ""
            low_vis_candidates.append((vis_km, f"{dt.strftime('%d/%m %H:%M')} ({vis_km:.1f}km{fog_tag})"))

    low_vis_candidates.sort(key=lambda item: item[0])
    low_vis_slots = [item[1] for item in low_vis_candidates]

    top_clouds: List[str] = []
    for ch in cloud_hints:
        if ch not in top_clouds:
            top_clouds.append(ch)

    return {
        "min_temp": min(temps),
        "max_temp": max(temps),
        "max_day_temp": max(day_temps) if day_temps else max(temps),
        "min_night_temp": min(night_temps) if night_temps else min(temps),
        "amp_temp": max(temps) - min(temps),
        "total_rain": sum(rains),
        "max_rain": max(rains),
        "max_pop": max(pops),
        "max_thunder": max(thunders),
        "rainy_slots": rainy_slots,
        "min_vis_km": min(vis_km_list),
        "avg_vis_km": sum(vis_km_list) / len(vis_km_list),
        "low_vis_slots": low_vis_slots,
        "cloud_hints": top_clouds[:3],
        "conv_alerts": conv_alerts[:3],
    }


def generate_synoptic_outlook(
    forecasts: List[HourlyForecast],
    lat: float,
    airport_name: str,
    horizon_label: str = "10 ngày tới (240h)",
) -> str:
    if not forecasts:
        return "Đang cập nhật dữ liệu xu thế..."

    now_local = parse_local_dt(forecasts[0].forecast_time)
    target_date_str = now_local.strftime("%d/%m")

    current_slice = forecasts[: min(12, len(forecasts))]
    current_patterns = _detect_slice_patterns(current_slice, lat)
    current_lines = "\n".join(f"▪ <b>Hiện tại:</b> {item}" for item in current_patterns)
    transition_summary = _summarize_horizon_transitions(forecasts, lat)
    evolution_lines = _build_pattern_evolution(forecasts, lat)

    sec1_patterns = (
        f"<b>1. Hệ thống hình thế ảnh hưởng tại {html.escape(airport_name)} ({html.escape(horizon_label)}):</b>\n"
        f"• <b>Hình thế hiện tại / ngắn hạn tới:</b>\n"
        f"{current_lines}\n"
        f"{transition_summary}\n"
        f"• <b>Diễn biến &amp; biến đổi hình thế theo giai đoạn trong khung {html.escape(horizon_label)}:</b>\n"
        f"{evolution_lines}"
    )

    today_forecasts = [
        fc for fc in forecasts if parse_local_dt(fc.forecast_time).strftime("%d/%m") == target_date_str
    ]
    if len(today_forecasts) < 4:
        today_forecasts = forecasts[: min(24, len(forecasts))]

    td = _summarize_weather_slice(today_forecasts)

    if td["rainy_slots"]:
        slots_preview = ", ".join(td["rainy_slots"][:4])
        more_slots = f" (+{len(td['rainy_slots']) - 4} mốc)" if len(td["rainy_slots"]) > 4 else ""
        td_rain_line = (
            f"• <b>Mưa:</b> Tổng ~<b>{td['total_rain']:.1f} mm</b> (đỉnh giờ <b>{td['max_rain']:.1f} mm</b>), "
            f"PoP đỉnh <b>{td['max_pop']:.0f}%</b>, dông tối đa <b>{td['max_thunder']:.0f}%</b> — "
            f"mốc đáng chú ý: {slots_preview}{more_slots}."
        )
    else:
        td_rain_line = (
            f"• <b>Mưa:</b> Ít mưa hoặc mưa rào nhẹ rải rác (tổng ~<b>{td['total_rain']:.1f} mm</b>, "
            f"PoP đỉnh <b>{td['max_pop']:.0f}%</b>)."
        )

    td_temp_line = (
        f"• <b>Nhiệt độ:</b> <b>{format_temp_signed(td['min_temp'])}</b> đến <b>{format_temp_signed(td['max_temp'])}</b> "
        f"(ngày cao nhất ~<b>{format_temp_signed(td['max_day_temp'])}</b>, đêm/sáng thấp nhất ~<b>{format_temp_signed(td['min_night_temp'])}</b>, "
        f"biên độ <b>{td['amp_temp']:.1f}°C</b>)."
    )

    if td["low_vis_slots"]:
        vis_preview = ", ".join(td["low_vis_slots"][:4])
        more_vis = f" (+{len(td['low_vis_slots']) - 4} mốc)" if len(td["low_vis_slots"]) > 4 else ""
        td_vis_line = (
            f"• <b>Tầm nhìn:</b> Trung bình ~<b>{td['avg_vis_km']:.1f} km</b>, thấp nhất ~<b>{td['min_vis_km']:.1f} km</b> — "
            f"giờ thấp nhất: {vis_preview}{more_vis}."
        )
    else:
        td_vis_line = (
            f"• <b>Tầm nhìn:</b> Khá tốt, trung bình ~<b>{td['avg_vis_km']:.1f} km</b>, thấp nhất ~<b>{td['min_vis_km']:.1f} km</b>."
        )

    cloud_txt = ", ".join(td["cloud_hints"]) if td["cloud_hints"] else "Mây hỗn hợp"
    conv_txt = "; ".join(td["conv_alerts"]) if td["conv_alerts"] else "Ít đối lưu đáng kể"
    td_cloud_line = f"• <b>Mây &amp; Đối lưu:</b> {cloud_txt} — <i>Đối lưu: {conv_txt}</i>."

    sec2_today = (
        f"<b>2. Thời tiết trong ngày ({target_date_str}):</b>\n"
        f"{td_rain_line}\n"
        f"{td_temp_line}\n"
        f"{td_vis_line}\n"
        f"{td_cloud_line}"
    )

    daily_summary: Dict[str, Dict[str, Any]] = {}
    rainy_days: List[str] = []
    rain_day_notes: List[str] = []
    low_vis_day_notes: List[str] = []

    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_str = dt.strftime("%d/%m")
        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)

        b = daily_summary.setdefault(
            day_str,
            {
                "pops": [],
                "thunders": [],
                "rains": [],
                "rain_hours": [],
                "min_vis_km": 999.0,
                "low_vis_items": [],
            },
        )
        b["pops"].append(fc.pop_calibrated)
        b["thunders"].append(fc.thunder_probability)
        b["rains"].append(rain_val)
        b["min_vis_km"] = min(b["min_vis_km"], vis_km)

        if fc.pop_calibrated >= 45 or rain_val >= 0.5 or fc.thunder_probability >= 35:
            b["rain_hours"].append(f"{dt.strftime('%H:%M')} ({rain_val:.1f}mm)")

        if vis_km < 6.0:
            fog_tag = " - mù/sương" if (spread <= 1.2 and fc.relative_humidity_2m >= 88) else ""
            b["low_vis_items"].append((vis_km, f"{dt.strftime('%H:%M')} ({vis_km:.1f}km{fog_tag})"))

    for day_str, m in daily_summary.items():
        day_total_rain = sum(m["rains"])
        day_max_pop = max(m["pops"])
        day_max_thunder = max(m["thunders"])
        if day_max_pop >= 50 or day_total_rain >= 2.0 or day_max_thunder >= 35:
            rainy_days.append(day_str)
            hrs_txt = f" — giờ đáng chú ý: {', '.join(m['rain_hours'][:3])}" if m["rain_hours"] else ""
            rain_day_notes.append(
                f"▪ <b>{day_str}:</b> mưa ~{day_total_rain:.1f}mm, PoP đỉnh {day_max_pop:.0f}%{hrs_txt}"
            )

        if m["low_vis_items"]:
            m["low_vis_items"].sort(key=lambda item: item[0])
            top_low_vis = ", ".join(item[1] for item in m["low_vis_items"][:3])
            low_vis_day_notes.append(
                f"▪ <b>{day_str}:</b> đáy ~{m['min_vis_km']:.1f}km ({top_low_vis})"
            )

    hor_d = _summarize_weather_slice(forecasts)

    if rainy_days:
        d10_rain_line = (
            f"• <b>Mưa:</b> Đáng chú ý các ngày <b>{', '.join(rainy_days)}</b> "
            f"(PoP đỉnh <b>{hor_d['max_pop']:.0f}%</b>, dông tối đa <b>{hor_d['max_thunder']:.0f}%</b>):\n"
            + "\n".join(rain_day_notes[:5])
        )
    else:
        d10_rain_line = (
            f"• <b>Mưa:</b> Ít mưa diện rộng hoặc mưa rải rác/nhỏ cục bộ "
            f"(PoP đỉnh <b>{hor_d['max_pop']:.0f}%</b>, dông tối đa <b>{hor_d['max_thunder']:.0f}%</b>)."
        )

    d10_temp_line = (
        f"• <b>Nhiệt độ:</b> <b>{format_temp_signed(hor_d['min_temp'])} – {format_temp_signed(hor_d['max_temp'])}</b> "
        f"(ngày cao nhất ~<b>{format_temp_signed(hor_d['max_day_temp'])}</b>, đêm/sáng thấp nhất ~<b>{format_temp_signed(hor_d['min_night_temp'])}</b>, "
        f"biên độ lớn nhất <b>{hor_d['amp_temp']:.1f}°C</b>)."
    )

    if low_vis_day_notes:
        d10_vis_line = (
            f"• <b>Tầm nhìn:</b> Trung bình ~<b>{hor_d['avg_vis_km']:.1f} km</b>, thấp nhất ~<b>{hor_d['min_vis_km']:.1f} km</b> — "
            f"các ngày giảm tầm nhìn:\n" + "\n".join(low_vis_day_notes[:5])
        )
    else:
        d10_vis_line = (
            f"• <b>Tầm nhìn:</b> Khá tốt trong khung dự báo (trung bình ~<b>{hor_d['avg_vis_km']:.1f} km</b>, "
            f"thấp nhất ~<b>{hor_d['min_vis_km']:.1f} km</b>)."
        )

    sec3_horizon = (
        f"<b>3. Xu hướng thời tiết trong {html.escape(horizon_label)}:</b>\n"
        f"{d10_rain_line}\n"
        f"{d10_temp_line}\n"
        f"{d10_vis_line}"
    )

    return "\n\n".join([sec1_patterns, sec2_today, sec3_horizon])


@st.cache_data(ttl=10800, show_spinner=False)
def fetch_open_meteo(lat: float, lon: float, wind_unit: str = "kmh", cycle_key: str = "") -> Dict[str, Any]:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(HOURLY_VARIABLES),
        "timezone": TIMEZONE,
        "forecast_days": FORECAST_DAYS,
        "wind_speed_unit": wind_unit,
        "precipitation_unit": "mm",
    }
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = requests.get(OPEN_METEO_URL, params=params, timeout=REQUEST_TIMEOUT)
            response.raise_for_status()
            payload = response.json()
            payload["_fetched_at"] = datetime.now(ZoneInfo(TIMEZONE)).strftime("%H:%M %d/%m/%Y")
            return payload
        except requests.exceptions.RequestException as e:
            if attempt == max_retries - 1:
                raise e
            time.sleep(2 * (attempt + 1))
    return {}


def parse_forecasts(data: Dict[str, Any]) -> List[HourlyForecast]:
    hourly = data["hourly"]
    times = hourly["time"]
    n_len = len(times)
    forecasts: List[HourlyForecast] = []

    rh2_series = hourly.get("relative_humidity_2m", [75.0] * n_len)
    rh850_series = hourly.get("relative_humidity_850hPa", [])
    rh700_series = hourly.get("relative_humidity_700hPa", [])
    w700_series = hourly.get("vertical_velocity_700hPa", [])
    temp_series = hourly.get("temperature_2m", [25.0] * n_len)
    dew_series = hourly.get("dew_point_2m", [20.0] * n_len)
    cloud_total_series = hourly.get("cloud_cover", [0.0] * n_len)
    cloud_low_series = hourly.get("cloud_cover_low", [0.0] * n_len)
    cape_series = hourly.get("cape", [0.0] * n_len)
    wcode_series = hourly.get("weather_code", [0] * n_len)
    vis_series = hourly.get("visibility", [10000.0] * n_len)

    for i, forecast_time in enumerate(times):
        vis_val = _extract_series_with_fallback(vis_series, i, default=10000.0)
        temp_val = _extract_series_with_fallback(temp_series, i, default=25.0)
        dew_val = _extract_series_with_fallback(dew_series, i, default=min(temp_val - 2.0, 20.0))
        rh2_val = clamp(_extract_series_with_fallback(rh2_series, i, default=75.0))
        rh850_val = clamp(_extract_series_with_fallback(rh850_series, i, fallback_series=rh2_series, scale=0.88, default=rh2_val * 0.88))
        rh700_val = clamp(_extract_series_with_fallback(rh700_series, i, fallback_series=rh2_series, scale=0.72, default=rh2_val * 0.72))
        w700_val = _extract_series_with_fallback(w700_series, i, default=0.0)

        cloud_total = clamp(_extract_series_with_fallback(cloud_total_series, i, default=0.0))
        cloud_low = clamp(_extract_series_with_fallback(cloud_low_series, i, default=0.0))
        cape_val = max(0.0, _extract_series_with_fallback(cape_series, i, default=0.0))
        w_code = safe_int(wcode_series[i] if i < len(wcode_series) else 0)

        spread = max(0.1, temp_val - dew_val)
        espy_ft = (spread / 2.5) * 1000.0
        low_cloud_factor = 1.0 - 0.25 * smooth_weight(cloud_low, 40.0, 95.0)
        lift_factor = 1.0 - 0.15 * smooth_weight(-w700_val, 0.05, 0.40)
        cloud_base_ft = round(clamp(espy_ft * low_cloud_factor * lift_factor, 200.0, 25000.0), 0)

        convective_boost = 1.0 + 0.35 * (1.0 if w_code in (95, 96, 99) else 0.0)
        thickness = (1800.0 + cloud_total * 24.0 + min(cape_val, 1500.0) * 0.65) * convective_boost
        cloud_top_ft = round(cloud_base_ft + max(1500.0, thickness), 0)

        forecasts.append(
            HourlyForecast(
                forecast_time=str(forecast_time),
                temperature_2m=temp_val,
                relative_humidity_2m=rh2_val,
                dew_point_2m=dew_val,
                precipitation_probability_model=clamp(_extract_series_with_fallback(hourly.get("precipitation_probability", [0.0] * n_len), i, default=0.0)),
                precipitation=max(0.0, _extract_series_with_fallback(hourly.get("precipitation", [0.0] * n_len), i, default=0.0)),
                rain=max(0.0, _extract_series_with_fallback(hourly.get("rain", [0.0] * n_len), i, default=0.0)),
                showers=max(0.0, _extract_series_with_fallback(hourly.get("showers", [0.0] * n_len), i, default=0.0)),
                weather_code=w_code,
                cloud_cover=cloud_total,
                cloud_cover_low=cloud_low,
                cloud_cover_mid=clamp(_extract_series_with_fallback(hourly.get("cloud_cover_mid", [0.0] * n_len), i, default=0.0)),
                cloud_cover_high=clamp(_extract_series_with_fallback(hourly.get("cloud_cover_high", [0.0] * n_len), i, default=0.0)),
                visibility_raw=vis_val,
                visibility_m=vis_val,
                surface_pressure=_extract_series_with_fallback(hourly.get("surface_pressure", [1013.0] * n_len), i, default=1013.0),
                cape=cape_val,
                wind_speed_10m=max(0.0, _extract_series_with_fallback(hourly.get("wind_speed_10m", [0.0] * n_len), i, default=0.0)),
                wind_direction_10m=_extract_series_with_fallback(hourly.get("wind_direction_10m", [0.0] * n_len), i, default=0.0) % 360.0,
                wind_gusts_10m=max(0.0, _extract_series_with_fallback(hourly.get("wind_gusts_10m", [0.0] * n_len), i, default=0.0)),
                relative_humidity_850hPa=rh850_val,
                relative_humidity_700hPa=rh700_val,
                vertical_velocity_700hPa=w700_val,
                estimated_cloud_base_ft=cloud_base_ft,
                estimated_cloud_top_ft=cloud_top_ft,
            )
        )
    return forecasts


def calibrate_visibility_and_wind(
    fc: HourlyForecast, airport_cfg: Dict[str, Any], wind_unit: str = "kmh"
) -> None:
    dt = parse_local_dt(fc.forecast_time)
    hour = dt.hour
    month = dt.month
    terrain = airport_cfg.get("terrain", "delta")
    fog_bias_m = float(airport_cfg.get("fog_bias_km", 0.0)) * 1000.0
    wind_cap_kmh = float(airport_cfg.get("wind_cap_kmh", 5.5))

    is_nom_season = terrain in ("valley_basin", "delta") and (2 <= month <= 4)
    is_dry_season = month in (11, 12, 1)

    evening_in = (1.0 - smooth_weight(hour, 19.0, 22.0)) if hour >= 19 else 0.0
    morning_out = (1.0 - smooth_weight(hour, 5.0, 8.0)) if hour <= 8 else 0.0
    night_w = max(evening_in, morning_out)
    rh_w = smooth_weight(fc.relative_humidity_2m, 80.0, 95.0)
    calm_w = night_w * rh_w * (1.2 if is_nom_season else 1.0)
    if calm_w > 0.05:
        cap_val = wind_cap_kmh if wind_unit == "kmh" else (wind_cap_kmh / 3.6)
        blend_factor = min(calm_w, 0.85)
        blended_cap = fc.wind_speed_10m * (1.0 - blend_factor) + min(fc.wind_speed_10m, cap_val) * blend_factor
        fc.wind_speed_10m = round(blended_cap, 2)

    vis = fc.visibility_raw
    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    rain_amount = max(fc.precipitation, fc.rain, fc.showers)

    day_w = smooth_weight(hour, 6.0, 9.0) * (1.0 - smooth_weight(hour, 16.5, 19.0))
    dry_w = 1.0 - smooth_weight(fc.relative_humidity_2m, 80.0, 90.0)
    rain_suppression = 1.0 - smooth_weight(rain_amount, 0.2, 1.0)
    day_clear_w = day_w * dry_w * rain_suppression

    if day_clear_w > 0.05:
        min_clear_vis = 12000.0 if is_dry_season else 10000.0
        target_vis = max(vis, min_clear_vis)
        vis = vis * (1.0 - day_clear_w) + target_vis * day_clear_w

    if rain_amount < 0.3:
        fog_risk_w = (1.0 - smooth_weight(spread, 0.6, 2.2)) * smooth_weight(fc.relative_humidity_2m, 82.0, 96.0)
        if terrain == "valley_basin":
            fog_risk_w *= 1.25 if is_nom_season else 1.10
        elif terrain == "highland":
            fog_risk_w *= 1.15
        fog_risk_w = clamp(fog_risk_w, 0.0, 1.0)

        if fog_risk_w > 0.05:
            fog_target = max(800.0, min(vis, 4500.0) + fog_bias_m)
            vis = vis * (1.0 - fog_risk_w) + fog_target * fog_risk_w
        else:
            clear_boost_w = smooth_weight(spread, 2.5, 7.0) * dry_w
            boost_m = (4200.0 if is_dry_season else 2800.0) if terrain in ("valley_basin", "delta") else 1800.0
            vis += boost_m * clear_boost_w

    fc.visibility_m = clamp(vis, 200.0, 35000.0)


def process_forecast_models(
    forecasts: List[HourlyForecast],
    wind_unit: str = "kmh",
    airport_cfg: Dict[str, Any] | None = None,
) -> List[HourlyForecast]:
    cfg = airport_cfg or {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 5.5}
    terrain = cfg.get("terrain", "delta")

    for fc in forecasts:
        calibrate_visibility_and_wind(fc, cfg, wind_unit)

        rain_raw = max(fc.precipitation, fc.rain, fc.showers)
        trace_keep = smooth_weight(fc.relative_humidity_2m, 75.0, 90.0)
        if rain_raw < 0.35:
            scale = trace_keep if rain_raw >= 0.1 else 0.0
            fc.precipitation = round(fc.precipitation * scale, 2)
            fc.rain = round(fc.rain * scale, 2)
            fc.showers = round(fc.showers * scale, 2)

        dt = parse_local_dt(fc.forecast_time)
        month = dt.month
        hour = dt.hour

        seasonal_pop_boost = 1.15 if (5 <= month <= 10) else (0.85 if (11 <= month or month <= 1) else 1.0)
        if terrain == "highland" and 4 <= month <= 10:
            seasonal_pop_boost *= 1.08

        spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
        moisture = (
            0.30 * fc.relative_humidity_2m
            + 0.45 * fc.relative_humidity_850hPa
            + 0.25 * fc.relative_humidity_700hPa
        )
        spread_wet_bonus = (10.0 if (2 <= month <= 4) else 8.0) * (1.0 - smooth_weight(spread, 1.0, 3.0))
        spread_dry_penalty = 10.0 * smooth_weight(spread, 6.5, 11.0)
        moisture = moisture + spread_wet_bonus - spread_dry_penalty

        wind_kmh = fc.wind_speed_10m if wind_unit == "kmh" else fc.wind_speed_10m * 3.6
        if 30 <= fc.wind_direction_10m <= 130 and wind_kmh >= 5:
            moisture += 5.0 * smooth_weight(wind_kmh, 5.0, 18.0)
        elif 200 <= fc.wind_direction_10m <= 260 and spread > 3.5:
            moisture -= 8.0 * smooth_weight(spread, 3.5, 8.0)

        fc.moisture_score = clamp(moisture)

        fc.cloud_score = clamp(
            0.50 * fc.cloud_cover_low + 0.35 * fc.cloud_cover_mid + 0.15 * fc.cloud_cover_high
        )

        rain_amount = max(fc.precipitation, fc.rain, fc.showers)
        amount_score = clamp(100.0 * (1.0 - math.exp(-rain_amount / 2.0)))
        model_pop = fc.precipitation_probability_model * seasonal_pop_boost
        fc.model_rain_score = clamp(0.65 * model_pop + 0.35 * amount_score)

        cape_score = normalize(fc.cape, 100.0, 2200.0)
        daytime_factor = 1.10 if 11 <= hour <= 18 else (0.80 if hour <= 6 or hour >= 21 else 1.0)
        seasonal_factor = (
            1.20 if month in (5, 6, 7, 8, 9) else (0.60 if month in (11, 12, 1, 2) else 0.90)
        )
        fc.instability_score = clamp(cape_score * daytime_factor * seasonal_factor)
        fc.lifting_score = clamp(max(0.0, -fc.vertical_velocity_700hPa) * 100.0)

        z = (
            -4.20
            + 0.027 * model_pop
            + 0.016 * fc.moisture_score
            + 0.010 * fc.cloud_score
            + 0.010 * fc.model_rain_score
            + 0.004 * fc.instability_score
            + 0.003 * fc.lifting_score
            + 0.65 * min(rain_amount, 5.0)
            - 0.055 * max(spread - 3.0, 0.0)
        )
        prob = sigmoid(z) * 100.0

        if rain_amount < 0.1:
            dry_air_cap = 25.0 + 35.0 * smooth_weight(fc.relative_humidity_850hPa, 50.0, 85.0)
            low_cloud_cap = 20.0 + 45.0 * smooth_weight(fc.cloud_score, 20.0, 75.0)
            prob = min(prob, max(dry_air_cap, low_cloud_cap))
        if rain_amount >= 0.5 and model_pop >= 50:
            prob = max(prob, 55.0)

        fc.pop_calibrated = round(clamp(prob), 1)

        thunder_weather_code = fc.weather_code in (95, 96, 99)
        thunder_z = (
            -7.20
            + 0.00165 * fc.cape
            + 0.010 * model_pop
            + 0.50 * min(rain_amount, 4.0)
            + 0.004 * fc.moisture_score
            + (2.20 if thunder_weather_code else 0.0)
        )
        thunder_prob = sigmoid(thunder_z) * 100.0
        cape_damp = 0.25 + 0.75 * smooth_weight(fc.cape, 250.0, 900.0)
        if not thunder_weather_code:
            thunder_prob = min(thunder_prob, thunder_prob * cape_damp + (10.0 * (1.0 - cape_damp)))
        fc.thunder_probability = round(clamp(thunder_prob), 1)

        fc.cloud_type_hint, fc.convection_alert = classify_cloud_and_convection(fc)

        fc.rain_level = (
            "Rất cao"
            if fc.pop_calibrated >= 80
            else (
                "Cao"
                if fc.pop_calibrated >= 60
                else ("Trung bình" if fc.pop_calibrated >= 40 else "Thấp")
            )
        )
        fc.confidence_note = "Open-Meteo (v4.38.0)"

    return forecasts


@st.cache_data(ttl=10800, show_spinner=False)
def get_processed_airport_forecasts(
    lat: float,
    lon: float,
    airport_code: str,
    api_wind_unit: str,
    current_cycle: str,
) -> tuple[List[HourlyForecast], str]:
    raw_data = fetch_open_meteo(
        lat=lat,
        lon=lon,
        wind_unit=api_wind_unit,
        cycle_key=current_cycle,
    )
    if not raw_data or "hourly" not in raw_data:
        return [], current_cycle

    airport_cfg = next(
        (cfg for cfg in AIRPORT_DATABASE.values() if cfg.get("code") == airport_code),
        {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 5.5},
    )
    parsed = parse_forecasts(raw_data)
    processed = process_forecast_models(parsed, wind_unit=api_wind_unit, airport_cfg=airport_cfg)
    fetched_at = str(raw_data.get("_fetched_at", current_cycle))
    return processed, fetched_at


# =========================
# 4. BẢNG NGANG (GHIM NGÀY/GIỜ + PHÂN TÁCH NGÀY + CẢNH BÁO NGƯỠNG + KÉO CHUỘT) & 3 BIỂU ĐỒ
# =========================

def get_weather_icon(fc: HourlyForecast) -> str:
    if fc.thunder_probability >= 45:
        return "⛈️"
    if fc.pop_calibrated >= 60 or max(fc.precipitation, fc.rain) >= 0.5:
        return "🌧️"
    if fc.pop_calibrated >= 35 or max(fc.precipitation, fc.rain) >= 0.1:
        return "🌦️"
    if fc.cloud_cover >= 75:
        return "☁️"
    if fc.cloud_cover >= 35:
        return "⛅"
    return "☀️"


def get_temp_bg(temp: float) -> str:
    if temp >= 35:
        return "#ffcccc"
    if temp >= 30:
        return "#ffe5cc"
    if temp >= 25:
        return "#fff5cc"
    if temp >= 20:
        return "#e6f7ff"
    return "#cce5ff"


def get_pop_bg(pop: float) -> str:
    if pop >= 75:
        return "#ff9999; font-weight: bold; color: #7a0000;"
    if pop >= 50:
        return "#ffcc99; font-weight: bold;"
    if pop >= 30:
        return "#fff2cc;"
    return "#ffffff;"


def get_vis_bg(vis_km: float) -> str:
    if vis_km < 0.8:
        return "#fecaca; font-weight: bold; color: #7f1d1d;"
    if vis_km < 1.6:
        return "#fed7aa; font-weight: bold; color: #7c2d12;"
    if vis_km < 5.0:
        return "#fef08a; font-weight: 600; color: #713f12;"
    return "#ffffff;"


def get_gust_bg(gust: float, wind_unit_text: str) -> str:
    gust_kmh = gust * 3.6 if wind_unit_text == "m/s" else gust
    if gust_kmh >= 50:
        return "#fecaca; font-weight: bold; color: #7f1d1d;"
    if gust_kmh >= 35:
        return "#ffedd5; font-weight: bold; color: #9a3412;"
    return "#ffffff;"


def get_ceiling_bg(base_ft: float) -> str:
    if base_ft < 500:
        return "#fecaca; font-weight: bold; color: #7f1d1d;"
    if base_ft < 1000:
        return "#fef08a; font-weight: 600; color: #713f12;"
    return "#f8fafc;"


def render_rp5_horizontal_table(
    forecasts: List[HourlyForecast],
    wind_unit_text: str,
    cloud_unit: str = "ft",
    group_filter: str = "Tất cả thông số",
) -> str:
    if not forecasts:
        return "<p>Không có dữ liệu hiển thị.</p>"

    days_map: Dict[str, List[HourlyForecast]] = {}
    viet_days = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_label = f"{viet_days[dt.weekday()]}, {dt.strftime('%d/%m')}"
        days_map.setdefault(day_label, []).append(fc)

    unit_label_pair = "ft / m" if cloud_unit == "ft" else "m / ft"

    header_days = ['<th class="sticky-col sticky-top-day row-title">Ngày trong tuần</th>']
    for idx_day, (day_label, items) in enumerate(days_map.items()):
        day_sep = " day-start-col" if idx_day > 0 else ""
        header_days.append(
            f'<th colspan="{len(items)}" class="day-header sticky-top-day{day_sep}">{html.escape(day_label)}</th>'
        )

    rows_by_key: Dict[str, List[str]] = {
        "hour": ['<td class="sticky-col sticky-top-hour row-title">Giờ địa phương</td>'],
        "icon": ['<td class="sticky-col row-title">Hiện tượng</td>'],
        "cloud_hint": ['<td class="sticky-col row-title" style="background:#eef2f6;"><b>Dạng mây / Đối lưu</b></td>'],
        "pop": ['<td class="sticky-col row-title"><b>PoP Hiệu chỉnh (%)</b></td>'],
        "thunder": ['<td class="sticky-col row-title">Nguy cơ Dông (%)</td>'],
        "rain": ['<td class="sticky-col row-title">Lượng mưa (mm)</td>'],
        "temp": ['<td class="sticky-col row-title">Nhiệt độ 2m (°C)</td>'],
        "dew": ['<td class="sticky-col row-title">Điểm sương (°C)</td>'],
        "cloud_total": ['<td class="sticky-col row-title">Mây tổng (%)</td>'],
        "cloud_low": ['<td class="sticky-col row-title">Mây thấp (%)</td>'],
        "cloud_mid": ['<td class="sticky-col row-title">Mây trung (%)</td>'],
        "cloud_high": ['<td class="sticky-col row-title">Mây cao (%)</td>'],
        "cloud_base": [f'<td class="sticky-col row-title" style="background:#eef2f6;"><b>Chân mây ({unit_label_pair})</b></td>'],
        "cloud_top": [f'<td class="sticky-col row-title" style="background:#eef2f6;"><b>Đỉnh mây ({unit_label_pair})</b></td>'],
        "wind": [f'<td class="sticky-col row-title">Gió duy trì ({wind_unit_text})</td>'],
        "gust": [f'<td class="sticky-col row-title">Gió giật ({wind_unit_text})</td>'],
        "rh": ['<td class="sticky-col row-title">Độ ẩm 2m (%)</td>'],
        "rh850": ['<td class="sticky-col row-title">Độ ẩm 850hPa (%)</td>'],
        "vis_raw": ['<td class="sticky-col row-title" style="color:#64748b;">Tầm nhìn Gốc (km)</td>'],
        "vis_cal": ['<td class="sticky-col row-title" style="color:#1d4ed8;"><b>Tầm nhìn Hiệu chỉnh (km)</b></td>'],
        "press": ['<td class="sticky-col row-title">Áp suất (hPa)</td>'],
    }

    fmt_wind = ".1f" if wind_unit_text == "m/s" else ".0f"
    prev_day_str: str | None = None

    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        curr_day_str = dt.strftime("%d/%m")
        sep_cls = " day-start-col" if (prev_day_str is not None and curr_day_str != prev_day_str) else ""
        prev_day_str = curr_day_str

        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        wind_dir = wind_deg_to_dir(fc.wind_direction_10m)

        if cloud_unit == "ft":
            base_main = f"{fc.estimated_cloud_base_ft:.0f} ft"
            base_sub = f"({int(round(fc.estimated_cloud_base_ft * 0.3048))}m)"
            top_main = f"{fc.estimated_cloud_top_ft:.0f} ft"
            top_sub = f"({int(round(fc.estimated_cloud_top_ft * 0.3048))}m)"
        else:
            base_main = f"{convert_cloud_ft(fc.estimated_cloud_base_ft, 'm'):.0f} m"
            base_sub = f"({fc.estimated_cloud_base_ft:.0f}ft)"
            top_main = f"{convert_cloud_ft(fc.estimated_cloud_top_ft, 'm'):.0f} m"
            top_sub = f"({fc.estimated_cloud_top_ft:.0f}ft)"

        if "Cb cao" in fc.convection_alert:
            hint_bg = "#fecaca; color:#7f1d1d; font-weight:600;"
        elif "Đối lưu mạnh" in fc.convection_alert:
            hint_bg = "#ffedd5; color:#9a3412; font-weight:600;"
        else:
            hint_bg = "#f8fafc; color:#334155;"

        rows_by_key["hour"].append(f'<td class="hour-cell sticky-top-hour{sep_cls}">{dt.strftime("%H:%M")}</td>')
        rows_by_key["icon"].append(f'<td class="{sep_cls}" style="font-size: 18px;">{get_weather_icon(fc)}</td>')
        rows_by_key["cloud_hint"].append(
            f'<td class="{sep_cls}" style="background:{hint_bg};">{html.escape(fc.cloud_type_hint)}</td>'
        )
        rows_by_key["pop"].append(f'<td class="{sep_cls}" style="background:{get_pop_bg(fc.pop_calibrated)}">{fc.pop_calibrated:.0f}%</td>')
        rows_by_key["thunder"].append(
            f'<td class="{sep_cls}" style="background:{get_pop_bg(fc.thunder_probability)}">{fc.thunder_probability:.0f}%</td>'
        )
        rows_by_key["rain"].append(
            f'<td class="{sep_cls}"><b>{rain_val:.1f}</b></td>' if rain_val > 0 else f'<td class="{sep_cls}" style="color:#94a3b8;">0.0</td>'
        )
        rows_by_key["temp"].append(
            f'<td class="{sep_cls}" style="background:{get_temp_bg(fc.temperature_2m)}"><b>{format_temp_signed(fc.temperature_2m).replace("°C", "")}</b></td>'
        )
        rows_by_key["dew"].append(f'<td class="{sep_cls}">{fc.dew_point_2m:.1f}</td>')

        rows_by_key["cloud_total"].append(f'<td class="{sep_cls}">{fc.cloud_cover:.0f}%</td>')
        rows_by_key["cloud_low"].append(f'<td class="{sep_cls}">{fc.cloud_cover_low:.0f}%</td>')
        rows_by_key["cloud_mid"].append(f'<td class="{sep_cls}">{fc.cloud_cover_mid:.0f}%</td>')
        rows_by_key["cloud_high"].append(f'<td class="{sep_cls}">{fc.cloud_cover_high:.0f}%</td>')
        rows_by_key["cloud_base"].append(
            f'<td class="{sep_cls}" style="background:{get_ceiling_bg(fc.estimated_cloud_base_ft)};"><b>{base_main}</b><br>'
            f'<small style="color:#64748b;">{base_sub}</small></td>'
        )
        rows_by_key["cloud_top"].append(
            f'<td class="{sep_cls}" style="background:#f8fafc;"><b>{top_main}</b><br>'
            f'<small style="color:#64748b;">{top_sub}</small></td>'
        )

        rows_by_key["wind"].append(f'<td class="{sep_cls}">{wind_dir} {fc.wind_speed_10m:{fmt_wind}}</td>')
        rows_by_key["gust"].append(
            f'<td class="{sep_cls}" style="background:{get_gust_bg(fc.wind_gusts_10m, wind_unit_text)}">{fc.wind_gusts_10m:{fmt_wind}}</td>'
        )
        rows_by_key["rh"].append(f'<td class="{sep_cls}">{fc.relative_humidity_2m:.0f}%</td>')
        rows_by_key["rh850"].append(f'<td class="{sep_cls}"><b>{fc.relative_humidity_850hPa:.0f}%</b></td>')
        rows_by_key["vis_raw"].append(f'<td class="{sep_cls}" style="color:#64748b;">{fc.visibility_raw/1000:.1f}</td>')
        rows_by_key["vis_cal"].append(f'<td class="{sep_cls}" style="background:{get_vis_bg(vis_km)}"><b>{vis_km:.1f}</b></td>')
        rows_by_key["press"].append(f'<td class="{sep_cls}">{fc.surface_pressure:.0f}</td>')

    if group_filter == "Mưa & Dông":
        active_keys = ["hour", "icon", "cloud_hint", "pop", "thunder", "rain", "rh850"]
    elif group_filter == "Mây, Tầm nhìn & Gió":
        active_keys = [
            "hour", "icon", "cloud_hint", "cloud_total", "cloud_low", "cloud_mid", "cloud_high",
            "cloud_base", "cloud_top", "wind", "gust", "vis_raw", "vis_cal", "temp", "dew",
        ]
    else:
        active_keys = list(rows_by_key.keys())

    body_rows_html = "".join(f"<tr>{''.join(rows_by_key[k])}</tr>" for k in active_keys)
    headers_html = "".join(header_days)

    return (
        '<div class="rp5-container">'
        '<table class="rp5-table">'
        f"<thead><tr>{headers_html}</tr></thead>"
        f"<tbody>{body_rows_html}</tbody>"
        "</table>"
        "</div>"
    )


def enable_horizontal_drag_scroll(container_class: str = "rp5-container", render_nonce: str = "") -> None:
    nonce_safe = html.escape(render_nonce)
    js_code = (
        "<script>"
        "(function() {"
        "try {"
        "const parentDoc = window.parent.document;"
        "const parentWin = window.parent;"
        f"const nonce = '{nonce_safe}';"
        "function bindAllContainers() {"
        f"const els = parentDoc.querySelectorAll('.{container_class}');"
        "els.forEach((el) => {"
        "if (el.dataset.dragNonce === nonce && el.dataset.dragBound === '1') return;"
        "el.dataset.dragNonce = nonce;"
        "el.dataset.dragBound = '1';"
        "el.style.cursor = 'grab';"
        "let isDown = false, startX = 0, scrollLeft = 0, moved = false;"
        "const onMouseDown = (e) => {"
        "if (e.button !== 0) return;"
        "isDown = true; moved = false;"
        "el.style.cursor = 'grabbing'; el.style.userSelect = 'none';"
        "startX = e.pageX - el.offsetLeft; scrollLeft = el.scrollLeft;"
        "};"
        "const onMouseMove = (e) => {"
        "if (!isDown) return;"
        "const x = e.pageX - el.offsetLeft;"
        "if (Math.abs(x - startX) > 4) moved = true;"
        "if (!moved) return;"
        "e.preventDefault();"
        "el.scrollLeft = scrollLeft - (x - startX) * 1.25;"
        "};"
        "const onMouseUp = () => {"
        "if (!isDown) return; isDown = false;"
        "el.style.cursor = 'grab'; el.style.removeProperty('user-select');"
        "setTimeout(() => { moved = false; }, 0);"
        "};"
        "const onClick = (e) => {"
        "if (moved) { e.preventDefault(); e.stopPropagation(); }"
        "};"
        "el.addEventListener('mousedown', onMouseDown);"
        "el.addEventListener('mousemove', onMouseMove);"
        "el.addEventListener('click', onClick, true);"
        "parentWin.addEventListener('mouseup', onMouseUp, { once: false });"
        "});"
        "}"
        "bindAllContainers();"
        "const observer = new MutationObserver(() => bindAllContainers());"
        "observer.observe(parentDoc.body, { childList: true, subtree: true });"
        "setTimeout(() => observer.disconnect(), 4000);"
        "} catch (err) {}"
        "})();"
        "</script>"
    )
    components.html(js_code, height=0, width=0)


def render_aviation_charts(forecasts: List[HourlyForecast], airport_name: str) -> None:
    if not forecasts:
        return

    times = [parse_local_dt(fc.forecast_time) for fc in forecasts]
    temps = [fc.temperature_2m for fc in forecasts]
    dew_points = [fc.dew_point_2m for fc in forecasts]
    vis_km = [round(fc.visibility_m / 1000.0, 2) for fc in forecasts]
    rains = [max(fc.precipitation, fc.rain, fc.showers) for fc in forecasts]

    shared_xaxis = dict(
        title=None,
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        tickformat="%H:%M\n%d/%m",
    )
    bottom_legend = dict(
        orientation="h",
        yanchor="top",
        y=-0.24,
        xanchor="center",
        x=0.5,
        font=dict(size=12),
    )
    chart_config = {"displayModeBar": False, "responsive": True}

    st.markdown(f"**1. Nhiệt độ & Điểm sương (°C)** — {airport_name}")
    fig_temp = go.Figure()
    fig_temp.add_trace(
        go.Scatter(
            x=times,
            y=temps,
            name="Nhiệt độ 2m (°C)",
            line=dict(color="#dc2626", width=2.5),
            mode="lines+markers",
            marker=dict(size=4),
        )
    )
    fig_temp.add_trace(
        go.Scatter(
            x=times,
            y=dew_points,
            name="Điểm sương (°C)",
            line=dict(color="#0284c7", width=2, dash="dot"),
        )
    )
    fig_temp.update_layout(
        xaxis=shared_xaxis,
        yaxis_title="°C",
        hovermode="x unified",
        dragmode=False,
        height=290,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_temp, width="stretch", config=chart_config)

    st.markdown(f"**2. Tầm nhìn hiệu chỉnh (km)** — {airport_name}")
    max_vis_y = max(14.0, max(vis_km) + 2.0)
    fig_vis = go.Figure()
    fig_vis.add_trace(
        go.Scatter(
            x=times,
            y=vis_km,
            name="Tầm nhìn hiệu chỉnh (km)",
            fill="tozeroy",
            fillcolor="rgba(5, 150, 105, 0.14)",
            line=dict(color="#059669", width=2.5),
        )
    )
    fig_vis.add_hline(
        y=5.0,
        line_dash="dash",
        line_color="#d97706",
        annotation_text="5.0 km",
        annotation_position="top left",
    )
    fig_vis.add_hline(
        y=1.5,
        line_dash="dot",
        line_color="#dc2626",
        annotation_text="1.5 km",
        annotation_position="bottom left",
    )
    fig_vis.update_layout(
        xaxis=shared_xaxis,
        yaxis=dict(title="km", range=[0, max_vis_y]),
        hovermode="x unified",
        dragmode=False,
        height=290,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_vis, width="stretch", config=chart_config)

    st.markdown(f"**3. Lượng mưa (mm)** — {airport_name}")
    fig_rain = go.Figure()
    fig_rain.add_trace(
        go.Bar(
            x=times,
            y=rains,
            name="Lượng mưa (mm)",
            marker_color="#2563eb",
            opacity=0.85,
        )
    )
    fig_rain.update_layout(
        xaxis=shared_xaxis,
        yaxis=dict(title="mm", rangemode="tozero"),
        hovermode="x unified",
        dragmode=False,
        height=270,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_rain, width="stretch", config=chart_config)


# =========================
# 5. TỰ ĐỘNG NẠP TAB THUYẾT TRÌNH TỪ THƯ MỤC docs_Khi_tuong_hang_khong/
# =========================

def _clean_tab_title_from_filename(filename: str) -> str:
    stem = Path(filename).stem
    stem = re.sub(r"^\d+[\s._-]+", "", stem)
    return stem.replace("_", " ").strip() or Path(filename).stem


def _read_presentation_file(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix in (".md", ".txt"):
        return file_path.read_text(encoding="utf-8").strip()
    if suffix == ".docx":
        try:
            import docx  # type: ignore

            doc = docx.Document(str(file_path))
            parts: List[str] = []
            for p in doc.paragraphs:
                if p.text and p.text.strip():
                    parts.append(p.text.strip())
            for tbl in doc.tables:
                for row in tbl.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            return "\n\n".join(parts).strip()
        except ImportError:
            return (
                f"File `{file_path.name}` là định dạng `.docx`. "
                "Hãy thêm `python-docx` vào `requirements.txt` hoặc lưu file dưới dạng `.md` / `.txt`."
            )
    return f"Chưa hỗ trợ đọc định dạng `{suffix}`."


def load_presentation_tabs(folder: Path = PRESENTATION_DIR) -> List[tuple[str, str]]:
    if not folder.exists() or not folder.is_dir():
        return []

    supported_exts = {".md", ".txt", ".docx"}
    files = sorted(
        [
            p
            for p in folder.iterdir()
            if p.is_file()
            and p.suffix.lower() in supported_exts
            and p.name.lower() != "readme.md"
        ],
        key=lambda p: p.name.lower(),
    )

    tabs_data: List[tuple[str, str]] = []
    for f in files:
        title = _clean_tab_title_from_filename(f.name)
        content = _read_presentation_file(f)
        if content:
            tabs_data.append((title, content))
    return tabs_data


def _render_default_presentation_tabs():
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📂 Nguồn số liệu",
        "🧮 Công thức & Thuật toán",
        "🌱 Tinh chỉnh theo mùa & địa hình",
        "☁️ 10 loại mây & Cb",
        "🎯 Kết quả đạt được",
        "🚀 Ứng dụng thực tế",
    ])

    with tab1:
        st.markdown(
            "**1. Hệ thống Mô hình Số trị Toàn cầu (NWPs):**\n\n"
            "- Sử dụng API mô hình số trị độ phân giải cao **Open-Meteo**, kết hợp dữ liệu từ các trung tâm dự báo hàng đầu thế giới: **ECMWF** (Châu Âu), **GFS** (Mỹ) và **ICON** (Đức).\n"
            "- Cung cấp chuỗi dữ liệu dự báo 10 ngày với bước thời gian liên tục từng giờ, bao gồm các thông số bề mặt và các lớp khí quyển đẳng áp (850hPa, 700hPa).\n\n"
            "**2. Danh mục 21 biến khí tượng chuyên sâu được khai thác:**\n"
            "- *Nhiệt độ & Điểm sương:* Nhiệt độ không khí ở độ cao 2 mét (`temperature_2m`), nhiệt độ điểm sương (`dew_point_2m`).\n"
            "- *Hệ thống mây:* Lượng mây tổng cộng (`cloud_cover`), lượng mây tầng thấp, mây tầng trung và mây tầng cao.\n"
            "- *Động lực học & Đối lưu:* Năng lượng đối lưu khả dụng (`cape`), vận tốc chuyển động thẳng đứng tại mực 700hPa (`vertical_velocity_700hPa`).\n"
            "- *Độ ẩm tầng cao:* Độ ẩm tương đối tại mực 850hPa và 700hPa.\n"
            "- *Trường gió & Khí áp:* Tốc độ gió 10m, hướng gió, gió giật mạnh, áp suất khí quyển bề mặt, tầm nhìn xa và xác suất mưa."
        )

    with tab2:
        st.markdown(
            "**1. Phương pháp tính độ cao Chân mây (Công thức Espy + hiệu chỉnh mây thấp/nâng):**\n\n"
            "- Lấy chênh lệch nhiệt độ và điểm sương theo công thức Espy `(T - Td) / 2.5 * 1,000` (ft), sau đó điều chỉnh mượt khi có mây thấp dày hoặc chuyển động nâng tại 700hPa.\n\n"
            "**2. Phương pháp tính độ cao Đỉnh mây:**\n\n"
            "- Đỉnh mây = Chân mây + độ dày tầng mây theo lượng mây tổng, năng lượng đối lưu CAPE và mã thời tiết đối lưu/dông.\n\n"
            "**3. Thuật toán hiệu chỉnh Tầm nhìn mượt:**\n\n"
            "- Dùng hàm chuyển tiếp mượt giữa ban ngày khô ráo và các điều kiện thuận lợi cho sương mù/mù ẩm (độ ẩm cao, điểm sương sát nhiệt độ), tránh bước nhảy đột ngột giữa các giờ.\n\n"
            "**4. Thuật toán tính Xác suất Mưa (PoP) & Nguy cơ Dông:**\n\n"
            "- Kết hợp mô hình gốc, độ ẩm đa tầng, CAPE, gió đứng và lượng mưa thông qua hàm Sigmoid để giảm mưa vết ảo và làm nổi bật các đợt mưa/dông đáng kể."
        )

    with tab3:
        st.markdown(
            "**1. Phân hóa theo mùa vụ Việt Nam:**\n\n"
            "- Mùa nồm ẩm (tháng 2–4), mùa mưa dông/bão (tháng 5–10) và mùa khô/đông lạnh (tháng 11–tháng 1).\n\n"
            "**2. Phân hóa theo đặc thù địa hình sân bay:**\n\n"
            "- Điều chỉnh nhẹ xu hướng mù/sương sáng sớm và gió đêm theo nhóm địa hình (thung lũng/lòng chảo, đồng bằng, ven biển, cao nguyên)."
        )

    with tab4:
        st.markdown(
            "**1. Phân loại 10 loại mây cơ bản (theo độ cao & cấu trúc):**\n\n"
            "- **Mây cao:** **Ci** (Ti, $H \\approx 8000\\text{ m}$, sợi trắng mịn/tóc), **Cc** (Ti tích, $H \\approx 7000\\text{ m}$, hạt nếp nhăn bề ngang biểu kiến $< 10^\\circ$, không bóng), **Cs** (Ti tằng, $H > 6000\\text{ m}$, màn sợi/nhẵn lì, dễ tạo quầng).\n"
            "- **Mây trung ($2500\\text{–}6000\\text{ m}$):** **Ac** (Cao tích, khối tròn cuộn trắng xám có bóng, bề ngang biểu kiến $1^\\circ\\text{–}50^\\circ$), **As** (Cao tằng, màn xám/xanh nhạt, nhìn mặt trời như qua kính mờ, không có quầng).\n"
            "- **Mây thấp / Mưa:** **Ns** (Vũ tằng, $H < 2500\\text{ m}$, màn xám tối dày gây mưa và thời tiết phức tạp), **Sc** (Tằng tích, $1200\\text{–}2500\\text{ m}$, khối tròn cuộn có phần tối, bề ngang biểu kiến $> 5^\\circ$, không dạng tơ sợi trừ *virga*), **St** (Tằng, $50\\text{–}300\\text{ m}$, lớp trắng xám chân đồng nhất, hay gây mưa phùn, không có quầng).\n"
            "- **Mây đối lưu:** **Cu** (Tích, chân $300\\text{–}700\\text{ m}$, đỉnh $< 4000\\text{ m}$, gồm **Cufra** chân thấp $200\\text{–}500\\text{ m}$/có thể $< 100\\text{ m}$ xấu khi hạ cánh, **Cuhum**, **Cumed**, **Cu con** đối lưu mạnh nguy hiểm cho HĐB/ATB) và **Cb** (Vũ tích, đáy $500\\text{–}1000\\text{ m}$, đỉnh $10\\text{–}12\\text{ km}$ hoặc cao hơn, nhiễu loạn mạnh, dòng thăng/giáng $\\ge 30\\text{ m/s}$, chớp, mưa rào/dông/mưa đá, đóng băng ở nhiệt độ âm).\n\n"
            "**2. Cách xử trí của phi công đối với Mây Cb:**\n\n"
            "- *Khi gặp Cb:* Vòng tránh cách xa **$> 10\\text{ km}$**; nếu không vòng tránh được ở độ cao quy định thì vượt lên trên cách đỉnh mây **$\\ge 1\\text{ km}$**; trường hợp bất đắc dĩ trên địa hình bằng phẳng/đồi núi thấp ban ngày có thể bay bằng mắt dưới mây nhưng giữ cách mặt đất và cách đáy mây **$\\ge 200\\text{ m}$**.\n"
            "- *Khi vô tình bay vào Cb:* Tắt thiết bị vô tuyến và ăng-ten chìa ngoài; bật đèn buồng lái, sưởi máy đo áp suất và chống đóng băng; bay cao hơn hoặc thấp hơn đường đẳng nhiệt $0^\\circ\\text{C}$ để giảm nguy cơ chớp đánh; tránh vùng nhiều chớp và tiếng nổ lách tách/ồn tăng trong tai nghe; giảm tốc độ về giới hạn an toàn và tuân thủ chỉ dẫn kỹ thuật bay vào dông."
        )

    with tab5:
        st.markdown(
            "**1. Tích hợp dữ liệu đa tầng & chuẩn hóa thông số bay:**\n\n"
            "- Quy đổi trực tiếp chân mây, đỉnh mây giữa **feet (ft)** và **mét (m)**, tầm nhìn sang **km**, gió giữa **km/h** và **m/s**.\n\n"
            "**2. Cảnh báo trực quan & lọc nhóm thông số:**\n\n"
            "- Phân tách rõ từng ngày trên bảng ngang, làm nổi bật ngưỡng tầm nhìn thấp, chân mây thấp, dạng mây/đối lưu và gió giật."
        )

    with tab6:
        st.markdown(
            "**1. Hỗ trợ theo dõi & lập kế hoạch bay:**\n\n"
            "- Cung cấp cái nhìn tổng quan và chi tiết từng giờ cho 23 sân bay/khu vực bay trên cả nước.\n\n"
            "**2. Khả năng mở rộng:**\n\n"
            "- Có thể đối chiếu thêm với METAR/SYNOP và radar thời tiết thực tế để hiệu chỉnh sai số hệ thống theo từng trạm."
        )


@st.dialog("📚 LÝ THUYẾT KHÍ TƯỢNG KHÔNG QUÂN", width="large")
def show_model_presentation_modal():
    dynamic_tabs = load_presentation_tabs()

    if dynamic_tabs:
        st.markdown(
            f"💡 *Đang hiển thị **{len(dynamic_tabs)}** mục tài liệu được nạp tự động từ thư mục "
            f"`{PRESENTATION_DIR.name}/` (hỗ trợ `.md`, `.txt`, `.docx`).*"
        )
        tab_labels = [title for title, _ in dynamic_tabs]
        st_tabs = st.tabs(tab_labels)
        for tab_ui, (_, content_md) in zip(st_tabs, dynamic_tabs):
            with tab_ui:
                st.markdown(content_md)
    else:
        st.markdown(
            f"💡 *Đang hiển thị bộ thuyết trình mặc định. Để tự động thay thế hoặc thêm các tab riêng, "
            f"hãy đặt file `.md`, `.txt` hoặc `.docx` vào thư mục `{PRESENTATION_DIR.name}/` cùng cấp với file Python chính.*"
        )
        _render_default_presentation_tabs()


# =========================
# 6. GIAO DIỆN CHÍNH (MAIN APP)
# =========================

now_vn = datetime.now(ZoneInfo(TIMEZONE))
current_cycle = get_3h_cycle_key(now_vn)
next_cycle_dt = datetime.strptime(current_cycle, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(TIMEZONE)) + timedelta(hours=3)

col_title, col_action = st.columns([3.5, 1])
with col_title:
    st.title("✈️ Dự báo Mưa, Dông & Khí tượng Sân bay Việt Nam")
    st.caption(f"Phiên bản v4.38.0 • Giờ hệ thống: {now_vn.strftime('%H:%M %d/%m/%Y')} (UTC+7)")
with col_action:
    st.write("")
    if st.button("📚 KHÍ TƯỢNG KHÔNG QUÂN", width="stretch"):
        show_model_presentation_modal()

col_f1, col_f2, col_f3, col_f4 = st.columns([2.4, 1.4, 1.1, 1.2])

with col_f1:
    selected_airport = st.selectbox(
        "Chọn sân bay / khu vực",
        options=list(AIRPORT_DATABASE.keys()),
        index=0,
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

col_tbl_hdr, col_tbl_flt = st.columns([2.6, 1.4])
with col_tbl_hdr:
    st.subheader(f"📋 Bảng số liệu chi tiết từng giờ ({horizon_label})")
    st.caption("💡 Nhấn giữ chuột trái và kéo ngang trực tiếp trên bảng • Đường viền đậm đánh dấu chuyển ngày mới.")
with col_tbl_flt:
    table_group = st.selectbox(
        "Nhóm chỉ tiêu hiển thị",
        options=TABLE_GROUP_OPTIONS,
        index=0,
    )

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
        filtered_forecasts,
        wind_unit_text=wind_unit_label,
        cloud_unit=cloud_unit,
        group_filter=table_group,
    ),
    unsafe_allow_html=True,
)
drag_nonce = f"{airport_code}-{horizon_hours}-{wind_unit_label}-{cloud_unit}-{table_group}"
enable_horizontal_drag_scroll("rp5-container", render_nonce=drag_nonce)

st.subheader(f"📈 Biểu đồ Nhiệt độ, Tầm nhìn & Lượng mưa ({horizon_label})")
render_aviation_charts(filtered_forecasts, airport_name=selected_airport)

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
    for fc in filtered_forecasts
])

csv_filename = slugify_airport_filename(
    selected_airport, airport_code, horizon_hours
)

st.write("")
st.download_button(
    label=f"⬇️ Tải dữ liệu CSV ({horizon_label})",
    data=df_export.to_csv(index=False).encode("utf-8-sig"),
    file_name=csv_filename,
    mime="text/csv",
)
