"""Chẩn đoán thực nghiệm. Giờ liền kề phải thuộc cùng chuỗi dự báo."""
from datetime import datetime, timedelta
from math import isfinite


def valid(x):
    return type(x) in (int, float) and isfinite(x)


def surface(data):
    h, units = data["hourly"], data.get("hourly_units", {})
    if data.get("utc_offset_seconds") != 25200:
        return {}
    times=[datetime.fromisoformat(s.replace("Z","+00:00")) for s in h["time"]]
    def consecutive(i,n):
        return i+1>=n and all(times[j]-times[j-1]==timedelta(hours=1) for j in range(i+2-n,i+1))
    def value(k, i, low, high, allowed):
        a = h.get(k) or ()
        if units.get(k) not in allowed or i < 0 or i >= len(a):
            return None
        v = a[i]
        return v if valid(v) and low <= v <= high else None

    out = {}
    for i,t in enumerate(h["time"]):
        row = {}
        for n in (3,6,12,24):
            if not consecutive(i,n):
                continue
            vals = [value("precipitation",j,0,1000,("mm",)) for j in range(i+1-n,i+1)]
            if None not in vals:
                row["rain"+str(n)] = round(sum(vals),3)
        def soil(j):
            return value("soil_moisture_0_to_1cm",j,0,1,("m³/m³","m3/m3"))
        now, old = soil(i), soil(i-6) if consecutive(i,7) else None
        if now is not None:
            row["soil"] = now
            if old is not None:
                row["change"] = round(now-old,4)
        skin = value("soil_temperature_0cm",i,-70,85,("°C",))
        if skin is not None:
            row["skin"] = skin
        out[t] = row
    return out


def wet(row):
    # Tránh dùng chung một ngưỡng độ ẩm tuyệt đối cho mọi loại đất.
    return (row.get("rain6",0) >= 1 or row.get("rain24",0) >= 5
            or row.get("change",0) >= .02)


def low_visibility(data, source, parse, ground):
    """Thử nghiệm cho mọi trạm. Chỉ dùng mốc gốc trong cùng phản hồi."""
    h, units = data.get("hourly", {}), data.get("hourly_units", {})
    if units.get("visibility") != "m" or data.get("utc_offset_seconds") != 25200:
        return {}
    times = h.get("time") or []
    def read(key, i, unit):
        values = h.get(key) or ()
        if units.get(key) != unit or i >= len(values) or not valid(values[i]):
            return None
        return values[i]

    raw = {}
    for i, stamp in enumerate(times):
        try:
            dt = parse(stamp)
        except (TypeError, ValueError, AttributeError):
            continue
        v = read("visibility", i, "m")
        if v is not None and 0 <= v <= 200000:
            raw[dt] = (i, v)

    result = {}
    step = timedelta(hours=1)
    for dt, (i, v) in raw.items():
        if v < 200:
            result[dt] = (v, source)
            continue
        if dt-step not in raw or dt+step not in raw:
            continue
        a, b = raw[dt-step], raw[dt+step]
        # Nối một giờ tăng đột ngột. Chọn phía ít nghiêm trọng hơn.
        target = max(a[1], b[1])
        if target >= min(1000, v) or target <= 0:
            continue
        wind_unit = units.get("wind_speed_10m")
        if wind_unit not in ("m/s", "km/h"):
            continue
        seq = []
        for j in (a[0], i, b[0]):
            t = read("temperature_2m", j, "°C")
            td = read("dew_point_2m", j, "°C")
            wind = read("wind_speed_10m", j, wind_unit)
            rain = read("precipitation", j, "mm")
            if None in (t, td, wind, rain) or not (-60 <= td <= t <= 60):
                break
            speed = wind / 3.6 if wind_unit == "km/h" else wind
            if t-td > .8 or not 0 <= speed <= 6 or not 0 <= rain < .5:
                break
            seq.append((t, td, speed, rain))
        if len(seq) != 3:
            continue
        t, td, speed, rain = seq[1]
        if t-td > .5:
            continue
        code = read("weather_code", i, "wmo code")
        if code not in (0,1,2,3,45,48,51,53,55,56,57):
            continue
        cloud = read("cloud_cover_low", i, "%")
        sky = read("cloud_cover", a[0], "%")
        surface_info = ground.get(dt, {})
        dry = all(r[3] < .2 for r in seq)
        if code in (45, 48):
            kind = "sương mù"
        elif code in (51,53,55,56,57) and cloud is not None and 80 <= cloud <= 100 and speed <= 3:
            kind = "mưa phùn"
        elif (dry and (dt.hour <= 7 or dt.hour >= 19) and max(r[2] for r in seq) <= 2
              and sky is not None and 0 <= sky <= 55 and seq[0][0]-t >= .3
              and (wet(surface_info) or t-td <= .2)):
            kind = "bức xạ"
        elif (dry and min(r[2] for r in seq) >= 2 and surface_info.get("skin", 100) < td
              and td >= seq[0][1]):
            directions = [read("wind_direction_10m", j, "°") for j in (a[0], i, b[0])]
            if not all(d is not None and 0 <= d <= 360 for d in directions):
                continue
            if any(abs((d-directions[1]+180)%360-180) > 45 for d in directions):
                continue
            kind = "bình lưu"
        else:
            continue
        result[dt] = (target, source + " · thử nghiệm 3 giờ · " + kind)
    return result


def annotate(rows, context, parse, fog, lat):
    prior = {}
    for f in rows:
        dt = parse(f.forecast_time)
        info = dict(context.get(f.forecast_time,{}))
        prev = [prior.get(dt-timedelta(hours=k)) for k in (2,1)]
        prior[dt] = f
        speed = lambda r: r.wind_speed_10m * (1 if r.wind_unit in ("m/s","ms") else 1/3.6)
        if fog(f,lat) == "FG":
            info["kind"] = "Chưa rõ cơ chế"
            if f.drizzle_risk or f.weather_code in (51,53,55,56,57):
                info["kind"] = "Kèm mưa phùn"
            elif all(prev):
                seq = prev+[f]
                night = dt.hour <= 7 or dt.hour >= 19
                cooling = prev[0].temperature_2m - f.temperature_2m
                calm = max(speed(r) for r in seq) <= 2
                moist = min(r.relative_humidity_2m for r in seq[-2:]) >= 90
                stable = all(abs((r.wind_direction_10m-f.wind_direction_10m+180)%360-180)
                             <=45 and 2 <= speed(r) <= 8 for r in seq)
                dry = all(max(r.precipitation,r.rain,r.showers)<.2 for r in seq)
                if (dry and night and calm and moist and cooling >= .5
                        and min(r.cloud_cover for r in prev)<=55):
                    info["kind"] = "Có thể do bức xạ"
                elif (dry and stable and moist and "skin" in info
                      and info["skin"] < f.dew_point_2m
                      and f.dew_point_2m >= prev[0].dew_point_2m):
                    info["kind"] = "Có thể do bình lưu"
        if info:
            f.mos_values = dict(f.mos_values or {}, fog_context=info)

