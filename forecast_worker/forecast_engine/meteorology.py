# -*- coding: utf-8 -*-
"""Thuật toán khí tượng hàng không, hiệu chỉnh mô hình và phân tích hình thế synoptic."""

from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

import pandas as pd
from . import mos
from . import fog_context, regime_visibility, quality_control, aviation_diagnostics

from airports import (
    AIRPORT_DATABASE,
    TIMEZONE,
)


from . import local_weather
from .visibility_regions import LOCAL_CODES, SUPPORTED as _LOCAL_VIS_CODES, predict as predict_visibility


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
    visibility_raw: float | None
    visibility_m: float | None
    surface_pressure: float
    cape: float
    wind_speed_10m: float
    wind_direction_10m: float
    wind_gusts_10m: float
    relative_humidity_850hPa: float
    relative_humidity_700hPa: float
    vertical_velocity_700hPa: float  # m/s, dương khi không khí đi lên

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
    wind_unit: str = "kmh"
    vvtx_site: bool = False
    vvtx_calibrated: bool = False
    visibility_station: str = ""
    station_calibrated: bool = False
    mos_values: dict | None = None
    mos_visibility: bool = False
    mos_source: str = ""
    temp_source: str = "Best Match"
    wind_source: str = "Best Match"
    vis_source: str = "Best Match"


def _wind_in_kmh(speed: float, wind_unit: str) -> float:
    # Loại sai số dấu chấm động khi đổi lại sang km/h tại các ngưỡng phân loại.
    return round(speed * 3.6, 10) if wind_unit in ("ms", "m/s") else speed


def _wind_from_kmh(speed: float, wind_unit: str) -> float:
    return speed / 3.6 if wind_unit in ("ms", "m/s") else speed


def convert_forecast_wind(fc: HourlyForecast, wind_unit: str) -> HourlyForecast:
    """Đổi đơn vị gió 10 m để hiển thị hoặc lưu lịch sử."""
    if fc.wind_unit == wind_unit:
        return fc
    return replace(
        fc,
        wind_speed_10m=_wind_from_kmh(_wind_in_kmh(fc.wind_speed_10m, fc.wind_unit), wind_unit),
        wind_gusts_10m=_wind_from_kmh(_wind_in_kmh(fc.wind_gusts_10m, fc.wind_unit), wind_unit),
        wind_unit=wind_unit,
    )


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
        if (
            raw is not None
            and not (isinstance(raw, float) and (math.isnan(raw) or math.isinf(raw)))
            and str(raw).lower() != "nan"
        ):
            try:
                return float(raw)
            except (TypeError, ValueError):
                pass

    if fallback_series and 0 <= index < len(fallback_series):
        fb = fallback_series[index]
        if (
            fb is not None
            and not (isinstance(fb, float) and (math.isnan(fb) or math.isinf(fb)))
            and str(fb).lower() != "nan"
        ):
            try:
                return round(float(fb) * scale, 1)
            except (TypeError, ValueError):
                pass

    for offset in range(1, len(series)):
        for candidate_idx in (index - offset, index + offset):
            if 0 <= candidate_idx < len(series):
                cand = series[candidate_idx]
                if (
                    cand is not None
                    and not (isinstance(cand, float) and (math.isnan(cand) or math.isinf(cand)))
                    and str(cand).lower() != "nan"
                ):
                    try:
                        return float(cand)
                    except (TypeError, ValueError):
                        pass

    return default


def parse_local_dt(dt_text: str) -> datetime:
    dt = datetime.fromisoformat(dt_text.replace("Z", "+00:00"))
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


def _fog_or_mist_code(fc: HourlyForecast, lat: float | None = None) -> str | None:
    if fc.visibility_m is None or not math.isfinite(fc.visibility_m) or fc.visibility_m > 5000.0:
        return None
    model_fog = fc.weather_code in (45, 48)
    model_drizzle = fc.weather_code in (51, 53, 55, 56, 57)
    rain_amount = max(fc.precipitation, fc.rain, fc.showers)
    if not model_fog and (
        (rain_amount >= 0.2 and not model_drizzle)
        or fc.weather_code in (61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99)
    ):
        return None

    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    rh_min = 85.0 if (lat is None or lat >= 12.0) else 88.0
    spread_max = 1.6 if (lat is None or lat >= 12.0) else 1.3
    if spread > spread_max or fc.relative_humidity_2m < rh_min:
        return None
    if fc.visibility_m < 1000.0:
        if fc.relative_humidity_2m >= 90.0 and (model_fog or rain_amount < 0.2 or (model_drizzle and rain_amount < .5 and spread <= .8)):
            return "FG"
        return None
    return "BR"


def is_mist_or_fog_condition(fc: HourlyForecast, lat: float | None = None) -> bool:
    return _fog_or_mist_code(fc, lat) is not None


def detect_drizzle_condition(
    fc: HourlyForecast, lat: float | None = None, *, visibility_m: float | None = None,
) -> tuple[bool, str]:
    rain_amt = max(fc.precipitation, fc.rain, fc.showers)
    if rain_amt >= 0.2:
        return False, ""

    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    base_m = fc.estimated_cloud_base_ft * 0.3048
    distance = fc.visibility_m if visibility_m is None else visibility_m
    if distance is None or not math.isfinite(distance):
        return False, ""
    vis_km = distance / 1000.0
    dt = parse_local_dt(fc.forecast_time)

    is_north_central = lat is None or lat >= 17.5
    rh_threshold = 88.0 if is_north_central else 91.0
    spread_threshold = 1.6 if is_north_central else 1.1
    wind_kmh = _wind_in_kmh(fc.wind_speed_10m, fc.wind_unit)
    moist_onshore_wind = (
        (345.0 <= fc.wind_direction_10m or fc.wind_direction_10m <= 130.0)
        and wind_kmh <= 28.0
    )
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


