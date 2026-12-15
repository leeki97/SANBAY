# -*- coding: utf-8 -*-
"""Danh sách sân bay, cấu hình địa hình và các hằng số cấu hình ứng dụng."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

AIRPORT_DATABASE: Dict[str, Dict[str, Any]] = {
    "Sân bay Thọ Xuân (VVTX)": {
        "lat": 19.9017, "lon": 105.4678, "code": "VVTX",
        "terrain": "valley_basin", "fog_bias_km": -0.6, "wind_cap_kmh": 4.5,
    },
    "Sân bay Móng Cái (Quảng Ninh)": {
        "lat": 21.5200, "lon": 107.9700, "code": "VVMC",
        "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 7.0,
    },
    "Sân bay Yên Bái": {
        "lat": 21.7167, "lon": 104.8833, "code": "VVYB",
        "terrain": "valley_basin", "fog_bias_km": -0.6, "wind_cap_kmh": 4.5,
    },
    "Sân bay Kép (Bắc Giang)": {
        "lat": 21.3650, "lon": 106.2650, "code": "VVKP",
        "terrain": "valley_basin", "fog_bias_km": -0.5, "wind_cap_kmh": 5.0,
    },
    "Sân bay Nội Bài (VVNB)": {
        "lat": 21.2212, "lon": 105.8072, "code": "VVNB",
        "terrain": "delta", "fog_bias_km": -0.3, "wind_cap_kmh": 6.0,
    },
    "Sân bay Hòa Lạc (Hà Nội)": {
        "lat": 21.0167, "lon": 105.5167, "code": "VNHL",
        "terrain": "valley_basin", "fog_bias_km": -0.5, "wind_cap_kmh": 5.0,
    },
    "Sân bay Gia Lâm (VVGL)": {
        "lat": 21.0420, "lon": 105.8920, "code": "VVGL",
        "terrain": "delta", "fog_bias_km": -0.3, "wind_cap_kmh": 6.0,
    },
    "Sân bay Cát Bi (VVCI)": {
        "lat": 20.8234, "lon": 106.7219, "code": "VVCI",
        "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 7.0,
    },
    "Sân bay Vinh (VVVH)": {
        "lat": 18.7360, "lon": 105.6710, "code": "VVVH",
        "terrain": "coastal", "fog_bias_km": -0.3, "wind_cap_kmh": 6.5,
    },
    "Sân bay Đồng Hới (VVDH)": {
        "lat": 17.5110, "lon": 106.5910, "code": "VVDH",
        "terrain": "coastal", "fog_bias_km": -0.2, "wind_cap_kmh": 6.5,
    },
    "Sân bay Đà Nẵng (VVDN)": {
        "lat": 16.0439, "lon": 108.1994, "code": "VVDN",
        "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.5,
    },
    "Sân bay Chu Lai (VVCA)": {
        "lat": 15.4050, "lon": 108.7060, "code": "VVCA",
        "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.0,
    },
    "Sân bay Pleiku (VVPL)": {
        "lat": 14.0020, "lon": 108.0160, "code": "VVPL",
        "terrain": "highland", "fog_bias_km": -0.4, "wind_cap_kmh": 7.0,
    },
    "Sân bay Phù Cát (VVPC)": {
        "lat": 13.9542, "lon": 109.0433, "code": "VVPC",
        "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.0,
    },
    "Sân bay Tuy Hòa (VVTH)": {
        "lat": 13.0450, "lon": 109.3230, "code": "VVTH",
        "terrain": "coastal", "fog_bias_km": 0.0, "wind_cap_kmh": 7.5,
    },
    "Sân bay Buôn Ma Thuột (VVBM)": {
        "lat": 12.6660, "lon": 108.1210, "code": "VVBM",
        "terrain": "highland", "fog_bias_km": -0.3, "wind_cap_kmh": 6.5,
    },
    "Sân bay Cam Ranh (VVCR)": {
        "lat": 11.9981, "lon": 109.2194, "code": "VVCR",
        "terrain": "coastal", "fog_bias_km": 0.2, "wind_cap_kmh": 8.0,
    },
    "Sân bay Phan Rang (Ninh Thuận)": {
        "lat": 11.5600, "lon": 108.9800, "code": "VVPR",
        "terrain": "coastal", "fog_bias_km": 0.2, "wind_cap_kmh": 8.0,
    },
    "Sân bay Phan Thiết (Bình Thuận)": {
        "lat": 10.9200, "lon": 108.1000, "code": "VVPT",
        "terrain": "coastal", "fog_bias_km": 0.1, "wind_cap_kmh": 7.5,
    },
    "Sân bay Biên Hòa (Đồng Nai)": {
        "lat": 10.9620, "lon": 106.8630, "code": "VVBH",
        "terrain": "delta", "fog_bias_km": -0.1, "wind_cap_kmh": 6.0,
    },
    "Sân bay Tân Sơn Nhất (VVTS)": {
        "lat": 10.8188, "lon": 106.6519, "code": "VVTS",
        "terrain": "delta", "fog_bias_km": 0.0, "wind_cap_kmh": 6.5,
    },
    "Sân bay Cần Thơ (VVCT)": {
        "lat": 10.0850, "lon": 105.7120, "code": "VVCT",
        "terrain": "delta", "fog_bias_km": -0.2, "wind_cap_kmh": 6.0,
    },
}

TIMEZONE = "Asia/Bangkok"
FORECAST_DAYS = 10
REQUEST_TIMEOUT = 60
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
BASE_DIR = Path(__file__).resolve().parent
PRESENTATION_DIR = BASE_DIR / "docs_Khi_tuong_hang_khong"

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

HOURLY_VARIABLES: List[str] = [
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
