"""Fail-closed quality control for hourly airport products.

Only directly valid observations of a *model field* or documented physical
derivations may support a calculated element. Null means unavailable, not zero.
The existing fitted visibility models are not retrained by this module.
"""
import math
from datetime import datetime, timedelta

VERSION = "qc1"
# Model field, admissible range, allowed published units.
SPECS = {
    "temperature_2m": (-90, 65, ("°C",)),
    "dew_point_2m": (-100, 65, ("°C",)),
    "relative_humidity_2m": (0, 100, ("%",)),
    "visibility": (0, 200000, ("m",)),
    "precipitation_probability": (0, 100, ("%",)),
    "precipitation": (0, 1000, ("mm",)), "rain": (0, 1000, ("mm",)),
    "showers": (0, 1000, ("mm",)),
    "weather_code": (0, 99, ("wmo code",)),
    "cloud_cover": (0, 100, ("%",)), "cloud_cover_low": (0, 100, ("%",)),
    "cloud_cover_mid": (0, 100, ("%",)), "cloud_cover_high": (0, 100, ("%",)),
    "surface_pressure": (300, 1100, ("hPa",)),
    "cape": (0, 15000, ("J/kg",)),
    "wind_speed_10m": (0, 500, ("km/h", "m/s")),
    "wind_gusts_10m": (0, 500, ("km/h", "m/s")),
    "wind_direction_10m": (0, 360, ("°",)),
    "relative_humidity_850hPa": (0, 100, ("%",)),
    "relative_humidity_700hPa": (0, 100, ("%",)),
    "vertical_velocity_700hPa": (-30, 30, ("m/s",)),
}
WMO_CODES = frozenset((0, 1, 2, 3, 45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67,
                       71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99))
SURFACE = frozenset(("temperature_2m", "dew_point_2m", "relative_humidity_2m",
                     "wind_speed_10m", "wind_direction_10m", "cloud_cover",
                     "cloud_cover_low", "precipitation", "weather_code"))
CLOUD = (SURFACE - {"wind_speed_10m", "wind_direction_10m"}) | {"cloud_cover_mid", "cloud_cover_high", "relative_humidity_850hPa",
                   "relative_humidity_700hPa", "vertical_velocity_700hPa", "cape"}
PROB = CLOUD | SURFACE | {"precipitation_probability"}
ATTR = {"visibility": "visibility_raw", "precipitation_probability": "precipitation_probability_model"}
RAIN_FIELDS = ("precipitation", "rain", "showers")


def valid(value):
    return type(value) in (int, float) and math.isfinite(value)


def read(data, field, index):
    if data.get("utc_offset_seconds") != 25200:
        return None
    lo, hi, units = SPECS[field]
    h = data.get("hourly") or {}
    u = data.get("hourly_units") or {}
    values = h.get(field) or []
    if u.get(field) not in units or index >= len(values):
        return None
    v = values[index]
    if not valid(v) or not lo <= v <= hi:
        return None
    if field == "weather_code" and v not in WMO_CODES:
        return None
    if field in ("wind_speed_10m", "wind_gusts_10m") and u[field] == "m/s" and v > 500 / 3.6:
        return None
    return v


def same_hour_ifs(data):
    """Direct, valid visibility for same-hour fallback; no inference."""
    if not data:
        return {}
    return {stamp: v for i, stamp in enumerate((data.get("hourly") or {}).get("time", []))
            if (v := read(data, "visibility", i)) is not None}


def prepare(data):
    """Sanitise input without filling missing times from adjacent hours."""
    hourly = data["hourly"]
    times = hourly["time"]
    parsed=[datetime.fromisoformat(s.replace("Z","+00:00")) for s in times]
    if any(d.minute or d.second or d.microsecond for d in parsed) or any(a>=b for a,b in zip(parsed,parsed[1:])):
        raise ValueError("Giờ dự báo phải tăng dần, không trùng và đúng giờ tròn")
    out = dict(hourly)
    quality = []
    for field in SPECS:
        out[field] = [read(data, field, i) for i in range(len(times))]
    # The legacy engine parses both wind columns in the sustained-wind unit.
    units = dict(data.get("hourly_units") or {})
    wind_unit = units.get("wind_speed_10m")
    gust_unit = units.get("wind_gusts_10m")
    if wind_unit in ("km/h", "m/s") and gust_unit in ("km/h", "m/s") and wind_unit != gust_unit:
        factor = 3.6 if wind_unit == "km/h" else 1 / 3.6
        out["wind_gusts_10m"] = [v * factor if v is not None else None for v in out["wind_gusts_10m"]]
        units["wind_gusts_10m"] = wind_unit
    for i, stamp in enumerate(times):
        values = {k: out[k][i] for k in SPECS}
        t, td, rh = (values[k] for k in ("temperature_2m", "dew_point_2m", "relative_humidity_2m"))
        derived = []
        if t is not None and td is not None:
            if td > t + .5:
                values["dew_point_2m"] = out["dew_point_2m"][i] = None
            else:
                if td > t:
                    values["dew_point_2m"] = out["dew_point_2m"][i] = td = t
                    derived.append("dew_point_2m")
                if rh is None:
                    from .mos import humidity
                    values["relative_humidity_2m"] = out["relative_humidity_2m"][i] = humidity(t, td)
                    derived.append("relative_humidity_2m")
        quality.append({"values": values, "derived": derived, "stamp": stamp})
    return dict(data, hourly=out, hourly_units=units), quality