def _strip_st_when_dry(cloud_hint: str, has_rain: bool) -> str:
    """Bảo đảm tuyệt đối không có nhãn mây St khi không có mưa."""
    if has_rain:
        return cloud_hint
    if not re.search(r"\bst\b", cloud_hint, flags=re.IGNORECASE):
        return cloud_hint

    cleaned = re.sub(r"\s*/\s*St\b", "", cloud_hint, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSt\s*/\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bSt\b", "Sc", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned or "Nghi mây Sc thấp (không mưa)"


def _dominant_cloud_layer(fc: HourlyForecast, base_m: float, top_m: float) -> str:
    """Xác định tầng mây chi phối dựa trên % mây thấp/trung/cao kết hợp chân & đỉnh mây."""
    low_pct = clamp(fc.cloud_cover_low)
    mid_pct = clamp(fc.cloud_cover_mid)
    high_pct = clamp(fc.cloud_cover_high)

    low_eff = low_pct * (1.20 if base_m <= 1500.0 else (1.05 if base_m <= 2500.0 else 0.80))
    mid_eff = mid_pct * (1.15 if (2000.0 <= base_m <= 6500.0 or 3000.0 <= top_m <= 7500.0) else 0.90)
    high_eff = high_pct * (1.15 if top_m >= 6000.0 else 0.85)

    if low_pct >= 45.0 and low_eff >= mid_eff * 0.90 and low_eff >= high_eff * 0.95:
        return "low"
    if mid_pct >= 45.0 and mid_eff > low_eff and mid_eff >= high_eff * 0.95:
        return "mid"
    if high_pct >= 45.0 and high_eff > low_eff and high_eff > mid_eff:
        return "high"

    best_val = max(low_eff, mid_eff, high_eff)
    if best_val < 15.0 and fc.cloud_cover < 15.0:
        return "clear"
    if best_val == low_eff and low_pct >= 20.0:
        return "low"
    if best_val == mid_eff and mid_pct >= 25.0:
        return "mid"
    if best_val == high_eff and high_pct >= 25.0:
        return "high"
    return "mixed"


def classify_cloud_and_convection(
    fc: HourlyForecast,
    thunder_prob: float | None = None,
    lat: float | None = None,
) -> tuple[str, str]:
    base_m = fc.estimated_cloud_base_ft * 0.3048
    top_m = fc.estimated_cloud_top_ft * 0.3048
    rain_amt = max(fc.precipitation, fc.rain, fc.showers)
    has_rain = rain_amt > 0.0
    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    lift = max(0.0, fc.vertical_velocity_700hPa)
    t_prob = fc.thunder_probability if thunder_prob is None else thunder_prob
    is_drizzle, _ = detect_drizzle_condition(fc, lat)
    fog_or_mist = _fog_or_mist_code(fc, lat)

    try:
        month = parse_local_dt(fc.forecast_time).month
    except Exception:
        month = 6
    is_cold_season = month in (11, 12, 1, 2)

    low_pct = clamp(fc.cloud_cover_low)
    mid_pct = clamp(fc.cloud_cover_mid)
    high_pct = clamp(fc.cloud_cover_high)
    dom_layer = _dominant_cloud_layer(fc, base_m, top_m)

    has_low_cloud_deck = low_pct >= 25.0 and base_m <= 850.0
    wind_kmh = _wind_in_kmh(fc.wind_speed_10m, fc.wind_unit)
    has_cufra_signal = (
        low_pct >= 25.0
        and (
            base_m <= 450.0
            or (wind_kmh >= 4.0 and base_m <= 900.0)
            or (0.04 <= lift <= 0.14 and fc.cape < 350.0 and base_m <= 900.0)
        )
    )

    low_stratus_regime = (
        low_pct >= 45.0
        and fc.cape < (450.0 if is_cold_season else 300.0)
        and fc.weather_code not in (95, 96, 99)
    )

    has_convective_cloud = (
        fc.weather_code in (95, 96, 99)
        or fc.cloud_cover >= 25.0
        or low_pct >= 15.0
        or mid_pct >= 25.0
    )

    is_cb = has_convective_cloud and (
        fc.weather_code in (95, 96, 99)
        or (
            fc.cape >= (1200.0 if is_cold_season else 850.0)
            and lift >= (0.18 if is_cold_season else 0.12)
            and top_m >= 7500.0
            and (rain_amt >= 0.2 or fc.relative_humidity_700hPa >= 72.0)
        )
        or (
            t_prob >= 75.0
            and fc.cape >= (800.0 if is_cold_season else 550.0)
            and top_m >= 7000.0
        )
    )
    is_cu_con = (
        not is_cb
        and not low_stratus_regime
        and has_convective_cloud
        and (
            (
                fc.cape >= (650.0 if is_cold_season else 420.0)
                and (lift >= 0.10 or rain_amt >= 0.5)
                and top_m >= 4500.0
            )
            or (
                fc.cape >= (500.0 if is_cold_season else 320.0)
                and lift >= 0.10
                and 300.0 <= base_m <= 1600.0
                and low_pct >= 40.0
                and fc.relative_humidity_850hPa >= 70.0
            )
            or (
                t_prob >= 60.0
                and fc.cape >= (500.0 if is_cold_season else 320.0)
                and lift >= 0.08
            )
        )
    )

    has_mid_cloud = (
        mid_pct >= 35.0
        or fc.relative_humidity_700hPa >= 75.0
        or (3000.0 <= top_m <= 7500.0 and (is_cb or is_cu_con))
    )
    mid_label = "As / Ac" if (fc.relative_humidity_700hPa >= 75.0 or has_rain or is_cb) else "Ac / As"
    high_thunder_certain = (
        fc.weather_code in (95, 96, 99)
        or (has_convective_cloud and t_prob >= 70.0 and (is_cb or is_cu_con))
    )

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
    elif has_convective_cloud and fc.cape >= (350.0 if is_cold_season else 200.0) and lift >= 0.07 and not low_stratus_regime:
        conv_alert = "Đối lưu vừa (Cu / Cumed — chú ý dòng thăng giáng)"
    else:
        conv_alert = "Ít đối lưu"

    if high_thunder_certain:
        if is_cb or t_prob >= 80.0:
            if has_mid_cloud:
                cloud_hint = f"Tổ hợp mây Cb + Cu con + tầng trung ({mid_label}) (dông mức cao)"
            else:
                cloud_hint = "Tổ hợp mây Cb + Cu con phát triển (dông mức cao)"
        else:
            if has_mid_cloud:
                cloud_hint = f"Tổ hợp mây Cu con + tầng trung ({mid_label}) (nguy cơ dông)"
            else:
                cloud_hint = "Tổ hợp mây Cu con phát triển (nguy cơ dông)"
    elif fog_or_mist:
        cloud_hint = "Sương mù (FG)" if fog_or_mist == "FG" else "Mù ẩm (BR)"
        if has_cufra_signal:
            cloud_hint += " kèm mây Cufra thấp"
        elif has_low_cloud_deck:
            cloud_hint += " kèm mây thấp"
        if fc.weather_code in (51, 53, 55, 56, 57):
            cloud_hint += " và tín hiệu mưa phùn"
        elif has_rain:
            cloud_hint += " kèm mưa tại điểm"
    elif dom_layer == "clear" or (fc.cloud_cover < 15.0 and low_pct < 15.0 and mid_pct < 15.0 and high_pct < 20.0):
        if not has_rain and spread <= 1.5 and fc.relative_humidity_2m >= 85.0:
            cloud_hint = "Ít mây / quang mây (ẩm cao)"
        else:
            cloud_hint = "Ít mây / quang mây"
    elif is_cb:
        cloud_hint = (
            f"Nghi mây Cb + mây trung ({mid_label})"
            if has_mid_cloud
            else "Nghi mây Cb (đối lưu sâu, thường kèm dông)"
        )
    elif is_cu_con:
        cloud_hint = (
            f"Nghi mây Cu con + mây trung ({mid_label})"
            if has_mid_cloud
            else "Nghi mây Cu con (phát triển đối lưu, thường kèm dông)"
        )
    elif has_rain and (
        (base_m <= 140.0 and low_pct >= 60.0 and fc.cloud_cover >= 75.0 and fc.relative_humidity_2m >= 88.0 and spread <= 2.0)
        or (base_m <= 140.0 and low_pct >= 70.0 and fc.relative_humidity_2m >= 90.0 and spread <= 1.6 and fc.visibility_m <= 4000.0)
    ):
        if is_drizzle:
            cloud_hint = "Nghi mây St mưa/phùn (chân mây thấp ~50–140m)"
        else:
            cloud_hint = "Nghi mây St mưa (chân mây thấp ~50–140m)"
    elif not has_rain and base_m <= 140.0 and low_pct >= 60.0:
        cloud_hint = (
            "Nghi mây Cufra / Sc thấp (chân mây thấp ~50–140m, không mưa)"
            if has_cufra_signal
            else "Nghi mây Sc thấp (chân mây thấp ~50–140m, không mưa)"
        )
    elif has_rain and ((base_m <= 250.0 and low_pct >= 35.0) or (base_m < 320.0 and low_pct >= 50.0)):
        if is_drizzle:
            cloud_hint = "Nghi mây St / Cufra thấp (có thể kèm mưa phùn nhẹ)"
        else:
            cloud_hint = "Nghi mây Cufra / St thấp (ảnh hưởng hạ cánh)"
    elif not has_rain and base_m < 320.0 and low_pct >= 35.0:
        cloud_hint = "Nghi mây Cufra / Sc thấp (ảnh hưởng hạ cánh, không mưa)"
    elif dom_layer == "low" and 300.0 <= base_m <= 850.0 and low_pct >= 45.0:
        if fc.cape >= (420.0 if is_cold_season else 260.0) and lift >= 0.08:
            cloud_hint = "Nghi mây Cu con (chân thấp, có thể kèm dông)"
        elif has_rain and (is_drizzle or (fc.relative_humidity_2m >= 86.0 and spread <= 2.2)):
            cloud_hint = "Nghi mây St / Sc thấp (ẩm cao, có thể mưa phùn)"
        elif has_rain and (is_cold_season or low_pct >= 70.0):
            cloud_hint = "Nghi mây Sc / St (tầng thấp, che phủ dày)"
        elif is_cold_season or low_pct >= 70.0:
            cloud_hint = (
                "Nghi mây Cufra / Sc thấp (không mưa)"
                if has_cufra_signal
                else "Nghi mây Sc (tầng thấp, che phủ dày, không mưa)"
            )
        else:
            cloud_hint = "Nghi mây Cu / Cufra (chân thấp)"
    elif dom_layer == "low" and base_m < 2500.0 and low_pct >= 40.0 and rain_amt >= 0.5 and (mid_pct >= 50.0 or top_m >= 5000.0):
        cloud_hint = "Nghi mây Ns (mây dày, mưa kéo dài)"
    elif dom_layer == "low" and 300.0 <= base_m < 2500.0 and low_pct >= 40.0 and top_m < 6200.0 and rain_amt < 0.2:
        if has_rain and is_drizzle:
            cloud_hint = "Nghi mây St / Sc thấp (ẩm cao, có thể mưa phùn rải rác)"
        else:
            cloud_hint = "Nghi mây Sc (tầng thấp, ít/không mưa)"
    elif dom_layer == "high" and high_pct >= 45.0 and top_m >= 6000.0 and low_pct < 35.0:
        cloud_hint = "Nghi mây cao (Ci / Cs / Cc)"
    elif dom_layer == "mid" and (mid_pct >= 45.0 or (3000.0 <= top_m < 6000.0)) and low_pct < 45.0 and top_m < 6000.0:
        if has_rain:
            cloud_hint = "Nghi mây As (tầng trung, mưa nhỏ/phùn)"
        elif fc.relative_humidity_700hPa >= 75.0:
            cloud_hint = "Nghi mây As (tầng trung ~3–6km)"
        else:
            cloud_hint = "Nghi mây Ac (tầng trung, ít khả năng mưa)"
    elif high_pct >= 45.0 and top_m >= 6000.0 and low_pct < 35.0:
        cloud_hint = "Nghi mây cao (Ci / Cs / Cc)"
    elif (mid_pct >= 45.0 or (3000.0 <= top_m < 6000.0)) and low_pct < 45.0 and top_m < 6000.0:
        if has_rain:
            cloud_hint = "Nghi mây As (tầng trung, mưa nhỏ/phùn)"
        elif fc.relative_humidity_700hPa >= 75.0:
            cloud_hint = "Nghi mây As (tầng trung ~3–6km)"
        else:
            cloud_hint = "Nghi mây Ac (tầng trung, ít khả năng mưa)"
    else:
        cloud_hint = "Mây hỗn hợp nhiều tầng"

    return _strip_st_when_dry(cloud_hint, has_rain), conv_alert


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
        and (fc.vertical_velocity_700hPa >= 0.07 or max(fc.precipitation, fc.rain, fc.showers) >= 0.8)
    )

    strong_hits = sum(
        1
        for fc in slice_forecasts
        if max(fc.precipitation, fc.rain, fc.showers) >= 2.5
        and (_wind_in_kmh(fc.wind_gusts_10m, fc.wind_unit) >= 38.0 or fc.relative_humidity_850hPa >= 85.0)
    )

    itcz_hits = sum(
        1
        for fc in slice_forecasts
        if fc.relative_humidity_850hPa >= 80.0
        and fc.relative_humidity_700hPa >= 70.0
        and fc.vertical_velocity_700hPa >= 0.12
        and (fc.cape >= 400.0 or max(fc.precipitation, fc.rain, fc.showers) >= 1.0)
    )
    itcz_active = itcz_hits >= 2 or (
        dominant_month in (4, 5, 6, 7, 8, 9, 10) and any(fc.cape >= 750.0 for fc in slice_forecasts)
    )

    fog_hits = sum(is_mist_or_fog_condition(fc, lat) for fc in slice_forecasts)

    se_s_sw_hits = sum(
        1
        for fc in slice_forecasts
        if (115.0 <= fc.wind_direction_10m <= 255.0)
        and (fc.relative_humidity_2m >= 72.0 or fc.relative_humidity_850hPa >= 70.0)
    )
    trough_hits = sum(
        1
        for fc in slice_forecasts
        if (fc.surface_pressure <= 1015.0)
        and not (335.0 <= fc.wind_direction_10m or fc.wind_direction_10m <= 45.0)
        and (
            fc.vertical_velocity_700hPa >= 0.03
            or fc.relative_humidity_700hPa >= 62.0
            or fc.relative_humidity_850hPa >= 74.0
            or max(fc.precipitation, fc.rain, fc.showers) >= 0.2
            or is_mist_or_fog_condition(fc, lat)
        )
    )
    low_pressure_retreat = (
        (p_delta <= -1.0 and (not pressures or max(pressures) < 1017.0))
        or (p_avg > 0 and p_avg <= 1013.5 and ne_ratio < 0.25 and (trough_hits >= 2 or se_s_sw_hits >= 2))
    )
    trough_active = (
        (trough_hits >= 3 and ne_ratio < 0.30)
        or (trough_hits >= 2 and se_s_sw_hits >= 2 and p_delta <= 0.5)
        or (low_pressure_retreat and trough_hits >= 2)
    )

    synoptic_found: List[str] = []
    main_system = "Trường áp suy yếu, hoàn lưu gió nhẹ"

    if trough_active and (zone in ("north_central", "central_highlands") or dominant_month in (10, 11, 12, 1, 2, 3, 4, 5)):
        trough_parts: List[str] = []
        if p_delta <= -1.0:
            trough_parts.append(f"áp giảm {p_delta:+.1f} hPa / áp cao suy yếu dịch Đông")
        elif p_avg > 0:
            trough_parts.append(f"áp TB ~{p_avg:.0f} hPa")
        if se_s_sw_hits >= 2:
            trough_parts.append(f"gió chuyển Đ–ĐN–N ({se_s_sw_hits} mốc)")
        if fog_hits >= 1:
            trough_parts.append(f"mù/sương sáng sớm ({fog_hits} mốc)")
        if not trough_parts:
            trough_parts.append(f"{trough_hits} mốc hội tụ/ẩm rìa rãnh")
        main_system = "Rãnh áp thấp / Rìa rãnh áp thấp"
        synoptic_found.append(f"{main_system} ({', '.join(trough_parts)})")

    if zone in ("north_central", "central_highlands") and dominant_month in (9, 10, 11, 12, 1, 2, 3, 4):
        ne_min = 0.25 if zone == "north_central" else 0.30
        p_high_min = 1015.0 if zone == "north_central" else 1014.0
        if (ne_ratio >= ne_min or (pressures and max(pressures) >= p_high_min)) and not (
            trough_active and p_delta <= -1.5 and ne_ratio < 0.35
        ):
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
        synoptic_found.append(f"Sương mù / mù ẩm giảm tầm nhìn ({fog_hits} mốc)")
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
        wet_list = [
            max(r["cold_surge_wet"], r.get("drizzle_hits", 0))
            for r in grp
            if max(r["cold_surge_wet"], r.get("drizzle_hits", 0)) >= 2
        ]
        if wet_list and "lệch Đông" not in main_sys:
            wet_txt = f"{wet_list[0]}" if len(wet_list) == 1 else f"{min(wet_list)}–{max(wet_list)}"
            extras.append(f"đới gió ĐB ẩm gây mây thấp/mưa phùn ({wet_txt} mốc)")

        e_list = [r["e_hits"] for r in grp if r["e_hits"] >= 2]
        if e_list and "Nhiễu động" not in main_sys:
            e_txt = f"{e_list[0]}" if len(e_list) == 1 else f"{min(e_list)}–{max(e_list)}"
            extras.append(f"kết hợp nhiễu động đới gió Đông ({e_txt} mốc ẩm/nâng/mưa)")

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
        has_rain = rain_val > 0.0
        vis_km = fc.visibility_m / 1000.0
        is_dz = getattr(fc, "drizzle_risk", False) or detect_drizzle_condition(fc, lat)[0]

        if fc.cloud_type_hint:
            cloud_hints.append(_strip_st_when_dry(fc.cloud_type_hint, has_rain))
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


