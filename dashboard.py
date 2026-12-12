"""Chuẩn bị các mốc giờ địa phương và phân biệt dữ liệu lưu trước giờ đích."""
import json
import sqlite3
from datetime import timedelta
from dataclasses import asdict
from math import isfinite

from history_store import DB_PATH, _dict_to_forecast
from meteorology import convert_forecast_wind, parse_local_dt, _fog_or_mist_code


def archive(code, now, db_path=DB_PATH):
    records, observed = {}, {}
    with sqlite3.connect(db_path) as db:
        rows = db.execute("""
          SELECT target_epoch,captured_epoch,record_type,wind_unit,payload_json
          FROM forecast_snapshots WHERE airport_code=?
            AND target_epoch BETWEEN ? AND ? AND captured_epoch<=?
          ORDER BY captured_epoch, id""",
          (code, int((now-timedelta(hours=24)).timestamp()), int(now.timestamp()), int(now.timestamp())))
        for target, captured, kind, unit, raw in rows:
            data = json.loads(raw)
            if kind == "observed":
                observed[target] = data
            elif kind in ("forecast", "snapshot") and captured <= target:
                fc = _dict_to_forecast(dict(data, wind_unit=unit))
                records[target] = convert_forecast_wind(fc, "kmh")
    return records, observed


def weather(fc, lat):
    codes = []
    fog = _fog_or_mist_code(fc, lat)
    if fog:
        codes.append({"FG":"Sương mù", "BR":"Sương mờ"}[fog])
    if fc.weather_code in (95, 96, 99):
        codes.append("Dông")
    if fc.drizzle_risk or fc.weather_code in (51, 53, 55, 56, 57):
        codes.append("Mưa phùn")
    elif max(fc.precipitation, fc.rain, fc.showers) > 0:
        codes.append("Mưa rào" if fc.showers > 0 else "Mưa")
    return " · ".join(codes) or ("Nhiều mây" if fc.cloud_cover >= 75 else "Có mây" if fc.cloud_cover >= 25 else "Ít mây")


def pack(fc, lat, kind):
    row = asdict(fc)
    for key, val in row.items():
        if isinstance(val, float) and not isfinite(val):
            row[key] = None
    row.update(kind=kind, wx=weather(fc,lat),
               stamp=parse_local_dt(fc.forecast_time).strftime("%Y-%m-%dT%H:%M"),
               amount=max(fc.precipitation, fc.rain, fc.showers))
    return row


def build(forecasts, lat, now, saved, observations):
    start = now.replace(minute=0,second=0,microsecond=0)
    data = {}
    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        if start-timedelta(hours=24) <= dt < start+timedelta(hours=240):
            data[dt] = pack(fc, lat, "Dự báo" if dt>=start else "Mô hình giờ đã qua")
    for epoch, fc in saved.items():
        dt = parse_local_dt(fc.forecast_time)
        if dt < start:
            data[dt] = pack(fc,lat,"Dự báo đã lưu")
    pairs = []
    for epoch in sorted(saved, reverse=True):
        fc = saved[epoch]
        dt = parse_local_dt(fc.forecast_time)
        if dt > start:
            continue
        obs = observations.get(epoch, {})
        pairs.append(dict(stamp=dt.strftime("%Y-%m-%dT%H:%M"), vis=None if fc.station_calibrated and (fc.visibility_m or 0)>=10000 else fc.visibility_m,
                          temp=fc.temperature_2m, base=fc.estimated_cloud_base_ft*.3048,
                          obs=[obs.get("visibility_m"),obs.get("temperature_2m"),
                               obs["estimated_cloud_base_ft"]*.3048 if obs.get("estimated_cloud_base_ft") is not None else None]))
    return [data[dt] for dt in sorted(data)], pairs