def from_mos(q, row):
    """Station MOS is based on checked IFS data, not on placeholder fields."""
    if row.temp_source == "MOS" and row.mos_values:
        for name in ("temperature_2m", "dew_point_2m", "relative_humidity_2m"):
            value = getattr(row, name)
            if valid(value):
                q["values"][name] = value
                q["derived"].append(name)
    if row.wind_source == "MOS" and row.mos_values:
        for name in ("wind_speed_10m", "wind_direction_10m"):
            value = getattr(row, name)
            if valid(value):
                q["values"][name] = value
                q["derived"].append(name)


def available(q, required):
    return all(q["values"].get(k) is not None for k in required)


def contiguous(rows, context, parse):
    """Do not allow a partially missing hour to contribute to temporal corrections."""
    block = []
    for row in rows:
        if not context.get(row.forecast_time, False):
            if block:
                yield block
                block = []
            continue
        if block and parse(row.forecast_time)-parse(block[-1].forecast_time) != timedelta(hours=1):
            yield block
            block = []
        block.append(row)
    if block:
        yield block


def finalise(row, q, ifs_value=None):
    """Mask invalid fields and unsubstantiated derived results at product boundary."""
    values = q["values"]
    missing = sorted(k for k, v in values.items() if v is None)
    surface_ok = available(q, SURFACE)
    cloud_ok = available(q, CLOUD)
    prob_ok = available(q, PROB)
    meta = dict(row.mos_values or {})
    # For incomplete context keep same-hour direct visibility, not a calculation
    # based on synthetic thermodynamic or wind defaults.
    raw = values["visibility"]
    if raw is None:
        row.visibility_raw = None
        row.visibility_m = ifs_value
        row.vis_source = "IFS · trực tiếp" if ifs_value is not None else "Thiếu dữ liệu"
        row.station_calibrated = row.vvtx_calibrated = row.mos_visibility = False
    elif not surface_ok:
        row.visibility_m = raw if ifs_value is None else min(raw, ifs_value)
        if ifs_value is not None and ifs_value < raw:
            row.vis_source = "IFS · trực tiếp"
        else:
            row.vis_source = "Nguồn nền · thiếu biến hiệu chỉnh"
        row.station_calibrated = row.vvtx_calibrated = row.mos_visibility = False
    if not surface_ok:
        for k in ("fog_context", "mist_adjust", "dense_mist", "regime_visibility"):
            meta.pop(k, None)
        row.drizzle_risk = False

    # Preserve a direct, valid precipitation total, including trace amounts.
    # The filtered rainfall used internally by classification is not a measurement.
    for name in RAIN_FIELDS:
        setattr(row, name, values[name])
    for name in missing:
        if name not in ("visibility", *RAIN_FIELDS):
            setattr(row, ATTR.get(name, name), None)
    if row.temperature_2m is None or row.dew_point_2m is None:
        row.relative_humidity_2m = None
    if row.wind_speed_10m is None or row.wind_direction_10m is None:
        row.wind_source = "Thiếu dữ liệu gió"
    if row.temperature_2m is None or row.dew_point_2m is None:
        row.temp_source = "Thiếu dữ liệu nhiệt ẩm"

    cover = values["cloud_cover"]
    layers = [values[k] for k in ("cloud_cover_low", "cloud_cover_mid", "cloud_cover_high")]
    status = "estimated"
    if cover == 0 and all(v in (None, 0) for v in layers):
        status = "conflict" if values["weather_code"] in (51,53,55,56,57,61,63,65,66,67,80,81,82,95,96,99) or (values["precipitation"] or 0) >= .1 else "clear"
    elif cover is not None and any(v is not None and v > cover + 5 for v in layers):
        status = "conflict"
    elif not cloud_ok:
        status = "missing"
    elif (row.weather_code in (51, 53, 55, 56, 57) and
          row.estimated_cloud_base_ft > 2500 and (values["cloud_cover_low"] or 0) < 25):
        # Mưa phùn kèm chân mây ước tính rất cao: flag instead of inventing a height.
        status = "conflict"
    if status != "estimated":
        row.estimated_cloud_base_ft = row.estimated_cloud_top_ft = None
        row.cloud_type_hint = "Không mây theo mô hình" if status == "clear" else "Chưa đủ căn cứ"
    if not prob_ok:
        row.confidence_note = "Thiếu dữ liệu đầu vào; không đánh giá độ tin cậy của xác suất."
        row.pop_calibrated = row.thunder_probability = None
        row.rain_level = "Thiếu dữ liệu"
        row.convection_alert = "Chưa đủ dữ liệu"
        for name in ("moisture_score", "cloud_score", "model_rain_score", "instability_score", "lifting_score"):
            setattr(row, name, None)
    result = {"version": VERSION, "missing": missing, "derived": sorted(set(q["derived"])),
              "surface_ok": surface_ok, "cloud": status, "probability_ok": prob_ok,
              "direct_visibility_only": raw is None or not surface_ok}
    row.mos_values = dict(meta, quality_control=result)
    return row