def _filter_trace_rain(
    precipitation: float, rain: float, showers: float, humidity: float,
) -> tuple[float, float, float]:
    """Áp dụng cùng quy tắc mưa vết cho chân mây và lượng mưa hiển thị."""
    amount = max(precipitation, rain, showers)
    if amount >= 0.35:
        return precipitation, rain, showers
    if amount < 0.1:
        return 0.0, 0.0, 0.0

    scale = smooth_weight(humidity, 75.0, 90.0)
    return round(precipitation * scale, 2), round(rain * scale, 2), round(showers * scale, 2)


def parse_forecasts(data: Dict[str, Any]) -> List[HourlyForecast]:
    hourly = data["hourly"]
    times = hourly["time"]
    n_len = len(times)
    wind_unit = "ms" if data.get("hourly_units", {}).get("wind_speed_10m") == "m/s" else "kmh"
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
    vis_series = hourly.get("visibility") or []

    for i, forecast_time in enumerate(times):
        vis_val = safe_float(vis_series[i], math.nan) if i < len(vis_series) else math.nan
        if not math.isfinite(vis_val) or vis_val < 0:
            vis_val = math.nan
        temp_val = _extract_series_with_fallback(temp_series, i, default=25.0)
        dew_val = _extract_series_with_fallback(dew_series, i, default=min(temp_val - 2.0, 20.0))
        rh2_val = clamp(_extract_series_with_fallback(rh2_series, i, default=75.0))
        rh850_val = clamp(
            _extract_series_with_fallback(rh850_series, i, fallback_series=rh2_series, scale=0.88, default=rh2_val * 0.88)
        )
        rh700_val = clamp(
            _extract_series_with_fallback(rh700_series, i, fallback_series=rh2_series, scale=0.72, default=rh2_val * 0.72)
        )
        w700_val = _extract_series_with_fallback(w700_series, i, default=0.0)

        cloud_total = clamp(_extract_series_with_fallback(cloud_total_series, i, default=0.0))
        cloud_low = clamp(_extract_series_with_fallback(cloud_low_series, i, default=0.0))
        cloud_mid = clamp(_extract_series_with_fallback(hourly.get("cloud_cover_mid", [0.0] * n_len), i, default=0.0))
        cloud_high = clamp(_extract_series_with_fallback(hourly.get("cloud_cover_high", [0.0] * n_len), i, default=0.0))
        cape_val = max(0.0, _extract_series_with_fallback(cape_series, i, default=0.0))
        w_code = safe_int(wcode_series[i] if i < len(wcode_series) else 0)

        spread = max(0.1, temp_val - dew_val)
        espy_ft = (spread / 2.5) * 1000.0
        low_cloud_factor = 1.0 - 0.28 * smooth_weight(cloud_low, 40.0, 95.0)
        lift_factor = 1.0 - 0.15 * smooth_weight(w700_val, 0.05, 0.40)

        precipitation = max(0.0, _extract_series_with_fallback(hourly.get("precipitation", []), i))
        rain = max(0.0, _extract_series_with_fallback(hourly.get("rain", []), i))
        showers = max(0.0, _extract_series_with_fallback(hourly.get("showers", []), i))
        rain_for_cloud = max(_filter_trace_rain(precipitation, rain, showers, rh2_val))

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
        elif cloud_low < 25.0 and cloud_mid < 45.0 and cloud_high < 45.0:
            sparse_base_ft = max(espy_ft, 3200.0 + 2500.0 * (1.0 - smooth_weight(cloud_total, 5.0, 35.0)))
            cloud_base_ft = round(clamp(sparse_base_ft, 2500.0, 12000.0), 0)
            cloud_top_ft = round(clamp(cloud_base_ft + 1800.0 + cloud_total * 20.0, 4500.0, 16000.0), 0)
        else:
            has_nontrace_rain = rain_for_cloud >= 0.35
            has_st_rain = has_nontrace_rain and (
                cloud_low >= 35.0 or (cloud_total >= 55.0 and cloud_low >= 20.0)
            )
            rain_base_factor = 1.0 - 0.40 * smooth_weight(rain_for_cloud, 0.0, 3.0)
            est_base = espy_ft * low_cloud_factor * lift_factor * rain_base_factor

            if cloud_low >= 65.0 and rh850_val >= 75.0:
                max_sc_base = 2400.0 if temp_val >= 22.0 else 1800.0
                est_base = min(est_base, max_sc_base)
            elif cloud_low >= 45.0 and rh850_val >= 72.0:
                est_base = min(est_base, 3600.0)

            cloud_base_ft = round(clamp(est_base, 164.0 if has_st_rain else 200.0, 25000.0), 0)
            if has_st_rain:
                cloud_base_ft = round(clamp(cloud_base_ft, 164.0, 492.0), 0)
            elif has_nontrace_rain:
                cloud_base_ft = round(clamp(cloud_base_ft, 200.0, 2200.0), 0)

            convective_boost = 1.0 + 0.30 * (1.0 if w_code in (95, 96, 99) else 0.0)
            mid_lift_ft = 4200.0 * smooth_weight(cloud_mid, 50.0, 90.0) if (cloud_low >= 35.0 and rh700_val >= 65.0) else 0.0
            high_lift_ft = 8000.0 * smooth_weight(cloud_high, 55.0, 92.0) if (cloud_low >= 35.0 or cloud_mid >= 45.0) else 0.0
            conv_dyn_w = smooth_weight(w700_val, 0.03, 0.22) * smooth_weight(rh700_val, 55.0, 82.0)
            conv_lift_ft = 11000.0 * smooth_weight(cape_val, 550.0, 2200.0) * (0.25 + 0.75 * conv_dyn_w)
            thickness = (
                1800.0
                + cloud_total * 22.0
                + min(cape_val, 1500.0) * 0.45
                + mid_lift_ft
                + high_lift_ft
                + conv_lift_ft
            ) * convective_boost
            cloud_top_ft = round(clamp(cloud_base_ft + max(1500.0, thickness), 1500.0, 42000.0), 0)

        forecasts.append(
            HourlyForecast(
                forecast_time=str(forecast_time),
                temperature_2m=temp_val,
                relative_humidity_2m=rh2_val,
                dew_point_2m=dew_val,
                precipitation_probability_model=clamp(
                    _extract_series_with_fallback(hourly.get("precipitation_probability", [0.0] * n_len), i, default=0.0)
                ),
                precipitation=precipitation,
                rain=rain,
                showers=showers,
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
                wind_unit=wind_unit,
            )
        )
    return forecasts


