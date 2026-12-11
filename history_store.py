from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, fields, replace
from datetime import datetime
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from airports import TIMEZONE
from meteorology import HourlyForecast, convert_forecast_wind, parse_local_dt

DB_PATH = "weather_history_24h.db"
_FORECAST_FIELD_NAMES = {f.name for f in fields(HourlyForecast)}


def init_history_db(db_path: str = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS forecast_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                airport_code TEXT NOT NULL,
                wind_unit TEXT NOT NULL,
                target_day TEXT NOT NULL,
                target_time TEXT NOT NULL,
                target_epoch INTEGER NOT NULL,
                capture_slot TEXT NOT NULL,     -- VD: '2026-12-11 10:00' (chống ghi trùng mỗi giờ)
                captured_at TEXT NOT NULL,
                captured_epoch INTEGER NOT NULL,
                record_type TEXT NOT NULL,      -- 'snapshot' | 'observed' | 'forecast'
                payload_json TEXT NOT NULL,
                UNIQUE(airport_code, wind_unit, target_time, capture_slot, record_type)
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_history_day_lookup
            ON forecast_snapshots(airport_code, wind_unit, target_day, target_epoch)
            """
        )
        conn.commit()


def _dict_to_forecast(data: Dict[str, Any]) -> HourlyForecast:
    return HourlyForecast(**{k: v for k, v in data.items() if k in _FORECAST_FIELD_NAMES})


def save_forecast_snapshots_once_per_hour(
    forecasts: List[HourlyForecast],
    airport_code: str,
    wind_unit: str,
    captured_at: datetime,
    record_type: str = "snapshot",
    db_path: str = DB_PATH,
) -> bool:
    """Lưu một bộ dự báo theo km/h cho mỗi sân bay, loại bản ghi và giờ chụp."""
    if not forecasts:
        return False

    tz = ZoneInfo(TIMEZONE)
    cap_local = captured_at.astimezone(tz) if captured_at.tzinfo else captured_at.replace(tzinfo=tz)
    capture_slot = cap_local.strftime("%Y-%m-%d %H:00")
    guard_key = f"_hist_saved_{airport_code}_{record_type}_{capture_slot}"

    if st.session_state.get(guard_key):
        return False

    cap_iso = cap_local.isoformat()
    cap_epoch = int(cap_local.timestamp())

    rows = []
    for fc in forecasts:
        dt_local = parse_local_dt(fc.forecast_time)
        # Dùng đơn vị do bên gọi truyền để tương thích với các đối tượng cũ.
        canonical = convert_forecast_wind(replace(fc, wind_unit=wind_unit), "kmh")
        rows.append(
            (
                airport_code,
                "kmh",
                dt_local.strftime("%Y-%m-%d"),
                fc.forecast_time,
                int(dt_local.timestamp()),
                capture_slot,
                cap_iso,
                cap_epoch,
                record_type,
                json.dumps(asdict(canonical), ensure_ascii=False, separators=(",", ":")),
            )
        )

    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT OR IGNORE INTO forecast_snapshots (
                airport_code, wind_unit, target_day, target_time, target_epoch,
                capture_slot, captured_at, captured_epoch, record_type, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()

    st.session_state[guard_key] = True
    version_key = f"_hist_ver_{airport_code}"
    st.session_state[version_key] = st.session_state.get(version_key, 0) + 1
    return True


@st.cache_data(ttl=300, show_spinner=False)
def _query_day_history_cached(
    airport_code: str,
    day_str: str,
    now_epoch: int,
    version: int,
    db_path: str = DB_PATH,
) -> Dict[int, Dict[str, Any]]:
    with sqlite3.connect(db_path) as conn:
        df = pd.read_sql_query(
            """
            SELECT target_epoch, captured_epoch, record_type, wind_unit, payload_json
            FROM forecast_snapshots
            WHERE airport_code = ?
              AND target_day = ?
            ORDER BY target_epoch ASC, captured_epoch ASC,
                     CASE WHEN wind_unit = 'kmh' THEN 0 ELSE 1 END, id ASC
            """,
            conn,
            params=(airport_code, day_str),
        )

    if df.empty:
        return {}

    selected_payloads: Dict[int, Dict[str, Any]] = {}

    past_df = df[df["target_epoch"] < now_epoch]
    for target_ep, grp in past_df.groupby("target_epoch", sort=True):
        obs_snap = grp[grp["record_type"].isin(["observed", "snapshot"])]
        cand = obs_snap if not obs_snap.empty else grp
        best_pos = (cand["captured_epoch"] - int(target_ep)).abs().idxmin()
        selected = cand.loc[best_pos]
        selected_payloads[int(target_ep)] = json.loads(selected["payload_json"]) | {
            "wind_unit": selected["wind_unit"],
        }

    future_df = df[df["target_epoch"] >= now_epoch]
    for target_ep, grp in future_df.groupby("target_epoch", sort=True):
        latest_pos = grp["captured_epoch"].idxmax()
        selected = grp.loc[latest_pos]
        selected_payloads[int(target_ep)] = json.loads(selected["payload_json"]) | {
            "wind_unit": selected["wind_unit"],
        }

    return selected_payloads


def get_seamless_24h_forecasts(
    airport_code: str,
    wind_unit: str,
    day_str: str,
    now_dt: datetime,
    live_forecasts: List[HourlyForecast] | None = None,
    db_path: str = DB_PATH,
) -> List[HourlyForecast]:
    tz = ZoneInfo(TIMEZONE)
    now_local = now_dt.astimezone(tz) if now_dt.tzinfo else now_dt.replace(tzinfo=tz)
    now_epoch = int(now_local.timestamp())
    # Làm tròn theo giờ để cache ổn định trong từng giờ xem
    hour_bucket_epoch = int(now_local.replace(minute=0, second=0, microsecond=0).timestamp())
    version = int(st.session_state.get(f"_hist_ver_{airport_code}", 0))

    cached_map = _query_day_history_cached(
        airport_code=airport_code,
        day_str=day_str,
        now_epoch=hour_bucket_epoch,
        version=version,
        db_path=db_path,
    )

    by_epoch: Dict[int, HourlyForecast] = {
        ep: convert_forecast_wind(_dict_to_forecast(payload), wind_unit)
        for ep, payload in cached_map.items()
    }

    if live_forecasts:
        for fc in live_forecasts:
            dt_local = parse_local_dt(fc.forecast_time)
            ep = int(dt_local.timestamp())
            if dt_local.strftime("%Y-%m-%d") == day_str and ep >= now_epoch:
                by_epoch[ep] = fc

    return [by_epoch[ep] for ep in sorted(by_epoch.keys())]
