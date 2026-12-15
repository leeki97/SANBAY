"""Ghép dự báo tại cùng tọa độ sân bay theo giờ Việt Nam."""
import math
from statistics import median

from mos import humidity

MODELS = {"ecmwf_ifs": "IFS", "icon_global": "ICON", "gfs_global": "GFS"}
FIELDS = "temperature_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,visibility"


def merge_local(base, extra):
    if base.get("utc_offset_seconds") != 25200 or extra.get("utc_offset_seconds") != 25200:
        return base, {}
    h, units = extra["hourly"], extra["hourly_units"]
    if base["hourly_units"].get("wind_speed_10m") != "km/h":
        return base, {}
    times = {stamp: i for i, stamp in enumerate(h["time"])}
    out = {k: list(v) for k, v in base["hourly"].items()}
    n = len(out["time"])
    sources = {}

    def read(field, model, i, unit, low, high):
        key = field + "_" + model
        series = h.get(key) or ()
        if i >= len(series) or not isinstance(series[i], (int, float)):
            return None
        value = series[i]
        if unit == "km/h" and units.get(key) == "m/s":
            value *= 3.6
        elif units.get(key) != unit:
            return None
        return value if low <= value <= high else None

    for j, stamp in enumerate(out["time"]):
        i = times.get(stamp)
        if i is None:
            continue
        temps, winds, vis = {}, {}, {}
        for model, label in MODELS.items():
            t = read("temperature_2m", model, i, "°C", -90, 65)
            td = read("dew_point_2m", model, i, "°C", -100, 65)
            if t is not None and td is not None:
                temps[label] = (t, min(t, td))
            speed = read("wind_speed_10m", model, i, "km/h", 0, 500)
            angle = read("wind_direction_10m", model, i, "°", 0, 360)
            if speed is not None and angle is not None:
                winds[label] = (speed, math.radians(angle))
            distance = read("visibility", model, i, "m", 0, 200000)
            if distance is not None:
                vis[label] = distance

        if temps:
            t, td = map(median, zip(*temps.values()))
            out["temperature_2m"][j] = t
            out["dew_point_2m"][j] = td
            out["relative_humidity_2m"][j] = humidity(t, td)
        if winds:
            speed = median(v for v, _ in winds.values())
            x = sum(v * math.cos(a) for v, a in winds.values())
            y = sum(v * math.sin(a) for v, a in winds.values())
            out["wind_speed_10m"][j] = speed
            if math.hypot(x, y) > 1e-6:
                out["wind_direction_10m"][j] = math.degrees(math.atan2(y, x)) % 360
            gust = out.setdefault("wind_gusts_10m", [None] * n)
            gust[j] = max(speed, gust[j] or 0)
        # Không lấy trung bình tầm nhìn vì có thể xóa tín hiệu sương mù.
        source = next(iter(vis), "Best Match")
        if vis:
            out.setdefault("visibility", [None] * n)[j] = vis[source]
        sources[stamp] = ("+".join(temps) or "Best Match", "+".join(winds) or "Best Match", source)
    return dict(base, hourly=out), sources