def _fog_trend_strength(hours: List[HourlyForecast], terrain: str) -> float:
    """Tín hiệu sương phát triển từ ba giờ dự báo liên tiếp trong cùng chuỗi."""
    if len(hours) != 3 or any(f.visibility_raw is None or not math.isfinite(f.visibility_raw) for f in hours):
        return 0.0
    first, middle, last = hours
    times = [parse_local_dt(fc.forecast_time) for fc in hours]
    if any(b - a != timedelta(hours=1) for a, b in zip(times, times[1:])):
        return 0.0
    spreads = [dewpoint_spread(fc.temperature_2m, fc.dew_point_2m) for fc in hours]
    # Loại xu thế tan sương hoặc giờ bị giảm tầm nhìn chủ yếu do mưa.
    if (spreads[-1] > spreads[1] + 0.2 or last.visibility_raw > middle.visibility_raw + 500
            or any(max(fc.precipitation, fc.rain, fc.showers) >= 0.2 for fc in hours)):
        return 0.0
    wet = (1.0 - smooth_weight(spreads[-1], 0.3, 1.3)) * smooth_weight(
        min(middle.relative_humidity_2m, last.relative_humidity_2m), 90.0, 98.0
    )
    if all(fc.weather_code in (45, 48) for fc in hours):
        return wet

    winds = [_wind_in_kmh(fc.wind_speed_10m, fc.wind_unit) for fc in hours]
    visibility_drop = smooth_weight(first.visibility_raw - last.visibility_raw, 300.0, 2500.0)
    if terrain == "coastal":
        # Gió bền hướng là chỉ dấu hỗ trợ khi thiếu nhiệt độ mặt biển.
        turns = [abs((b.wind_direction_10m - a.wind_direction_10m + 180) % 360 - 180)
                 for a, b in zip(hours, hours[1:])]
        advection = (smooth_weight(min(winds), 3.0, 9.0)
                     * (1.0 - smooth_weight(max(turns), 25.0, 75.0))
                     * smooth_weight(last.cloud_cover_low, 45.0, 85.0)
                     * visibility_drop)
    else:
        advection = 0.0
    radiation = 0.0
    if times[-1].hour >= 19 or times[-1].hour <= 7:
        radiation = (smooth_weight(first.temperature_2m - last.temperature_2m, 0.2, 1.5)
                     * smooth_weight(spreads[0] - spreads[-1], 0.1, 1.0)
                     * (1.0 - smooth_weight(max(winds), 7.0, 17.0))
                     * (1.0 - smooth_weight(max(fc.cloud_cover for fc in hours), 35.0, 75.0))
                     * visibility_drop)
    return wet * max(radiation, advection)


def calibrate_visibility_and_wind(
    fc: HourlyForecast, airport_cfg: Dict[str, Any], wind_unit: str | None = None,
    *, fog_trend: float = 0.0,
) -> None:
    dt = parse_local_dt(fc.forecast_time)
    hour = dt.hour
    month = dt.month
    terrain = airport_cfg.get("terrain", "delta")
    fog_bias_m = float(airport_cfg.get("fog_bias_km", 0.0)) * 1000.0
    wind_cap_kmh = float(airport_cfg.get("wind_cap_kmh", 6.0))

    is_nom_season = terrain in ("valley_basin", "delta") and (2 <= month <= 4)
    is_dry_season = month in (11, 12, 1)

    evening_in = (1.0 - smooth_weight(hour, 19.0, 22.0)) if hour >= 19 else 0.0
    morning_out = (1.0 - smooth_weight(hour, 5.0, 8.0)) if hour <= 8 else 0.0
    night_w = max(evening_in, morning_out)
    rh_w = smooth_weight(fc.relative_humidity_2m, 80.0, 95.0)
    fc.wind_unit = wind_unit or fc.wind_unit
    wind_kmh = _wind_in_kmh(fc.wind_speed_10m, fc.wind_unit)
    gust_kmh = _wind_in_kmh(fc.wind_gusts_10m, fc.wind_unit)
    no_strong_gust = 1.0 - smooth_weight(gust_kmh, 25.0, 40.0)
    calm_w = night_w * rh_w * no_strong_gust * (1.2 if is_nom_season else 1.0)
    if calm_w > 0.05 and not fc.mos_values:
        blend_factor = min(calm_w, 0.85)
        blended_cap = wind_kmh * (1.0 - blend_factor) + min(wind_kmh, wind_cap_kmh) * blend_factor
        fc.wind_speed_10m = _wind_from_kmh(round(blended_cap, 2), fc.wind_unit)

    if fc.visibility_raw is None or not math.isfinite(fc.visibility_raw):
        return
    vis = fc.visibility_raw
    spread = dewpoint_spread(fc.temperature_2m, fc.dew_point_2m)
    rain_amount = max(fc.precipitation, fc.rain, fc.showers)
    saturation_weight = (
        (1.0 - smooth_weight(spread, 0.6, 2.2))
        * smooth_weight(fc.relative_humidity_2m, 82.0, 96.0)
    )

    day_w = smooth_weight(hour, 6.0, 9.0) * (1.0 - smooth_weight(hour, 16.5, 19.0))
    dry_w = 1.0 - smooth_weight(fc.relative_humidity_2m, 80.0, 90.0)
    rain_suppression = 1.0 - smooth_weight(rain_amount, 0.2, 1.0)
    day_clear_w = day_w * dry_w * rain_suppression

    if day_clear_w > 0.05:
        min_clear_vis = 12000.0 if is_dry_season else 10000.0
        target_vis = max(vis, min_clear_vis)
        vis = vis * (1.0 - day_clear_w) + target_vis * day_clear_w

    model_fog = fc.weather_code in (45, 48)
    if rain_amount < 0.3 or model_fog:
        night_fog_weight = max(1.0 - smooth_weight(hour, 6.0, 9.0), smooth_weight(hour, 19.0, 22.0))
        radiation_support = (
            night_fog_weight
            * (1.0 - smooth_weight(wind_kmh, 8.0, 22.0))
            * no_strong_gust
            * (1.0 - smooth_weight(fc.cloud_cover, 30.0, 75.0))
        )
        raw_visibility_support = 1.0 - smooth_weight(fc.visibility_raw, 1000.0, 5000.0)
        fog_support = 1.0 if model_fog else max(radiation_support, raw_visibility_support, fog_trend)
        fog_risk_w = saturation_weight * fog_support
        if terrain == "valley_basin":
            fog_risk_w *= 1.25 if is_nom_season else 1.10
        elif terrain == "highland":
            fog_risk_w *= 1.15
        fog_risk_w = clamp(fog_risk_w, 0.0, 1.0)

        if fog_risk_w > 0.05:
            vis = min(vis, fc.visibility_raw)
            fog_target = min(vis, max(800.0, min(vis, 4500.0) + fog_bias_m))
            # Chuyển dần sang mốc 800 m sẵn có khi xu thế mạnh và gần bão hòa.
            fog_target -= fog_trend * max(0.0, fog_target - 800.0)
            vis = vis * (1.0 - fog_risk_w) + fog_target * fog_risk_w
        else:
            clear_boost_w = smooth_weight(spread, 2.5, 7.0) * dry_w
            boost_m = (4200.0 if is_dry_season else 2800.0) if terrain in ("valley_basin", "delta") else 1800.0
            vis += boost_m * clear_boost_w

    base_m = fc.estimated_cloud_base_ft * 0.3048
    if 0.0 < base_m < 500.0 and fc.cloud_cover_low > 50.0:
        model_drizzle = fc.weather_code in (51, 53, 55, 56, 57)
        lat = float(airport_cfg.get("lat", 20.0))
        drizzle_signal = model_drizzle or detect_drizzle_condition(
            fc, lat=lat, visibility_m=fc.visibility_raw,
        )[0]
        if drizzle_signal:
            cloud_weight = smooth_weight(fc.cloud_cover_low, 50.0, 85.0)
            base_weight = 1.0 - smooth_weight(base_m, 150.0, 500.0)
            # Ước lượng riêng từ tầm nhìn gốc để tránh cộng dồn mức giảm do sương.
            target_m = 2000.0 if model_drizzle else 3000.0
            weight = 0.90 * cloud_weight * base_weight * saturation_weight
            if weight > 0.0:
                drizzle_vis = fc.visibility_raw - weight * max(0.0, fc.visibility_raw - target_m)
                vis = min(vis, drizzle_vis)

    fc.visibility_m = clamp(vis, 0.0, 35000.0)


