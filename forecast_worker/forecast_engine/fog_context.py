"""Chẩn đoán thực nghiệm. Giờ liền kề phải thuộc cùng chuỗi dự báo."""
from datetime import timedelta
from math import isfinite


def valid(x):
    return type(x) in (int, float) and isfinite(x)


def surface(data):
    h, units = data["hourly"], data.get("hourly_units", {})
    def value(k, i, low, high, allowed):
        a = h.get(k) or ()
        if units.get(k) not in allowed or i < 0 or i >= len(a):
            return None
        v = a[i]
        return v if valid(v) and low <= v <= high else None

    out = {}
    for i,t in enumerate(h["time"]):
        row = {}
        for n in (6,24):
            if i+1 < n:
                continue
            vals = [value("precipitation",j,0,1000,("mm",)) for j in range(i+1-n,i+1)]
            if None not in vals:
                row["rain"+str(n)] = round(sum(vals),3)
        def soil(j):
            return value("soil_moisture_0_to_1cm",j,0,1,("m³/m³","m3/m3"))
        now, old = soil(i), soil(i-6)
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


def refine(candidate, base, raw, neighbors, spread, ground):
    """VVTX only. Never erase a direct low IFS forecast or generate missing hours."""
    if raw < 1000 or candidate >= 1000 or base <= candidate:
        return candidate
    a,b,c,d = neighbors
    def low(v):
        return valid(v) and 0 <= v <= 2000
    sustained = (low(raw) or (low(a) and low(b)) or (low(c) and low(d))
                 or (low(b) and low(c)))
    # Bỏ hiệu ứng lan từ một giờ đơn lẻ khi lớp sát đất chưa đủ ẩm.
    if not sustained and spread > (.9 if wet(ground) else .5):
        return base
    # Nội suy liên tục. 525 m là trung vị METAR VVTX dưới 1 km.
    # Không suy ra mức cực thấp chỉ vì giờ bên cạnh có tầm nhìn rất thấp.
    if candidate < 200:
        adjusted = 525 + .25*candidate
    elif candidate < 500:
        adjusted = 575 + .5*(candidate-200)
    else:
        adjusted = 725 + .55*(candidate-500)
    return min(base,adjusted)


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
