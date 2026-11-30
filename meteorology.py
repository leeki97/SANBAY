# -*- coding: utf-8 -*-
"""Thuật toán khí tượng hàng không, hiệu chỉnh mô hình và phân tích hình thế synoptic."""

from __future__ import annotations

import html
import math
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import streamlit as st

from airports import (
    AIRPORT_DATABASE,
    FORECAST_DAYS,
    HOURLY_VARIABLES,
    OPEN_METEO_URL,
    REQUEST_TIMEOUT,
    TIMEZONE,
)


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
    drizzle_risk: bool = False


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


def is_mist_or_fog_condition(fc: HourlyForecast, lat: float | None = None) -> bool:
    vis_km = fc.visibility_m / 1000.0
    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    rh_min = 85.0 if (lat is None or lat >= 12.0) else 88.0
    spread_max = 1.6 if (lat is None or lat >= 12.0) else 1.3
    return vis_km < 6.0 and spread <= spread_max and fc.relative_humidity_2m >= rh_min


def detect_drizzle_condition(fc: HourlyForecast, lat: float | None = None) -> tuple[bool, str]:
    """
    Nhận diện nguy cơ mưa phùn nhẹ (-DZ) / mù ướt sát mặt đất
    ngay cả khi lượng mưa lưới NWP trả về 0.0 mm.
    """
    rain_amt = max(fc.precipitation, fc.rain, fc.showers)
    if rain_amt >= 0.2:
        return False, ""

    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    base_m = fc.estimated_cloud_base_ft * 0.3048
    vis_km = fc.visibility_m / 1000.0
    dt = parse_local_dt(fc.forecast_time)

    # Bắc Bộ & Bắc Trung Bộ (lat >= 17.5) rất đặc trưng mưa phùn gió mùa / lệch Đông
    is_north_central = lat is None or lat >= 17.5
    rh_threshold = 88.0 if is_north_central else 91.0
    spread_threshold = 1.6 if is_north_central else 1.1

    # Gió có thành phần Bắc - Đông Bắc - Đông đưa ẩm từ biển vào đất liền
    moist_onshore_wind = (345.0 <= fc.wind_direction_10m or fc.wind_direction_10m <= 130.0) and fc.wind_speed_10m <= 28.0

    # Lớp mây thấp / mù sát mặt đất dày đặc, không phải đối lưu sâu
    low_stratus_deck = (
        fc.cloud_cover_low >= 60.0
        and (base_m <= 500.0 or base_m == 0.0)
        and fc.cape < 220.0
    )

    favorable_hour = (dt.hour <= 9) or (dt.hour >= 20)

    has_drizzle_signal = (
        fc.relative_humidity_2m >= rh_threshold
        and spread <= spread_threshold
        and (low_stratus_deck or (vis_km <= 6.5 and fc.cloud_cover_low >= 50.0))
        and (moist_onshore_wind or fc.relative_humidity_850hPa >= 75.0)
    )

    if has_drizzle_signal:
        if favorable_hour and (spread <= 1.1 or vis_km <= 4.5 or (0.0 < base_m <= 260.0)):
            return True, "Nguy cơ mưa phùn nhẹ (-DZ) / mù ướt sát mặt đất (mô hình NWP dễ bỏ sót lượng mưa < 0.2mm)"
        return True, "Khả năng xuất hiện mưa phùn cục bộ / mù ẩm tầng thấp"

    return False, ""