def process_forecast_models(
    forecasts: List[HourlyForecast],
    wind_unit: str | None = None,
    airport_cfg: Dict[str, Any] | None = None,
    vvtx_hours: dict | None = None,
    low_hours: dict | None = None,
    context_quality: dict | None = None,
) -> List[HourlyForecast]:
    cfg = airport_cfg or {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 6.0, "lat": 20.0}
    terrain = cfg.get("terrain", "delta")
    lat = float(cfg.get("lat", 20.0))

    # Đọc gió gốc trước khi hiệu chỉnh gió tại từng giờ.
    if wind_unit is not None:
        for fc in forecasts:
            fc.wind_unit = wind_unit
    def context_ok(row):
        return context_quality is None or context_quality.get(row.forecast_time, False)
    def trend_for(i):
        rows = forecasts[max(0, i-2):i+1]
        return _fog_trend_strength(rows, terrain) if all(context_ok(r) for r in rows) else 0.0
    trends = [trend_for(i) for i in range(len(forecasts))]
    # Đọc các mốc nền trước khi lọc mưa và hiệu chỉnh gió.
    wet_hours = set()
    if cfg.get("code") == "VVTX":
        for row in forecasts:
            if (context_ok(row) and row.visibility_raw is not None and 0 <= row.visibility_raw <= 2000
                    and row.weather_code in (51, 53, 55, 56, 57, 61)
                    and row.relative_humidity_2m >= 90
                    and dewpoint_spread(row.temperature_2m, row.dew_point_2m) <= 1.6
                    and row.cloud_cover_low >= 80
                    and _wind_in_kmh(row.wind_speed_10m, row.wind_unit) <= 10):
                wet_hours.add(parse_local_dt(row.forecast_time))
    for fc, trend in zip(forecasts, trends):
        if context_ok(fc):
            calibrate_visibility_and_wind(fc, cfg, wind_unit, fog_trend=trend)
        fc.station_calibrated = False
        if cfg.get("code") in _LOCAL_VIS_CODES:
            fc.visibility_station = cfg["code"]
            fc.vvtx_site = cfg["code"] == "VVTX"
            estimate = (vvtx_hours or {}).get(parse_local_dt(fc.forecast_time))
            fc.station_calibrated = estimate is not None
            fc.vvtx_calibrated = fc.vvtx_site and fc.station_calibrated
            if estimate is not None:
                fc.visibility_m = estimate
                fc.vis_source = "MOS" if fc.mos_visibility else (
                    "IFS + METAR" if cfg["code"] in LOCAL_CODES else "IFS")
        # VVTX: giữ tín hiệu thấp cùng giờ của Best Match khi có bằng chứng
        # mưa phùn và ẩm. Không gán tầm nhìn thấp chỉ từ mã thời tiết.
        if (fc.vvtx_calibrated and fc.visibility_raw is not None
                and 0 <= fc.visibility_raw < 1000 <= fc.visibility_m
                and fc.relative_humidity_2m >= 95
                and dewpoint_spread(fc.temperature_2m, fc.dew_point_2m) <= 0.8
                and fc.cloud_cover_low >= 80
                and fc.weather_code in (0,1,2,3,45,48,51,53,55,56,57)
                and (fc.weather_code in (51,53,55,56,57) or
                     detect_drizzle_condition(fc,lat,visibility_m=fc.visibility_raw)[0])):
            fc.visibility_m = fc.visibility_raw
            fc.vis_source = "Best Match · mưa phùn, IFS ≥1 km"
            fc.vvtx_calibrated = fc.station_calibrated = False
        elif (fc.vvtx_calibrated and fc.visibility_raw is not None
              and 0 <= fc.visibility_raw <= 1000 <= fc.visibility_m and fc.visibility_raw < fc.visibility_m
              and parse_local_dt(fc.forecast_time) in wet_hours
              and parse_local_dt(fc.forecast_time)-timedelta(hours=1) in wet_hours):
            fc.visibility_m = fc.visibility_raw
            fc.vis_source = "Best Match · mưa và tầm nhìn thấp 2 giờ"
            fc.vvtx_calibrated = fc.station_calibrated = False
        # Nếu thiếu ước lượng trạm theo giờ, bảo toàn tín hiệu tầm nhìn
        # thấp của nguồn nền như ở các sân bay không có mô hình trạm.
        if not fc.station_calibrated and fc.visibility_raw is not None and 0 <= fc.visibility_raw < 5000:
            fc.visibility_m = min(fc.visibility_m, fc.visibility_raw)


        low = (low_hours or {}).get(parse_local_dt(fc.forecast_time))
        if low and (not math.isfinite(fc.visibility_m) or low[0] < fc.visibility_m):
            fc.visibility_m, fc.vis_source = low
            fc.vvtx_calibrated = fc.station_calibrated = fc.mos_visibility = False

        fc.precipitation, fc.rain, fc.showers = _filter_trace_rain(
            fc.precipitation, fc.rain, fc.showers, fc.relative_humidity_2m,
        )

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

        wind_kmh = _wind_in_kmh(fc.wind_speed_10m, fc.wind_unit)
        if 30 <= fc.wind_direction_10m <= 130 and wind_kmh >= 5:
            moisture += 5.0 * smooth_weight(wind_kmh, 5.0, 18.0)
        elif 200 <= fc.wind_direction_10m <= 260 and spread > 3.5:
            moisture -= 8.0 * smooth_weight(spread, 3.5, 8.0)

        fc.moisture_score = clamp(moisture)

        fc.cloud_score = clamp(
            0.50 * fc.cloud_cover_low + 0.35 * fc.cloud_cover_mid + 0.15 * fc.cloud_cover_high
        )

        rain_amount = max(fc.precipitation, fc.rain, fc.showers)
        has_rain = rain_amount > 0.0
        amount_score = clamp(100.0 * (1.0 - math.exp(-rain_amount / 2.0)))
        model_pop_raw = clamp(fc.precipitation_probability_model)
        model_pop = clamp(model_pop_raw * seasonal_pop_boost)
        fc.model_rain_score = clamp(0.65 * model_pop + 0.35 * amount_score)

        cape_score = normalize(fc.cape, 100.0, 2200.0)
        daytime_factor = 1.10 if 11 <= hour <= 18 else (0.80 if hour <= 6 or hour >= 21 else 1.0)
        seasonal_factor = (
            1.20 if month in (5, 6, 7, 8, 9) else (0.60 if month in (11, 12, 1, 2) else 0.90)
        )
        fc.instability_score = clamp(cape_score * daytime_factor * seasonal_factor)
        lift_up = max(0.0, fc.vertical_velocity_700hPa)
        fc.lifting_score = clamp(lift_up * 100.0)

        subcloud_wet = (
            0.55 * smooth_weight(fc.relative_humidity_850hPa, 55.0, 88.0)
            + 0.45 * (1.0 - smooth_weight(spread, 1.5, 6.5))
        )
        low_level_moist = (
            0.55 * smooth_weight(fc.relative_humidity_2m, 84.0, 96.0)
            + 0.45 * (1.0 - smooth_weight(spread, 0.4, 2.0))
        )
        mid_moist_w = smooth_weight(fc.relative_humidity_700hPa, 55.0, 82.0)
        low_moist_w = smooth_weight(fc.relative_humidity_850hPa, 60.0, 86.0)
        lift_support_w = smooth_weight(lift_up, 0.03, 0.22)
        conv_trigger_w = clamp(
            0.40 * lift_support_w + 0.35 * mid_moist_w + 0.25 * low_moist_w,
            0.0,
            1.0,
        )

        is_drizzle_raw, drizzle_note = detect_drizzle_condition(fc, lat=lat)
        is_drizzle = is_drizzle_raw and rain_amount < 0.35
        fc.drizzle_risk = is_drizzle

        rain_amount_contrib = 0.72 * min(rain_amount, 5.0) + 0.14 * amount_score
        conv_rain_contrib = 0.0026 * fc.instability_score * subcloud_wet + 0.22 * conv_trigger_w
        drizzle_contrib = (0.85 * low_level_moist * smooth_weight(fc.cloud_cover_low, 40.0, 85.0)) if is_drizzle else 0.0

        z = (
            -4.20
            + 0.028 * model_pop
            + 0.015 * fc.moisture_score
            + 0.009 * fc.cloud_score
            + 0.010 * fc.model_rain_score
            + conv_rain_contrib
            + 0.0028 * fc.lifting_score
            + rain_amount_contrib
            + drizzle_contrib
            - 0.060 * max(spread - 3.0, 0.0)
        )
        prob = sigmoid(z) * 100.0

        thunder_weather_code = fc.weather_code in (95, 96, 99)
        is_cold_season = month in (11, 12, 1, 2)
        effective_cape = fc.cape * (0.55 if is_cold_season else 1.0) * (0.35 + 0.65 * conv_trigger_w)

        has_conv_cloud_support = (
            thunder_weather_code
            or fc.cloud_cover >= 25.0
            or fc.cloud_cover_low >= 15.0
            or fc.cloud_cover_mid >= 25.0
            or rain_amount >= 0.2
        )

        thunder_z = (
            -7.60
            + 0.00175 * effective_cape
            + 0.007 * model_pop
            + 0.28 * min(rain_amount, 4.0)
            + 0.004 * fc.moisture_score
            + 0.006 * fc.lifting_score
            + (2.35 if thunder_weather_code else 0.0)
            - (0.85 if is_cold_season and not thunder_weather_code else 0.0)
        )
        thunder_prob = sigmoid(thunder_z) * 100.0

        cape_damp = 0.20 + 0.80 * smooth_weight(effective_cape, 300.0, 1000.0)
        if not thunder_weather_code:
            thunder_prob = min(thunder_prob, thunder_prob * cape_damp + (6.0 * (1.0 - cape_damp)))
            if lift_up < 0.04 and rain_amount < 0.2:
                thunder_prob = min(thunder_prob, 22.0 if is_cold_season else 35.0)
            if fc.relative_humidity_700hPa < 55.0 and rain_amount < 0.2:
                thunder_prob = min(thunder_prob, 25.0)
            if not has_conv_cloud_support:
                cloud_scale = smooth_weight(max(fc.cloud_cover, fc.cloud_cover_low, fc.cloud_cover_mid), 5.0, 25.0)
                thunder_prob = min(thunder_prob * (0.10 + 0.90 * cloud_scale), 8.0 if is_cold_season else 12.0)

        if thunder_weather_code:
            thunder_prob = max(thunder_prob, 68.0)
        elif (
            has_conv_cloud_support
            and fc.cape >= (1200.0 if is_cold_season else 850.0)
            and lift_up >= (0.14 if is_cold_season else 0.10)
            and fc.relative_humidity_700hPa >= 65.0
        ):
            thunder_prob = max(thunder_prob, 62.0)
        elif (
            has_conv_cloud_support
            and fc.cape >= (650.0 if is_cold_season else 480.0)
            and lift_up >= 0.09
            and (rain_amount >= 0.2 or fc.relative_humidity_700hPa >= 68.0)
        ):
            thunder_prob = max(thunder_prob, 35.0)
        thunder_prob = round(clamp(thunder_prob), 1)

        raw_cloud_hint, fc.convection_alert = classify_cloud_and_convection(
            fc, thunder_prob=thunder_prob, lat=lat
        )
        fc.cloud_type_hint = _strip_st_when_dry(raw_cloud_hint, has_rain)
        fc.thunder_probability = thunder_prob

        if rain_amount < 0.1:
            dry_air_cap = 26.0 + 34.0 * smooth_weight(fc.relative_humidity_850hPa, 50.0, 85.0)
            low_cloud_cap = 22.0 + 43.0 * smooth_weight(fc.cloud_score, 20.0, 75.0)
            dry_conv_factor = 0.65 + 0.35 * subcloud_wet
            cap_limit = max(dry_air_cap, low_cloud_cap)

            if "Nghi mây Ac" in fc.cloud_type_hint:
                cap_limit = min(cap_limit, 18.0)
            elif "Nghi mây cao" in fc.cloud_type_hint and fc.cloud_cover_low < 20.0:
                cap_limit = min(cap_limit, 12.0)
            elif "Cb" in fc.cloud_type_hint or "Cu con" in fc.cloud_type_hint or thunder_prob >= 40.0:
                conv_pop_cap = 28.0 + 42.0 * subcloud_wet
                cap_limit = max(cap_limit, conv_pop_cap)
            elif is_drizzle:
                cap_limit = max(cap_limit, 38.0 + 22.0 * low_level_moist)

            prob = min(prob, cap_limit * dry_conv_factor)

        if rain_amount >= 0.5 and model_pop >= 50:
            prob = max(prob, 55.0)
        elif rain_amount >= 1.0:
            prob = max(prob, 60.0)

        if is_drizzle:
            drizzle_floor = 35.0 + 20.0 * low_level_moist
            prob = max(prob, drizzle_floor)

        if cfg.get("code") == "VVTX" and fc.mos_values:
            local = fc.mos_values.get("vvtx_cloud_rain")
            if local:
                # Chỉ hiệu chỉnh chân mây đã dự báo, không hạ trần mây
                # BKN/OVC hay thay đổi loại mây và không nâng đáy mây thấp.
                if (1000 <= fc.estimated_cloud_base_ft < 7500
                        and fc.cloud_cover >= 10 and fc.visibility_m is not None
                        and fc.visibility_m >= 1000):
                    base = (fc.estimated_cloud_base_ft + local["base"])/2
                    fc.estimated_cloud_base_ft = round(min(base,fc.estimated_cloud_top_ft))
                # METAR ghi nhận mưa tại mốc quan trắc, khác tích lũy một giờ.
                # Giữ dự báo gốc cho mưa lớn và dông.
                if rain_amount < 1 and fc.weather_code not in (95,96,99):
                    prob = .5 * round(clamp(prob),1) + 50 * local["wet"]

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
            f"Open-Meteo (v4.41.0) — {drizzle_note}" if is_drizzle else "Open-Meteo (v4.41.0)"
        )

    return forecasts


