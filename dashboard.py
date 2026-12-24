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
          (code, int((now.replace(minute=0,second=0,microsecond=0)-timedelta(hours=24)).timestamp()), int(now.timestamp()), int(now.timestamp())))
        for target, captured, kind, unit, raw in rows:
            data = json.loads(raw)
            if kind == "observed":
                observed[target] = data
            elif kind in ("forecast", "snapshot") and captured <= target:
                fc = _dict_to_forecast(dict(data, wind_unit=unit))
                records[target] = convert_forecast_wind(fc, "kmh")
    return records, observed


def numeric(v):
    return isinstance(v, (int, float)) and isfinite(v)


def rain_amount(fc):
    if (fc.mos_values or {}).get("quality_control"):
        return fc.precipitation if numeric(fc.precipitation) else None
    values = [v for v in (fc.precipitation, fc.rain, fc.showers) if numeric(v)]
    return max(values) if values else None


def weather(fc, lat):
    codes = []
    qc = (fc.mos_values or {}).get("quality_control", {})
    needed = (fc.temperature_2m, fc.dew_point_2m, fc.relative_humidity_2m,
              fc.precipitation, fc.rain, fc.showers)
    fog = _fog_or_mist_code(fc, lat) if not qc.get("direct_visibility_only") and all(map(numeric, needed)) else None
    if fog:
        codes.append({"FG":"Sương mù", "BR":"Sương mờ"}[fog])
    if fc.weather_code in (95, 96, 99):
        codes.append("Dông")
    if fc.drizzle_risk or fc.weather_code in (51, 53, 55, 56, 57):
        codes.append("Mưa phùn")
    elif (rain_amount(fc) or 0) > 0 or fc.weather_code in (61, 63, 65, 66, 67, 80, 81, 82):
        codes.append("Mưa rào" if (fc.showers or 0) > 0 or fc.weather_code in (80,81,82) else "Mưa")
    if not fog and fc.weather_code in (45,48):
        codes.append("Mô hình báo sương")
    if not codes and qc.get("direct_visibility_only") and numeric(fc.visibility_m) and fc.visibility_m < 5000:
        codes.append("Tầm nhìn giảm · chưa rõ nguyên nhân")
    if not codes and fc.weather_code is None:
        return "Thiếu dữ liệu hiện tượng"
    if not codes and not numeric(fc.cloud_cover):
        return "Thiếu dữ liệu mây"
    if not codes and qc.get("cloud") == "clear":
        return "Không mây theo mô hình"
    return " · ".join(codes) or ("Nhiều mây" if fc.cloud_cover >= 75 else "Có mây" if fc.cloud_cover >= 25 else "Ít mây")


def pack(fc, lat, kind):
    row = asdict(fc)
    for key, val in row.items():
        if isinstance(val, float) and not isfinite(val):
            row[key] = None
    row.update(kind=kind, wx=weather(fc,lat),
               stamp=parse_local_dt(fc.forecast_time).strftime("%Y-%m-%dT%H:%M"),
               amount=rain_amount(fc))
    return row


def merge_history(forecasts, saved, now, snapshots):
    """Fill past hours without using a later model run as a pre-target forecast."""
    current = now.replace(minute=0, second=0, microsecond=0)
    start = current.replace(hour=0) - timedelta(days=1)
    combined = {parse_local_dt(fc.forecast_time): fc for fc in forecasts}
    for batch, captured in snapshots:
        for fc in batch:
            dt = parse_local_dt(fc.forecast_time)
            if start <= dt < current:
                combined.setdefault(dt, fc)
                if captured <= dt:
                    saved.setdefault(int(dt.timestamp()), fc)
    return list(combined.values())


def build(forecasts, lat, now, saved, observations):
    start = now.replace(minute=0,second=0,microsecond=0)
    data = {}
    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        if start.replace(hour=0)-timedelta(days=1) <= dt < start+timedelta(hours=240):
            data[dt] = pack(fc, lat, "Dự báo" if dt>=start else "Mô hình giờ đã qua")
    for epoch, fc in saved.items():
        dt = parse_local_dt(fc.forecast_time)
        if dt < start:
            data[dt] = pack(fc,lat,"Dự báo đã lưu")
    pairs = []
    for epoch in sorted(saved, reverse=True):
        fc = saved[epoch]
        dt = parse_local_dt(fc.forecast_time)
        if dt > start or dt < start-timedelta(hours=24):
            continue
        obs = observations.get(epoch, {})
        pairs.append(dict(stamp=dt.strftime("%Y-%m-%dT%H:%M"), vis=None if fc.station_calibrated and (fc.visibility_m or 0)>=10000 else fc.visibility_m,
                          temp=fc.temperature_2m, base=fc.estimated_cloud_base_ft*.3048 if numeric(fc.estimated_cloud_base_ft) else None,
                          obs=[obs.get("visibility_m"),obs.get("temperature_2m"),
                               obs["estimated_cloud_base_ft"]*.3048 if obs.get("estimated_cloud_base_ft") is not None else None]))
    return [data[dt] for dt in sorted(data)], pairs


def explain_error(exc):
    import requests
    from meteo_limit import Limited
    if isinstance(exc,Limited):
        return "Open-Meteo giới hạn lượt gọi (HTTP 429)."
    if isinstance(exc,requests.HTTPError) and exc.response is not None:
        status=exc.response.status_code
        if status==429:
            return "Open-Meteo đã giới hạn lượt gọi (HTTP 429). Hãy chờ trước khi thử lại."
        if status>=500:
            return f"Máy chủ nguồn đang gặp lỗi (HTTP {status})."
        return f"Nguồn dữ liệu đã từ chối yêu cầu (HTTP {status})."
    if isinstance(exc,requests.Timeout):
        return "Quá thời gian chờ phản hồi từ Open-Meteo."
    if isinstance(exc,requests.ConnectionError):
        return "Máy chủ SANBAY không kết nối được với Open-Meteo."
    if isinstance(exc,ValueError):
        return "Dữ liệu trả về trống hoặc không hợp lệ."
    return f"Lỗi xử lý {type(exc).__name__}. Xem nhật ký Streamlit để kiểm tra."


def last_snapshot(code,now,db_path=DB_PATH):
    """Đọc một lần lưu gần nhất, đúng sân bay. Không ghi lại thành dự báo mới."""
    from datetime import datetime
    start=int(now.replace(minute=0,second=0,microsecond=0).timestamp())
    with sqlite3.connect(db_path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='forecast_snapshots'").fetchone():
            return [],""
        rows=db.execute("""
        SELECT captured_epoch,wind_unit,payload_json FROM forecast_snapshots
        WHERE airport_code=? AND record_type='snapshot' AND target_epoch>=?
          AND captured_epoch BETWEEN ? AND ?
        ORDER BY captured_epoch DESC,target_epoch ASC""",
        (code,start,int(now.timestamp())-6*3600,int(now.timestamp())))
        stamp=None
        forecasts=[]
        for captured,unit,raw in rows:
            if stamp is None: stamp=captured
            if captured!=stamp:break
            fc=_dict_to_forecast(dict(json.loads(raw),wind_unit=unit))
            forecasts.append(convert_forecast_wind(fc,"kmh"))
    if not forecasts:return [],""
    return forecasts,datetime.fromtimestamp(stamp,now.tzinfo).strftime("%H:%M %d/%m/%Y")