def classify_cloud_and_convection(
    fc: HourlyForecast,
    thunder_prob: float | None = None,
    lat: float | None = None,
) -> tuple[str, str]:
    base_m = fc.estimated_cloud_base_ft * 0.3048
    top_m = fc.estimated_cloud_top_ft * 0.3048
    rain_amt = max(fc.precipitation, fc.rain, fc.showers)
    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    lift = max(0.0, -fc.vertical_velocity_700hPa)
    t_prob = fc.thunder_probability if thunder_prob is None else thunder_prob
    is_drizzle, _ = detect_drizzle_condition(fc, lat)

    is_cb = (
        fc.weather_code in (95, 96, 99)
        or (fc.cape >= 900.0 and lift >= 0.15 and top_m >= 7500.0)
        or (fc.cape >= 800.0 and top_m >= 7000.0)
        or (t_prob >= 75.0 and (fc.cape >= 500.0 or top_m >= 6500.0))
    )
    is_cu_con = (
        not is_cb
        and (
            (fc.cape >= 450.0 and (lift >= 0.08 or rain_amt >= 0.5))
            or (fc.cape >= 300.0 and lift >= 0.08 and 300.0 <= base_m <= 1500.0 and fc.cloud_cover_low >= 40.0)
            or (t_prob >= 55.0 and (fc.cape >= 250.0 or lift >= 0.06))
        )
    )

    has_mid_cloud = (
        fc.cloud_cover_mid >= 35.0
        or fc.relative_humidity_700hPa >= 75.0
        or (3000.0 <= top_m <= 7500.0 and (is_cb or is_cu_con or t_prob >= 60.0))
    )
    mid_label = "As / Ac" if (fc.relative_humidity_700hPa >= 75.0 or rain_amt > 0.0 or is_cb) else "Ac / As"
    high_thunder_certain = t_prob >= 65.0 or fc.weather_code in (95, 96, 99)

    if is_cb:
        if rain_amt < 0.2 and (spread >= 4.0 or fc.relative_humidity_850hPa < 65.0):
            conv_alert = "Nguy cơ Cb / dông cao — có thể dông khô hoặc mưa cục bộ/lệch trạm"
        else:
            conv_alert = "Nguy cơ Cb cao — thường kèm dông/giông mạnh, cần vòng tránh"
    elif is_cu_con:
        if rain_amt < 0.2 and (spread >= 4.0 or fc.relative_humidity_850hPa < 65.0):
            conv_alert = "Cu con phát triển — có thể dông/mưa rào cục bộ hoặc ít mưa tại điểm"
        else:
            conv_alert = "Cu con phát triển mạnh — thường kèm mưa rào/dông"
    elif fc.cape >= 180.0 and lift >= 0.05:
        conv_alert = "Đối lưu vừa (Cu / Cumed — chú ý dòng thăng giáng)"
    else:
        conv_alert = "Ít đối lưu"

    if high_thunder_certain:
        if is_cb or t_prob >= 75.0:
            if has_mid_cloud:
                cloud_hint = f"Tổ hợp mây Cb + Cu con + tầng trung ({mid_label}) (dông mức cao)"
            else:
                cloud_hint = "Tổ hợp mây Cb + Cu con phát triển (dông mức cao)"
        else:
            if has_mid_cloud:
                cloud_hint = f"Tổ hợp mây Cu con + Cb + tầng trung ({mid_label}) (dông mức cao)"
            else:
                cloud_hint = "Tổ hợp mây Cu con + Cb (dông mức cao)"
    elif fc.cloud_cover < 15.0 and fc.cloud_cover_low < 15.0 and fc.cloud_cover_mid < 15.0 and fc.cloud_cover_high < 20.0:
        cloud_hint = "Ít mây / quang mây"
    elif is_cb:
        cloud_hint = f"Nghi mây Cb + mây trung ({mid_label})" if has_mid_cloud else "Nghi mây Cb (đối lưu sâu, thường kèm dông)"
    elif is_cu_con:
        cloud_hint = f"Nghi mây Cu con + mây trung ({mid_label})" if has_mid_cloud else "Nghi mây Cu con (phát triển đối lưu, thường kèm dông)"
    elif (
        (rain_amt > 0.0 and base_m <= 120.0 and fc.cloud_cover_low >= 65.0 and fc.cloud_cover >= 75.0 and fc.relative_humidity_2m >= 88.0 and spread <= 1.8)
        or (base_m <= 120.0 and fc.cloud_cover_low >= 75.0 and fc.relative_humidity_2m >= 90.0 and spread <= 1.5 and fc.visibility_m <= 4000.0)
    ):
        if rain_amt > 0.0 or is_drizzle:
            cloud_hint = "Nghi mây St mưa/phùn (chân mây thấp ~50–120m)"
        else:
            cloud_hint = "Nghi mây St (trần mây thấp / mù ẩm)"
    elif (rain_amt > 0.0 and base_m <= 220.0 and fc.cloud_cover_low >= 35.0) or (base_m < 300.0 and fc.cloud_cover_low >= 50.0):
        if is_drizzle:
            cloud_hint = "Nghi mây St / Cufra thấp (có thể kèm mưa phùn nhẹ)"
        else:
            cloud_hint = "Nghi mây Cufra / St thấp (ảnh hưởng hạ cánh)"
    elif 300.0 <= base_m <= 750.0 and fc.cloud_cover_low >= 45.0:
        if fc.cape >= 250.0 or lift >= 0.07:
            cloud_hint = "Nghi mây Cu con (chân thấp, có thể kèm dông)"
        elif is_drizzle:
            cloud_hint = "Nghi mây St / Cufra chân thấp (ẩm cao, có thể mưa phùn)"
        else:
            cloud_hint = "Nghi mây Cu / Cufra (chân thấp)"
    elif base_m < 2500.0 and fc.cloud_cover_low >= 40.0 and rain_amt >= 0.5 and (fc.cloud_cover_mid >= 50.0 or top_m >= 5000.0):
        cloud_hint = "Nghi mây Ns (mây dày, mưa kéo dài)"
    elif 300.0 <= base_m < 2500.0 and fc.cloud_cover_low >= 40.0 and top_m < 6000.0 and rain_amt < 0.2:
        if is_drizzle:
            cloud_hint = "Nghi mây St / Sc thấp (ẩm cao, có thể mưa phùn rải rác)"
        else:
            cloud_hint = "Nghi mây Sc (tầng thấp, ít/không mưa)"
    elif fc.cloud_cover_high >= 45.0 and top_m >= 6000.0 and fc.cloud_cover_low < 35.0:
        cloud_hint = "Nghi mây cao (Ci / Cs / Cc)"
    elif (fc.cloud_cover_mid >= 45.0 or (3000.0 <= top_m < 6000.0)) and fc.cloud_cover_low < 45.0 and top_m < 6000.0:
        if rain_amt > 0.0:
            cloud_hint = "Nghi mây As (tầng trung, mưa nhỏ/phùn)"
        elif fc.relative_humidity_700hPa >= 75.0:
            cloud_hint = "Nghi mây As (tầng trung ~3–6km)"
        else:
            cloud_hint = "Nghi mây Ac (tầng trung, ít khả năng mưa)"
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
    if not slice_forecasts:
        return {
            "main_system": "Trường áp suy yếu, hoàn lưu gió nhẹ",
            "p_avg": 0.0,
            "p_delta": 0.0,
            "ne_ratio": 0.0,
            "cold_surge_wet": 0,
            "drizzle_hits": 0,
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

    drizzle_hits = sum(
        1
        for fc in slice_forecasts
        if getattr(fc, "drizzle_risk", False) or detect_drizzle_condition(fc, lat)[0]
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

    fog_hits = sum(
        1
        for fc in slice_forecasts
        if is_mist_or_fog_condition(fc, lat)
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
            wet_cnt = max(cold_surge_wet, drizzle_hits)
            if wet_cnt >= 2:
                sub_parts.append(f"lệch Đông ẩm ({wet_cnt} mốc mây thấp/mưa phùn)")
            synoptic_found.append(f"{main_system} ({', '.join(sub_parts)})")
        elif max(cold_surge_wet, drizzle_hits) >= 2:
            wet_cnt = max(cold_surge_wet, drizzle_hits)
            main_system = "KKL lệch Đông / gió ĐB ẩm"
            synoptic_found.append(f"{main_system} ({wet_cnt} mốc mây thấp/mưa phùn)")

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
    elif drizzle_hits >= 1:
        synoptic_found.append(f"Nguy cơ mưa phùn nhẹ / mù ướt sát mặt đất ({drizzle_hits} mốc)")

    return {
        "main_system": main_system,
        "p_avg": p_avg,
        "p_delta": p_delta,
        "ne_ratio": ne_ratio,
        "cold_surge_wet": cold_surge_wet,
        "drizzle_hits": drizzle_hits,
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
        wet_list = [max(r["cold_surge_wet"], r.get("drizzle_hits", 0)) for r in grp if max(r["cold_surge_wet"], r.get("drizzle_hits", 0)) >= 2]
        if wet_list and "lệch Đông" not in main_sys:
            wet_txt = f"{wet_list[0]}" if len(wet_list) == 1 else f"{min(wet_list)}–{max(wet_list)}"
            extras.append(f"đới gió ĐB ẩm gây mây thấp/mưa phùn ({wet_txt} mốc)")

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


def _summarize_weather_slice(slice_forecasts: List[HourlyForecast], lat: float | None = None) -> Dict[str, Any]:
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
    drizzle_slots: List[str] = []
    conv_dry_slots: List[str] = []
    low_vis_candidates: List[tuple[float, str]] = []
    cloud_hints: List[str] = []
    conv_alerts: List[str] = []

    for fc in slice_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        is_dz = getattr(fc, "drizzle_risk", False) or detect_drizzle_condition(fc, lat)[0]

        if fc.cloud_type_hint:
            cloud_hints.append(fc.cloud_type_hint)
        if fc.convection_alert and fc.convection_alert != "Ít đối lưu":
            conv_alerts.append(f"{dt.strftime('%d/%m %H:%M')} ({fc.convection_alert})")

        if fc.pop_calibrated >= 45 or rain_val >= 0.5:
            rainy_slots.append(f"{dt.strftime('%d/%m %H:%M')} ({rain_val:.1f}mm, PoP {fc.pop_calibrated:.0f}%)")
        elif is_dz and rain_val < 0.2:
            drizzle_slots.append(
                f"{dt.strftime('%d/%m %H:%M')} (RH {fc.relative_humidity_2m:.0f}%, T-Td {dewpoint_spread(fc.temperature_2m, fc.dew_point_2m):.1f}°C)"
            )
        elif fc.thunder_probability >= 35 and rain_val < 0.5:
            conv_dry_slots.append(
                f"{dt.strftime('%d/%m %H:%M')} (dông {fc.thunder_probability:.0f}%, mưa {rain_val:.1f}mm, PoP {fc.pop_calibrated:.0f}%)"
            )

        if vis_km < 6.0:
            fog_tag = " - mù/sương" if is_mist_or_fog_condition(fc, lat) else ""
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
        "drizzle_slots": drizzle_slots,
        "conv_dry_slots": conv_dry_slots,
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

    td = _summarize_weather_slice(today_forecasts, lat)

    rain_parts: List[str] = []
    if td["rainy_slots"]:
        slots_preview = ", ".join(td["rainy_slots"][:4])
        more_slots = f" (+{len(td['rainy_slots']) - 4} mốc)" if len(td["rainy_slots"]) > 4 else ""
        rain_parts.append(
            f"• <b>Mưa &amp; Dông:</b> Tổng mưa ~<b>{td['total_rain']:.1f} mm</b> (đỉnh giờ <b>{td['max_rain']:.1f} mm</b>), "
            f"PoP đỉnh <b>{td['max_pop']:.0f}%</b>, dông tối đa <b>{td['max_thunder']:.0f}%</b> — "
            f"mốc mưa đáng chú ý: {slots_preview}{more_slots}."
        )
    else:
        rain_parts.append(
            f"• <b>Mưa &amp; Dông:</b> Ít mưa hoặc mưa rào nhẹ rải rác tại điểm (tổng mưa ~<b>{td['total_rain']:.1f} mm</b>, "
            f"PoP đỉnh <b>{td['max_pop']:.0f}%</b>, dông tối đa <b>{td['max_thunder']:.0f}%</b>)."
        )

    if td.get("drizzle_slots"):
        dz_preview = ", ".join(td["drizzle_slots"][:4])
        more_dz = f" (+{len(td['drizzle_slots']) - 4} mốc)" if len(td["drizzle_slots"]) > 4 else ""
        rain_parts.append(
            f"  <i>(Cảnh báo mưa phùn nhẹ / mù ướt lớp biên dù NWP báo mưa ~0mm: {dz_preview}{more_dz})</i>"
        )

    if td["conv_dry_slots"]:
        dry_preview = ", ".join(td["conv_dry_slots"][:3])
        rain_parts.append(
            f"  <i>(Lưu ý dông nhưng ít/chưa có mưa tại chỗ: {dry_preview})</i>"
        )
    td_rain_line = "\n".join(rain_parts)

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
    drizzle_days: List[str] = []
    conv_only_days: List[str] = []
    rain_day_notes: List[str] = []
    low_vis_day_notes: List[str] = []

    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_str = dt.strftime("%d/%m")
        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        is_dz = getattr(fc, "drizzle_risk", False) or detect_drizzle_condition(fc, lat)[0]

        b = daily_summary.setdefault(
            day_str,
            {
                "pops": [],
                "thunders": [],
                "rains": [],
                "rain_hours": [],
                "drizzle_hours": [],
                "dry_thunder_hours": [],
                "min_vis_km": 999.0,
                "low_vis_items": [],
            },
        )
        b["pops"].append(fc.pop_calibrated)
        b["thunders"].append(fc.thunder_probability)
        b["rains"].append(rain_val)
        b["min_vis_km"] = min(b["min_vis_km"], vis_km)

        if fc.pop_calibrated >= 45 or rain_val >= 0.5:
            b["rain_hours"].append(f"{dt.strftime('%H:%M')} ({rain_val:.1f}mm)")
        elif is_dz and rain_val < 0.2:
            b["drizzle_hours"].append(f"{dt.strftime('%H:%M')} (mưa phùn/mù ướt)")
        elif fc.thunder_probability >= 35:
            b["dry_thunder_hours"].append(f"{dt.strftime('%H:%M')} (dông {fc.thunder_probability:.0f}%, mưa {rain_val:.1f}mm)")

        if vis_km < 6.0:
            fog_tag = " - mù/sương" if is_mist_or_fog_condition(fc, lat) else ""
            b["low_vis_items"].append((vis_km, f"{dt.strftime('%H:%M')} ({vis_km:.1f}km{fog_tag})"))

    for day_str, m in daily_summary.items():
        day_total_rain = sum(m["rains"])
        day_max_pop = max(m["pops"])
        day_max_thunder = max(m["thunders"])
        if day_max_pop >= 50 or day_total_rain >= 2.0:
            rainy_days.append(day_str)
            hrs_txt = f" — giờ đáng chú ý: {', '.join(m['rain_hours'][:3])}" if m["rain_hours"] else ""
            rain_day_notes.append(
                f"▪ <b>{day_str}:</b> mưa ~{day_total_rain:.1f}mm, PoP đỉnh {day_max_pop:.0f}%, dông {day_max_thunder:.0f}%{hrs_txt}"
            )
        elif m["drizzle_hours"]:
            drizzle_days.append(day_str)
            dz_hrs = f" — mốc phùn/mù ướt: {', '.join(m['drizzle_hours'][:3])}"
            rain_day_notes.append(
                f"▪ <b>{day_str}:</b> nguy cơ mưa phùn nhẹ / mù ướt sát mặt đất (PoP hiệu chỉnh {day_max_pop:.0f}%){dz_hrs}"
            )
        elif day_max_thunder >= 40:
            conv_only_days.append(day_str)
            d_hrs = f" — mốc đối lưu/dông: {', '.join(m['dry_thunder_hours'][:3])}" if m["dry_thunder_hours"] else ""
            rain_day_notes.append(
                f"▪ <b>{day_str}:</b> dông tối đa {day_max_thunder:.0f}% nhưng mưa tại chỗ ít (~{day_total_rain:.1f}mm, PoP đỉnh {day_max_pop:.0f}%){d_hrs}"
            )

        if m["low_vis_items"]:
            m["low_vis_items"].sort(key=lambda item: item[0])
            top_low_vis = ", ".join(item[1] for item in m["low_vis_items"][:3])
            low_vis_day_notes.append(
                f"▪ <b>{day_str}:</b> đáy ~{m['min_vis_km']:.1f}km ({top_low_vis})"
            )

    hor_d = _summarize_weather_slice(forecasts, lat)

    if rainy_days or drizzle_days or conv_only_days:
        highlight_days = rainy_days if rainy_days else (drizzle_days if drizzle_days else conv_only_days)
        extra_notes: List[str] = []
        if rainy_days and drizzle_days:
            extra_notes.append(f"các ngày có nguy cơ mưa phùn nhẹ / mù ướt: <b>{', '.join(drizzle_days)}</b>")
        if (rainy_days or drizzle_days) and conv_only_days:
            extra_notes.append(f"các ngày có tín hiệu dông/đối lưu nhưng mưa tại chỗ ít hơn: <b>{', '.join(conv_only_days)}</b>")
        extra_conv_note = ("; " + "; ".join(extra_notes)) if extra_notes else ""
        d10_rain_line = (
            f"• <b>Mưa &amp; Dông:</b> Đáng chú ý các ngày <b>{', '.join(highlight_days)}</b>{extra_conv_note} "
            f"(PoP đỉnh <b>{hor_d['max_pop']:.0f}%</b>, dông tối đa <b>{hor_d['max_thunder']:.0f}%</b>):\n"
            + "\n".join(rain_day_notes[:5])
        )
    else:
        d10_rain_line = (
            f"• <b>Mưa &amp; Dông:</b> Ít mưa diện rộng hoặc mưa rải rác/nhỏ cục bộ "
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
    req_timeout = min(float(REQUEST_TIMEOUT), 12.0) if REQUEST_TIMEOUT else 12.0
    max_retries = 2
    last_exc: Exception | None = None

    with requests.Session() as session:
        for attempt in range(max_retries):
            try:
                response = session.get(OPEN_METEO_URL, params=params, timeout=req_timeout)
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or "hourly" not in payload:
                    raise ValueError("Phản hồi Open-Meteo thiếu trường 'hourly'")
                payload["_fetched_at"] = datetime.now(ZoneInfo(TIMEZONE)).strftime("%H:%M %d/%m/%Y")
                return payload
            except Exception as e:
                last_exc = e
                if attempt < max_retries - 1:
                    time.sleep(0.5 * (attempt + 1))

    if last_exc is not None:
        raise last_exc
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
        cloud_mid = clamp(_extract_series_with_fallback(hourly.get("cloud_cover_mid", [0.0] * n_len), i, default=0.0))
        cloud_high = clamp(_extract_series_with_fallback(hourly.get("cloud_cover_high", [0.0] * n_len), i, default=0.0))
        cape_val = max(0.0, _extract_series_with_fallback(cape_series, i, default=0.0))
        w_code = safe_int(wcode_series[i] if i < len(wcode_series) else 0)

        spread = max(0.1, temp_val - dew_val)
        espy_ft = (spread / 2.5) * 1000.0
        low_cloud_factor = 1.0 - 0.25 * smooth_weight(cloud_low, 40.0, 95.0)
        lift_factor = 1.0 - 0.15 * smooth_weight(-w700_val, 0.05, 0.40)

        if cloud_low < 25.0 and cloud_mid >= 45.0 and cloud_high < 40.0:
            mid_base_ft = 8200.0 + 4200.0 * smooth_weight(rh700_val, 50.0, 90.0)
            cloud_base_ft = round(clamp(mid_base_ft, 7500.0, 16500.0), 0)
            mid_top_ft = cloud_base_ft + 2800.0 + 4200.0 * smooth_weight(cloud_mid, 45.0, 95.0)
            cloud_top_ft = round(clamp(mid_top_ft, 10000.0, 20000.0), 0)
        elif cloud_low < 35.0 and cloud_high >= 45.0:
            high_base_ft = 18500.0 + 4000.0 * smooth_weight(cloud_high, 45.0, 95.0)
            cloud_base_ft = round(clamp(high_base_ft, 18000.0, 26000.0), 0)
            high_top_ft = cloud_base_ft + 3500.0 + 6500.0 * smooth_weight(cloud_high, 45.0, 95.0)
            cloud_top_ft = round(clamp(high_top_ft, 21000.0, 38000.0), 0)
        else:
            raw_rain_est = max(
                0.0,
                _extract_series_with_fallback(hourly.get("precipitation", [0.0] * n_len), i, default=0.0),
                _extract_series_with_fallback(hourly.get("rain", [0.0] * n_len), i, default=0.0),
                _extract_series_with_fallback(hourly.get("showers", [0.0] * n_len), i, default=0.0),
            )
            has_rain_now = raw_rain_est > 0.0
            has_st_rain = has_rain_now and (cloud_low >= 35.0 or (cloud_total >= 55.0 and cloud_low >= 20.0))
            rain_base_factor = 1.0 - 0.40 * smooth_weight(raw_rain_est, 0.0, 3.0)
            cloud_base_ft = round(clamp(espy_ft * low_cloud_factor * lift_factor * rain_base_factor, 164.0 if has_st_rain else 200.0, 25000.0), 0)
            if has_st_rain:
                cloud_base_ft = round(clamp(cloud_base_ft, 164.0, 492.0), 0)
            elif has_rain_now:
                cloud_base_ft = round(clamp(cloud_base_ft, 200.0, 2200.0), 0)
            convective_boost = 1.0 + 0.35 * (1.0 if w_code in (95, 96, 99) else 0.0)
            mid_lift_ft = 4500.0 * smooth_weight(cloud_mid, 50.0, 90.0) if cloud_low >= 35.0 else 0.0
            high_lift_ft = 9000.0 * smooth_weight(cloud_high, 50.0, 90.0) if (cloud_low >= 35.0 or cloud_mid >= 40.0) else 0.0
            conv_lift_ft = 12000.0 * smooth_weight(cape_val, 500.0, 2000.0)
            thickness = (1800.0 + cloud_total * 24.0 + min(cape_val, 1500.0) * 0.65 + mid_lift_ft + high_lift_ft + conv_lift_ft) * convective_boost
            cloud_top_ft = round(clamp(cloud_base_ft + max(1500.0, thickness), 1500.0, 42000.0), 0)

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
                cloud_cover_mid=cloud_mid,
                cloud_cover_high=cloud_high,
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
    cfg = airport_cfg or {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 5.5, "lat": 20.0}
    terrain = cfg.get("terrain", "delta")
    lat = float(cfg.get("lat", 20.0))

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

        subcloud_wet = (
            0.55 * smooth_weight(fc.relative_humidity_850hPa, 55.0, 88.0)
            + 0.45 * (1.0 - smooth_weight(spread, 1.5, 6.5))
        )
        conv_rain_contrib = 0.0022 * fc.instability_score * subcloud_wet

        z = (
            -4.35
            + 0.027 * model_pop
            + 0.016 * fc.moisture_score
            + 0.009 * fc.cloud_score
            + 0.010 * fc.model_rain_score
            + conv_rain_contrib
            + 0.0025 * fc.lifting_score
            + 0.65 * min(rain_amount, 5.0)
            - 0.065 * max(spread - 3.0, 0.0)
        )
        prob = sigmoid(z) * 100.0

        thunder_weather_code = fc.weather_code in (95, 96, 99)
        thunder_z = (
            -7.10
            + 0.00175 * fc.cape
            + 0.008 * model_pop
            + 0.25 * min(rain_amount, 4.0)
            + 0.004 * fc.moisture_score
            + 0.005 * fc.lifting_score
            + (2.20 if thunder_weather_code else 0.0)
        )
        thunder_prob = sigmoid(thunder_z) * 100.0
        cape_damp = 0.25 + 0.75 * smooth_weight(fc.cape, 250.0, 900.0)
        if not thunder_weather_code:
            thunder_prob = min(thunder_prob, thunder_prob * cape_damp + (10.0 * (1.0 - cape_damp)))
        if thunder_weather_code or fc.cape >= 800.0:
            thunder_prob = max(thunder_prob, 65.0)
        elif fc.cape >= 450.0 and max(0.0, -fc.vertical_velocity_700hPa) >= 0.08:
            thunder_prob = max(thunder_prob, 35.0)
        thunder_prob = round(clamp(thunder_prob), 1)

        # Kiểm tra nguy cơ mưa phùn nhẹ (-DZ) / mù ướt sát mặt đất
        is_drizzle, drizzle_note = detect_drizzle_condition(fc, lat=lat)
        fc.drizzle_risk = is_drizzle

        fc.cloud_type_hint, fc.convection_alert = classify_cloud_and_convection(
            fc, thunder_prob=thunder_prob, lat=lat
        )
        fc.thunder_probability = thunder_prob

        if rain_amount < 0.1:
            dry_air_cap = 22.0 + 33.0 * smooth_weight(fc.relative_humidity_850hPa, 50.0, 85.0)
            low_cloud_cap = 18.0 + 42.0 * smooth_weight(fc.cloud_score, 20.0, 75.0)
            dry_conv_factor = 0.55 + 0.45 * subcloud_wet
            prob = min(prob, max(dry_air_cap, low_cloud_cap)) * dry_conv_factor
            if rain_amount == 0.0:
                if "Nghi mây Ac" in fc.cloud_type_hint:
                    prob = min(prob, 15.0)
                elif "Nghi mây cao" in fc.cloud_type_hint and fc.cloud_cover_low < 20.0:
                    prob = min(prob, 10.0)
                elif "Cb" in fc.cloud_type_hint or "Cu con" in fc.cloud_type_hint:
                    conv_pop_cap = 20.0 + 35.0 * subcloud_wet
                    prob = min(prob, conv_pop_cap)
        if rain_amount >= 0.5 and model_pop >= 50:
            prob = max(prob, 55.0)

        if is_drizzle:
            prob = max(prob, 35.0)

        fc.pop_calibrated = round(clamp(prob), 1)

        if is_drizzle and rain_amount < 0.2 and fc.pop_calibrated < 60:
            fc.rain_level = "Mưa phùn nhẹ / Mù ẩm"
        else:
            fc.rain_level = (
                "Rất cao"
                if fc.pop_calibrated >= 80
                else (
                    "Cao"
                    if fc.pop_calibrated >= 60
                    else ("Trung bình" if fc.pop_calibrated >= 40 else "Thấp")
                )
            )
        fc.confidence_note = (
            f"Open-Meteo (v4.40.0) — {drizzle_note}" if is_drizzle else "Open-Meteo (v4.40.0)"
        )

    return forecasts


@st.cache_data(ttl=10800, show_spinner=False)
def get_processed_airport_forecasts(
    lat: float,
    lon: float,
    airport_code: str,
    api_wind_unit: str,
    current_cycle: str,
) -> tuple[List[HourlyForecast], str]:
    airport_cfg = dict(
        next(
            (cfg for cfg in AIRPORT_DATABASE.values() if cfg.get("code") == airport_code),
            {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 5.5},
        )
    )
    airport_cfg["lat"] = lat
    try:
        raw_data = fetch_open_meteo(
            lat=lat,
            lon=lon,
            wind_unit=api_wind_unit,
            cycle_key=current_cycle,
        )
    except Exception:
        return [], current_cycle

    if not raw_data or "hourly" not in raw_data:
        return [], current_cycle

    parsed = parse_forecasts(raw_data)
    processed = process_forecast_models(parsed, wind_unit=api_wind_unit, airport_cfg=airport_cfg)
    fetched_at = str(raw_data.get("_fetched_at", current_cycle))
    return processed, fetched_at