def _wind_meridional_u_v(speed: float, direction_deg: float) -> tuple[float, float]:
    rad = math.radians(direction_deg % 360.0)
    u = -speed * math.sin(rad)
    v = -speed * math.cos(rad)
    return u, v


def _score_trough_at_point(
    fc: HourlyForecast,
    prev_fc: HourlyForecast | None = None,
    next_fc: HourlyForecast | None = None,
) -> Dict[str, Any]:
    p = fc.surface_pressure if fc.surface_pressure > 0 else 1013.0
    p_north = prev_fc.surface_pressure if (prev_fc and prev_fc.surface_pressure > 0) else p
    p_south = next_fc.surface_pressure if (next_fc and next_fc.surface_pressure > 0) else p
    p_neighbor_avg = 0.5 * (p_north + p_south)

    pressure_trough_anom = max(0.0, p_neighbor_avg - p)
    pressure_low_w = 1.0 - smooth_weight(p, 1011.0, 1016.5)
    pressure_anom_w = smooth_weight(pressure_trough_anom, 0.25, 2.2)

    u_cur, v_cur = _wind_meridional_u_v(
        _wind_in_kmh(fc.wind_speed_10m, fc.wind_unit), fc.wind_direction_10m
    )
    conv_score = 0.0
    wind_shift_note = ""
    if prev_fc is not None and next_fc is not None:
        _, v_n = _wind_meridional_u_v(
            _wind_in_kmh(prev_fc.wind_speed_10m, prev_fc.wind_unit), prev_fc.wind_direction_10m
        )
        _, v_s = _wind_meridional_u_v(
            _wind_in_kmh(next_fc.wind_speed_10m, next_fc.wind_unit), next_fc.wind_direction_10m
        )
        meridional_conv = v_s - v_n
        if meridional_conv > 0.35:
            conv_score += clamp(meridional_conv * 9.0, 0.0, 35.0)
        n_has_north = (315.0 <= prev_fc.wind_direction_10m or prev_fc.wind_direction_10m <= 65.0)
        s_has_south_or_se = (95.0 <= next_fc.wind_direction_10m <= 255.0)
        cur_not_pure_ne = not (335.0 <= fc.wind_direction_10m or fc.wind_direction_10m <= 45.0)
        if n_has_north and s_has_south_or_se and cur_not_pure_ne:
            conv_score += 22.0
            wind_shift_note = f"đổi gió {prev_fc.wind_direction_10m:.0f}°->{fc.wind_direction_10m:.0f}°->{next_fc.wind_direction_10m:.0f}°"

    lift_w = smooth_weight(fc.vertical_velocity_700hPa, 0.02, 0.18)
    moist_w = 0.5 * smooth_weight(fc.relative_humidity_850hPa, 68.0, 90.0) + 0.5 * smooth_weight(
        fc.relative_humidity_700hPa, 60.0, 85.0
    )
    rain_val = max(fc.precipitation, fc.rain, fc.showers)
    rain_w = smooth_weight(rain_val, 0.1, 2.0)

    total_score = clamp(
        35.0 * pressure_anom_w
        + 20.0 * pressure_low_w
        + conv_score
        + 15.0 * lift_w
        + 10.0 * moist_w
        + 5.0 * rain_w
    )

    return {
        "score": round(total_score, 1),
        "pressure": round(p, 1),
        "pressure_anom": round(pressure_trough_anom, 2),
        "wind_dir": round(fc.wind_direction_10m, 0),
        "wind_speed": round(fc.wind_speed_10m, 1),
        "wind_unit": "m/s" if fc.wind_unit in ("ms", "m/s") else "km/h",
        "w700": round(fc.vertical_velocity_700hPa, 3),
        "rh850": round(fc.relative_humidity_850hPa, 0),
        "rh700": round(fc.relative_humidity_700hPa, 0),
        "rain_mm": round(rain_val, 1),
        "u_wind": round(_wind_from_kmh(u_cur, fc.wind_unit), 2),
        "v_wind": round(_wind_from_kmh(v_cur, fc.wind_unit), 2),
        "wind_shift": wind_shift_note,
    }


def _select_coherent_trough_band(
    valid_profiles: List[Dict[str, Any]],
    score_threshold: float,
    lat_step: float,
) -> tuple[List[Dict[str, Any]], float | None, str]:
    if not valid_profiles:
        return [], None, "Không có dữ liệu"

    peak_item = max(valid_profiles, key=lambda item: item["score"])
    peak_idx = valid_profiles.index(peak_item)

    if peak_item["score"] < score_threshold and peak_item["score"] < 32.0:
        return [], None, "Thấp"

    min_keep = max(32.0, score_threshold - 6.0)
    max_gap_lat = max(2.6, abs(float(lat_step)) * 1.35)

    cluster: List[Dict[str, Any]] = [peak_item]
    step_dir = -1 if len(valid_profiles) > 1 and valid_profiles[0]["lat"] > valid_profiles[-1]["lat"] else 1

    north_idx = peak_idx + step_dir
    while 0 <= north_idx < len(valid_profiles):
        cand = valid_profiles[north_idx]
        ref = cluster[-1]
        if abs(cand["lat"] - ref["lat"]) <= max_gap_lat and cand["score"] >= min_keep:
            cluster.append(cand)
            north_idx += step_dir
        else:
            break

    south_idx = peak_idx - step_dir
    while 0 <= south_idx < len(valid_profiles):
        cand = valid_profiles[south_idx]
        ref = cluster[0]
        if abs(ref["lat"] - cand["lat"]) <= max_gap_lat and cand["score"] >= min_keep:
            cluster.insert(0, cand)
            south_idx -= step_dir
        else:
            break

    weight_sum = sum(max(0.1, item["score"] - 20.0) for item in cluster)
    axis_lat = round(
        sum(item["lat"] * max(0.1, item["score"] - 20.0) for item in cluster) / weight_sum,
        2,
    )

    peak_sc = peak_item["score"]
    if peak_sc >= 65.0 and len(cluster) >= 2:
        conf = "Cao"
    elif peak_sc >= score_threshold:
        conf = "Trung bình"
    else:
        conf = "Thấp (tín hiệu yếu/rìa)"

    return cluster, axis_lat, conf


def scan_trough_latitude_band(
    lon: float = 105.8,
    lat_start: float = 28.0,
    lat_end: float = 6.0,
    lat_step: float = 2.0,
    target_time_iso: str | None = None,
    wind_unit: str = "kmh",
    score_threshold: float = 42.0,
    *,
    point_inputs: dict,
) -> Dict[str, Any]:
    if lat_step <= 0:
        raise ValueError("lat_step phải > 0")

    lats: List[float] = []
    cur_lat = float(lat_start)
    direction = -1.0 if lat_start >= lat_end else 1.0
    step_signed = direction * abs(float(lat_step))
    while (direction < 0 and cur_lat >= lat_end - 1e-9) or (direction > 0 and cur_lat <= lat_end + 1e-9):
        lats.append(round(cur_lat, 2))
        cur_lat += step_signed

    if not lats:
        return {
            "lon": lon,
            "lat_band": None,
            "lat_band_text": "Không xác định được dải vĩ độ rãnh áp thấp",
            "peak_lat": None,
            "axis_lat": None,
            "confidence": "Không có",
            "profiles": [],
        }

    point_forecasts: List[tuple[float, HourlyForecast | None]] = []
    matched_time = target_time_iso
    for lat_val in lats:
        try:
            raw = point_inputs.get(lat_val)
            fcs = parse_forecasts(raw) if raw and "hourly" in raw else []
        except Exception:
            fcs = []

        chosen: HourlyForecast | None = None
        if fcs:
            if matched_time:
                chosen = next((item for item in fcs if item.forecast_time == matched_time), None)
                if chosen is None:
                    target_dt = parse_local_dt(matched_time)
                    chosen = min(
                        fcs,
                        key=lambda item: abs((parse_local_dt(item.forecast_time) - target_dt).total_seconds()),
                    )
            else:
                chosen = fcs[0]
                matched_time = chosen.forecast_time

        point_forecasts.append((lat_val, convert_forecast_wind(chosen, wind_unit) if chosen else None))

    profiles: List[Dict[str, Any]] = []
    for idx, (lat_val, fc) in enumerate(point_forecasts):
        if fc is None:
            profiles.append({"lat": lat_val, "score": 0.0, "available": False})
            continue
        prev_fc = point_forecasts[idx - 1][1] if idx > 0 else None
        next_fc = point_forecasts[idx + 1][1] if idx + 1 < len(point_forecasts) else None
        info = _score_trough_at_point(fc, prev_fc=prev_fc, next_fc=next_fc)
        info["lat"] = lat_val
        info["forecast_time"] = fc.forecast_time
        info["available"] = True
        profiles.append(info)

    valid_profiles = [p for p in profiles if p.get("available")]
    if not valid_profiles:
        return {
            "lon": lon,
            "forecast_time": matched_time,
            "lat_band": None,
            "lat_band_text": "Không có dữ liệu tại các điểm tọa độ quét",
            "peak_lat": None,
            "axis_lat": None,
            "confidence": "Không có",
            "profiles": profiles,
        }

    peak_item = max(valid_profiles, key=lambda item: item["score"])
    active_items, axis_lat, confidence = _select_coherent_trough_band(
        valid_profiles=valid_profiles,
        score_threshold=score_threshold,
        lat_step=lat_step,
    )

    if active_items:
        active_lats = [p["lat"] for p in active_items]
        lat_high = max(active_lats)
        lat_low = min(active_lats)
        if abs(lat_high - lat_low) < 1e-6:
            band_txt = f"~{lat_high:.1f}°N (trục ước lượng ~{axis_lat:.1f}°N, kinh tuyến {lon:.1f}°E)"
        else:
            band_txt = f"{lat_low:.1f}°N – {lat_high:.1f}°N (trục ~{axis_lat:.1f}°N, kinh tuyến {lon:.1f}°E)"
        lat_band: tuple[float, float] | None = (lat_high, lat_low)
    else:
        lat_band = None
        band_txt = f"Không phát hiện vùng rãnh áp thấp rõ rệt dọc kinh tuyến {lon:.1f}°E (từ {min(lats):.1f}°N đến {max(lats):.1f}°N)"

    return {
        "lon": lon,
        "forecast_time": matched_time,
        "lat_band": lat_band,
        "lat_band_text": band_txt,
        "peak_lat": peak_item["lat"] if active_items else None,
        "axis_lat": axis_lat,
        "confidence": confidence,
        "peak_score": peak_item["score"],
        "profiles": profiles,
    }


def format_trough_latitude_summary(scan_result: Dict[str, Any]) -> str:
    header = f"Ước lượng khu vực rãnh áp thấp: <b>{html.escape(str(scan_result.get('lat_band_text', '')))}</b>"
    f_time = scan_result.get("forecast_time")
    if f_time:
        header += f" (mốc {html.escape(str(f_time))})"
    conf = scan_result.get("confidence")
    if conf:
        header += f" • Độ tin cậy: <b>{html.escape(str(conf))}</b>"

    lines = [header]
    for p in scan_result.get("profiles", []):
        if not p.get("available"):
            lines.append(f"• {p['lat']:.1f}°N: không có dữ liệu")
            continue
        mark = " <-- vùng tín hiệu cao" if p["score"] >= 42.0 else ""
        shift_txt = f", {p['wind_shift']}" if p.get("wind_shift") else ""
        lines.append(
            f"• {p['lat']:.1f}°N: điểm={p['score']:.1f}, P={p['pressure']:.1f} hPa "
            f"(trũng áp {p['pressure_anom']:+.2f} hPa), gió={p['wind_dir']:.0f}° {p['wind_speed']:.1f} {p.get('wind_unit', 'km/h')}, "
            f"w700={p['w700']:+.3f} m/s, RH850={p['rh850']:.0f}%{shift_txt}{mark}"
        )
    return "\n".join(lines)


def _ifs_bundle(data, airport_code, extended) -> tuple:
    """Hiệu chỉnh IFS từ phản hồi đã lưu và ghép theo giờ Việt Nam."""
    units = data.get("hourly_units") or {}
    if (data.get("utc_offset_seconds") != 25200 or units.get("visibility") != "m"
            or units.get("temperature_2m") != "°C" or units.get("dew_point_2m") != "°C"
            or units.get("precipitation") != "mm" or units.get("cloud_cover_low") != "%"
            or units.get("wind_speed_10m") not in ("km/h", "m/s")):
        return {}, {}
    h = data["hourly"]
    hours, corrections = {}, {}
    for i, stamp in enumerate(h["time"]):
        try:
            dt = parse_local_dt(stamp)
            if extended:
                try:
                    predicted = mos.applied(airport_code,dt,h,i,units)
                    if predicted:
                        if airport_code == "VVTX":
                            from . import vvtx_cloud_rain
                            local = vvtx_cloud_rain.predict(dt,h,i,units)
                            if local:
                                predicted["vvtx_cloud_rain"] = local
                        corrections[dt] = predicted
                        if mos.use_mos_visibility(airport_code):
                            hours[dt] = predicted["vis"]
                            continue
                except (ValueError, TypeError, KeyError, IndexError, OSError, ArithmeticError):
                    pass
            raw = quality_control.read(data,"visibility",i)
            if raw is None:
                continue
            if raw <= 1000:
                hours[dt] = raw
                if raw < 1000:
                    continue
            required=("temperature_2m","dew_point_2m","cloud_cover_low","wind_speed_10m","precipitation")
            if any(quality_control.read(data,key,i) is None for key in required) or h["dew_point_2m"][i] > h["temperature_2m"][i]+.5:
                continue
            inputs = dict(
                time_vn=dt, visibility_m=raw, temperature_c=h["temperature_2m"][i],
                dewpoint_c=h["dew_point_2m"][i], low_cloud_pct=h["cloud_cover_low"][i],
                wind_speed=h["wind_speed_10m"][i], wind_unit=units["wind_speed_10m"],
                precipitation_mm=h["precipitation"][i],
            )
            # Xét giờ kề chung cho mọi sân bay, tránh áp dụng hai lần tại VVTX.
            hours[dt] = predict_visibility(airport_code, (), **inputs)
        except (IndexError, KeyError, TypeError, ValueError, AttributeError, OverflowError):
            continue
    return hours, corrections


def calculate_airport_forecasts(inputs, lat, airport_code, api_wind_unit="kmh", *, profiles=None):
    """Tính sản phẩm sân bay từ dữ liệu thô, không gọi Open-Meteo."""
    if airport_code == "VVPK":
        airport_code = "VVPL"
    airport_cfg = dict(
        next(
            (cfg for cfg in AIRPORT_DATABASE.values() if cfg.get("code") == airport_code),
            {"terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 6.0},
        )
    )
    airport_cfg["lat"] = lat
    hours, corrections = {}, {}
    if inputs.get("ifs") is not None:
        hours, corrections = _ifs_bundle(
            inputs["ifs"], airport_code, inputs.get("ifs_extended", False),
        )
    raw_data = inputs["best_match"]
    sources = {}
    if inputs.get("extra") is not None:
        try:
            extra = inputs["extra"]
            # MOS corrects the IFS member only. Never count it as a fourth model.
            if corrections:
                h = {k: list(v) for k, v in extra["hourly"].items()}
                for i, stamp in enumerate(h["time"]):
                    corr = corrections.get(parse_local_dt(stamp))
                    if corr:
                        for field, key in (("temperature_2m", "t"), ("dew_point_2m", "td"),
                                           ("wind_speed_10m", "wind"), ("wind_direction_10m", "deg")):
                            col = field + "_ecmwf_ifs"
                            value = corr[key]
                            if key == "wind" and extra["hourly_units"].get(col) == "m/s":
                                value /= 3.6
                            h[col][i] = value
                extra = dict(extra, hourly=h)
            raw_data, sources = local_weather.merge_local(raw_data, extra)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            pass
    ground = fog_context.surface(raw_data)
    by_time = {parse_local_dt(k): v for k, v in ground.items()}
    low_hours = {}
    for label, data in (("Best Match", inputs["best_match"]), ("IFS", inputs.get("ifs"))):
        if data:
            for dt, item in fog_context.low_visibility(data, label, parse_local_dt, by_time).items():
                if dt not in low_hours or item[0] < low_hours[dt][0]:
                    low_hours[dt] = item
    raw_data, quality = quality_control.prepare(raw_data)
    parsed = parse_forecasts(raw_data)
    for fc in parsed:
        if fc.forecast_time in sources:
            fc.temp_source, fc.wind_source, fc.vis_source = sources[fc.forecast_time]
        result = corrections.get(parse_local_dt(fc.forecast_time))
        if not result:
            continue
        fc.mos_source = mos.station(airport_code)
        if "IFS" in fc.temp_source and "IFS" in fc.wind_source and fc.forecast_time in sources:
            fc.temp_source = fc.temp_source.replace("IFS", "IFS (MOS)")
            fc.wind_source = fc.wind_source.replace("IFS", "IFS (MOS)")
            fc.mos_values = result
            fc.mos_visibility = mos.use_mos_visibility(airport_code)
            continue
        fc.temp_source = fc.wind_source = "MOS"
        fc.mos_values = result
        fc.mos_visibility = mos.use_mos_visibility(airport_code)
        fc.temperature_2m = result["t"]
        fc.dew_point_2m = result["td"]
        fc.relative_humidity_2m = result["rh"]
        fc.wind_speed_10m = _wind_from_kmh(result["wind"], fc.wind_unit)
        fc.wind_gusts_10m = max(fc.wind_speed_10m,fc.wind_gusts_10m)
        fc.wind_direction_10m = result["deg"]
    for fc in parsed:
        dt = parse_local_dt(fc.forecast_time)
        if (0 <= fc.visibility_raw < 200 and
                (dt not in low_hours or fc.visibility_raw < low_hours[dt][0])):
            low_hours[dt] = (fc.visibility_raw, fc.vis_source)
    for fc, q in zip(parsed, quality, strict=True):
        quality_control.from_mos(q, fc)
    context = {fc.forecast_time: quality_control.available(q, quality_control.SURFACE)
               for fc, q in zip(parsed, quality, strict=True)}
    processed = process_forecast_models(parsed, airport_cfg=airport_cfg, vvtx_hours=hours,
                                        low_hours=low_hours, context_quality=context)
    for fc in processed:
        if not math.isfinite(fc.visibility_raw):
            fc.visibility_raw = None
        if not math.isfinite(fc.visibility_m):
            fc.visibility_m = None
            fc.vis_source = "Thiếu dữ liệu"
    for block in quality_control.contiguous(processed, context, parse_local_dt):
        regime_visibility.adjust(block, airport_code, airport_cfg, ground, profiles or {}, parse_local_dt)
        _apply_mist(block, inputs, airport_code)
        fog_context.annotate(block, ground, parse_local_dt, _fog_or_mist_code, lat)
    fetched_at = str(raw_data.get("_fetched_at", ""))
    ifs_values = quality_control.same_hour_ifs(inputs.get("ifs"))
    result = [quality_control.finalise(convert_forecast_wind(fc, api_wind_unit), q,
                                      ifs_values.get(fc.forecast_time))
              for fc, q in zip(processed, quality, strict=True)]
    aviation_diagnostics.enrich(result, inputs, airport_cfg, profiles or {}, parse_local_dt)
    return result, fetched_at


# Hồi quy logistic L2 (C=0.25), METAR và IFS 00Z từ tháng 1–9/2026,
# 12 trạm, hạn 10–221 giờ. Điểm dùng để xếp tín hiệu, không phải xác suất.
def _mist_score(code, stamp, values):
    v, t, td, w, direction = values
    gap = round(max(0., t-td), 3)
    hour = stamp.hour * math.pi / 12
    month = stamp.month * math.pi / 6
    angle = math.radians(direction)
    offset = {"north": -1.045535, "north_central": .285979, "coast": -1.509455,
              "plateau": 1.125073, "south": -1.085532}.get(regime_visibility.ZONE[code], 0.)
    score = (-3.571037 + offset - .360038*math.log1p(min(v, 30000)/1000)
             - .2184*(v < 1000) - .529638*min(gap, 5) + .202431*max(1-gap, 0)
             - .176119*min(w, 6) - .700729*min(w, 2)
             - .191403*max(-3, min(3, (t-23)/6))
             + 1.069611*math.sin(hour) - .707721*math.cos(hour)
             + .345940*math.sin(month) + .950891*math.cos(month)
             - .213716*math.sin(angle) + .153992*math.cos(angle))
    return score, gap


def _mist_adjust(code, stamp, previous, current, vis, rain):
    if not (valid_vis(vis) and 500 <= vis < 10000 and valid_vis(rain) and rain < 1):
        return vis
    v, _, _, wind, _ = current
    score, gap = _mist_score(code, stamp, current)
    prior, old_gap = _mist_score(code, stamp-timedelta(hours=1), previous)
    plateau = regime_visibility.ZONE[code] == "plateau"
    if (500 <= v < 1000 and vis < 1000 and max(score, prior) < (-4.5 if plateau else -3.65)):
        return round(min(vis*2.5, 1000 + 350*min(2, -3.65-max(score, prior))), 1)
    if (5 <= stamp.hour <= 7 and 1000 <= vis and 1000 <= v < 8000 and previous[0] < 8000
            and score >= -3 and prior > -4.5 and wind <= 2 and gap <= 1.5 and old_gap < 2
            and (v < 3000 or (gap <= .5 and gap < old_gap)) and not plateau):
        return round(500 + 480*math.exp(-max(0, score+3)), 1)
    return vis


def valid_vis(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0


def _apply_mist(rows, inputs, code):
    if code not in regime_visibility.ZONE:
        return
    data = inputs.get("ifs") or inputs.get("extra") or {}
    if data.get("utc_offset_seconds") != 25200:
        return
    suffix = "" if inputs.get("ifs") else "_ecmwf_ifs"
    h, u = data.get("hourly") or {}, data.get("hourly_units") or {}
    fields = [k+suffix for k in ("visibility", "temperature_2m", "dew_point_2m",
                                  "wind_speed_10m", "wind_direction_10m")]
    if [u.get(k) for k in fields] not in (["m","°C","°C","km/h","°"], ["m","°C","°C","m/s","°"]):
        return
    points, codes = {}, {}
    for i, stamp in enumerate(h.get("time") or []):
        try:
            values = [h[k][i] for k in fields]
            if not all(type(x) in (int,float) and math.isfinite(x) for x in values):
                continue
            v, t, td, wind, angle = values
            if v < 0 or not -90 <= td <= t <= 65 or wind < 0 or not 0 <= angle <= 360:
                continue
            wx = h.get("weather_code"+suffix) or []
            if i < len(wx):
                codes[stamp] = wx[i]
            points[stamp] = (v, t, td, wind/(3.6 if u[fields[3]] == "km/h" else 1), angle)
        except (KeyError, TypeError, IndexError):
            continue
    for prev, f in zip(rows, rows[1:]):
        t = parse_local_dt(f.forecast_time)
        a, b = points.get(prev.forecast_time), points.get(f.forecast_time)
        if not a or not b or t-parse_local_dt(prev.forecast_time) != timedelta(hours=1):
            continue
        before = f.visibility_m
        if not valid_vis(before) or any(k in (f.mos_values or {}) for k in ("mist_adjust", "dense_mist")):
            continue
        after = _mist_adjust(code, t, a, b, before, f.precipitation)
        if after == before:
            continue
        # Mã sương 45/48 cùng mô hình không phải quan trắc độc lập.
        # Chỉ bổ sung cơ chế bức xạ khi dự báo trời quang và không mưa.
        wx = codes.get(f.forecast_time, f.weather_code)
        if after < before and (wx != 0 or f.precipitation > 0 or f.drizzle_risk):
            continue
        if after > before and (f.drizzle_risk or wx in (51,53,55,56,57) or f.weather_code in (51,53,55,56,57)
                               or "Best Match" in f.vis_source or "3 giờ" in f.vis_source):
            continue
        f.visibility_m = after
        f.vis_source += " · hiệu chỉnh 2 giờ (thử nghiệm)"
        f.mos_values = dict(f.mos_values or {}, mist_adjust={"before": before, "after": after})


    _dense_mist(rows, code, points, codes)

# Hậu xử lý theo giờ VN. Chỉ cho phép đổi nhóm ở trạm đã đối chiếu METAR.
_CHECKED = frozenset("VVTX VVVH VVPL VVNB VVCI VVCR VVCT VVDN VVPC VVTH VVTS VVBM".split())


def _dense_mist(rows, code, points, codes):
    for i in range(1, len(rows)-1):
        left, row, right = rows[i-1:i+2]
        v = row.visibility_m
        if not valid_vis(v) or not 200 <= v < 5000 or (row.mos_values or {}).get("dense_mist"):
            continue
        stamps = [x.forecast_time for x in (left, row, right)]
        a, b, c = (points.get(k) for k in stamps)
        if not a or not b or not c:
            continue
        t0, t, t1 = map(parse_local_dt, stamps)
        if t-t0 != timedelta(hours=1) or t1-t != timedelta(hours=1):
            continue
        wx0, wx = (codes.get(x.forecast_time, x.weather_code) for x in (left, row))
        if not valid_vis(row.precipitation) or not valid_vis(left.precipitation):
            continue
        score, gap = _mist_score(code, t, b)
        _, old_gap = _mist_score(code, t0, a)
        wind = b[3]
        dawn = 4 <= t.hour <= 7
        isolated = min(a[0], c[0]) >= 1000
        weak = score < -3.5 or gap >= 1 or wind >= 2 or not 1 <= t.hour <= 7
        result = v
        strong_dawn = dawn and score >= -2.6 and gap <= .5 and wind <= 1.25
        if (v < 1000 and 200 <= b[0] < 1000 and wx in (45,48)
                and row.precipitation < .1 and not row.drizzle_risk
                and "Best Match" not in row.vis_source and "3 giờ" not in row.vis_source
                and (weak or (isolated and not strong_dawn))):
            # Giảm ảnh hưởng của cực tiểu đơn lẻ, giữ nhóm dưới 1 km lúc sáng sớm.
            result = min(max(v, 950) if dawn else 1600, v*(1.5 + .5*isolated + .5*weak))
            reason = "Tín hiệu mù yếu hoặc gián đoạn"
        elif (dawn and 500 <= v < 1000 and 500 <= b[0] < 8000
              and gap <= .5 and wind <= 1.25 and score >= -3.0
              and row.precipitation == 0 and not row.drizzle_risk
              and ((wx == 0 and gap < old_gap and b[0] <= a[0])
                   or (wx in (45,48) and b[0] < 1000 and score >= -2.6))):
            result = round(v * (.40 + .08*gap + .04*wind), 1)
            reason = "Gió yếu và gần bão hòa lúc sáng sớm"
        elif (dawn and 500 <= v < 3000 and wx0 in (51,53,55) and wx in (51,53,55)
              and 0 < row.precipitation < 1 and 0 < left.precipitation < 1
              and all(valid_vis(x.cloud_cover_low) and 80 <= x.cloud_cover_low <= 100 for x in (left, row))
              and gap <= .4 and old_gap <= .7 and wind <= 2
              and b[0] < 3000 and b[0] <= .8*a[0] and a[0] <= 5000 and score >= -3.5):
            result = max(250, v*(.14 + .1*gap + .02*wind))
            reason = "Mưa phùn kéo dài và tầm nhìn giảm"
        else:
            continue
        if code not in _CHECKED:
            lo, hi = (200, 499) if v < 500 else (500, 999) if v < 1000 else (1000, 5000)
            result = min(hi, max(lo, v+.25*(result-v)))
        if result == v:
            continue
        result = round(result, 1)
        if result != v:
            row.visibility_m = result
            row.vis_source += " · mù dày (thử nghiệm)"
            row.mos_values = dict(row.mos_values or {}, dense_mist={
                "before":v, "after":result, "reason":reason})

