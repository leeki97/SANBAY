"""Thử nghiệm theo giờ. Không dùng mùa hay hoàn lưu đơn lẻ để suy ra sương."""
from datetime import timedelta
from math import isfinite, radians, sin, cos, pi
from .fog_context import valid

REGIONS = {
    "north": "VVMC VVYB VVKP VVNB VNHL VVGL VVCI",
    "north_central": "VVTX VVVH VVDH",
    "coast": "VVDN VVCA VVPC VVTH VVCR",
    "south_coast": "VVPR VVPT",
    "plateau": "VVPL VVBM",
    "south": "VVBH VVTS VVCT",
}
ZONE = {code: key for key, codes in REGIONS.items() for code in codes.split()}
TERRAIN = {"valley_basin": "Vùng trũng", "delta": "Đồng bằng",
           "highland": "Cao nguyên", "coastal": "Ven biển"}


def season(code, month):
    zone = ZONE.get(code)
    if zone in ("plateau", "south"):
        return "Mùa mưa" if 5 <= month <= 10 else "Giao mùa" if month in (4, 11) else "Mùa khô"
    if zone in ("coast", "south_coast"):
        if 9 <= month <= (11 if zone == "south_coast" else 12):
            return "Mưa thu đông"
        if 5 <= month <= 8:
            return "Giao mùa" if zone == "south_coast" else "Mùa hè"
        return "Giao mùa" if month == 4 and zone == "coast" else "Mùa khô"
    if zone == "north_central" and 9 <= month <= 11:
        return "Mưa thu đông"
    if month in (11, 12, 1):
        return "Mùa đông"
    return "Cuối đông và xuân" if month <= 4 else "Mùa hè" if month <= 9 else "Giao mùa"


def circulation(p):
    def value(key):
        x = p.get(key)
        return x if isinstance(x, (float, int)) and isfinite(x) else float("nan")
    if value("rh850") < 80 or not isfinite(value("rh850")):
        return ""
    if (value("div850") <= -.5 and value("conv") >= .5
            and value("rh700") >= 70 and value("w700") >= .03):
        return "Hội tụ ẩm 850–700 hPa"
    if value("s850") >= 2 and value("coherence850") >= .65:
        d = value("d850")
        if 45 <= d <= 135:
            return "Dòng Đông ẩm 850 hPa"
        if 195 <= d <= 265:
            return "Dòng Tây Nam ẩm 850 hPa"
    return ""


# Hướng gió từ biển ước tính theo đoạn bờ, chỉ dùng làm bằng chứng phụ.
# Hệ số thử nghiệm, không phải đường hồi quy METAR cho từng sân bay.
SEA = {
    "VVMC": (90, 180), "VVCI": (70, 160), "VVVH": (45, 130),
    "VVDH": (35, 125), "VVDN": (20, 115), "VVCA": (30, 120),
    "VVPC": (45, 130), "VVTH": (45, 135), "VVCR": (45, 135),
    "VVPR": (60, 150), "VVPT": (110, 180),
}


def sun_height_sine(site, t):
    """Xấp xỉ theo tọa độ sân bay, giờ địa phương UTC+7."""
    phase = 2*pi*(t.timetuple().tm_yday-81)/365
    dec = radians(23.44)*sin(phase)
    lat = radians(site["lat"])
    correction = (9.87*sin(2*phase)-7.53*cos(phase)-1.5*sin(phase))/60
    angle = radians(15*(t.hour+t.minute/60+correction-12)+site["lon"]-105)
    return sin(lat)*sin(dec)+cos(lat)*cos(dec)*cos(angle)


def speed(row):
    if not valid(row.wind_speed_10m) or row.wind_speed_10m < 0:
        return None
    if row.wind_unit in ("ms", "m/s"):
        return row.wind_speed_10m
    if row.wind_unit in ("kmh", "km/h"):
        return row.wind_speed_10m/3.6


def moisture(info):
    # Các khoảng tích lũy chồng nhau, dùng mức lớn nhất, không cộng dồn.
    values = [info[k]/limit for k, limit in
              (("rain3", 1), ("rain6", 2), ("rain12", 4), ("rain24", 6), ("change", .03))
              if valid(info.get(k))]
    return min(1., max([0.] + values))


def estimate(pair, code, site, info, profiles, t):
    prev, f = pair
    terrain = site["terrain"]
    v = f.visibility_m
    # Giữ nguyên tầm nhìn thấp đã xử lý và giá trị bị kiểm duyệt ở 10 km.
    if not valid(v) or not 1000 <= v < 10000:
        return
    for r in pair:
        if not all(valid(x) for x in (r.temperature_2m, r.dew_point_2m,
                r.relative_humidity_2m, r.cloud_cover_low, r.cloud_cover,
                r.precipitation, r.rain, r.showers, speed(r))):
            return
        if not (0 <= r.relative_humidity_2m <= 100 and
                0 <= r.temperature_2m-r.dew_point_2m <= 1.4 and
                r.relative_humidity_2m >= 92):
            return
    winds = [speed(r) for r in pair]
    max_wind = max(winds)
    rain = [max(r.precipitation, r.rain, r.showers) for r in pair]
    low = all(r.cloud_cover_low >= 70 for r in pair)
    drizzle = low and all(r.drizzle_risk or r.weather_code in (51,53,55,56,57) for r in pair)
    modes = [circulation(profiles.get(r.forecast_time) or {}) for r in pair]
    mode = modes[0] if modes[0] == modes[1] else ""
    period = season(code, t.month)
    cool = period in ("Mùa đông", "Cuối đông và xuân")
    rainy = period in ("Mùa mưa", "Mưa thu đông")
    soil = moisture(info)
    sector = SEA.get(code)
    onshore = sector and all(valid(r.wind_direction_10m) and
                             sector[0] <= r.wind_direction_10m <= sector[1] for r in pair)
    stable = all(valid(r.wind_direction_10m) and 0 <= r.wind_direction_10m <= 360 for r in pair)
    stable = stable and abs((prev.wind_direction_10m-f.wind_direction_10m+180)%360-180) <= 45
    cold_surface = valid(info.get("skin")) and info["skin"] < f.dew_point_2m
    cap = site["wind_cap_kmh"]/3.6
    # Một cơ chế cho mỗi giờ. Hệ số địa phương lấy từ cấu hình sân bay.
    if min(rain) >= 1 and rain[-1] >= 5 and low:
        reason = "Mưa mạnh kéo dài"
        weight = .12 + .12*min(1.,rain[-1]/20) + .04*rainy
    elif drizzle and max_wind <= 5 and max(rain) < .5:
        reason = "Mưa phùn, mây thấp kéo dài"
        weight = .13 + .05*cool + .03*bool(onshore)
    elif low and mode and rain[-1] >= .2:
        reason = "Mưa trong lớp ẩm"
        weight = .08 + .05*rainy
    elif (sun_height_sine(site,t) < .08 and max_wind <= cap and
          prev.temperature_2m-f.temperature_2m >= .2 and prev.cloud_cover <= 55
          and max(rain) < .1):
        reason = "Lạnh đi về đêm, gió yếu"
        weight = .08 + .06*(terrain=="valley_basin") + .03*cool + .04*(1-max_wind/cap)
    elif (low and terrain=="highland" and max_wind <= 4 and
          all(valid(r.estimated_cloud_base_ft) and 0 <= r.estimated_cloud_base_ft <= 500 for r in pair)):
        reason = "Mây thấp trên cao nguyên"
        weight = .10 + .05*rainy
    elif (low and stable and min(winds) >= 1 and max_wind <= 6 and max(rain)<.2
          and f.dew_point_2m >= prev.dew_point_2m and (cold_surface or (mode and onshore))):
        reason = "Gió ẩm từ biển" if onshore else "Bình lưu trên bề mặt lạnh"
        weight = .08 + .04*(cool or rainy) + .04*bool(onshore and cold_surface)
    else:
        return
    sat = max(0., min(1., (f.relative_humidity_2m-92)/7,
                      (1.4-(f.temperature_2m-f.dew_point_2m))/1.2))
    weight += .04*soil + .05*bool(mode)
    # Làm mượt ảnh hưởng địa phương, không cộng trực tiếp độ lệch km lần hai.
    weight *= 1 - .1*site["fog_bias_km"]
    reduction = sat*weight
    if reduction < .01:
        return
    return dict(before=v, reason=" · ".join(filter(None,(reason,mode))),
                season=period, terrain=TERRAIN[terrain], station=code,
                reduction=round(reduction,5), wetness=round(soil,3))


def adjust(rows, code, site, ground, profiles, parse):
    if code not in ZONE or site.get("terrain") not in TERRAIN or site.get("code") != code:
        return
    for prev, f in zip(rows, rows[1:]):
        t = parse(f.forecast_time)
        if t-parse(prev.forecast_time) != timedelta(hours=1):
            continue
        if (f.mos_values or {}).get("regime_visibility"):
            continue
        info = estimate((prev,f), code, site, ground.get(f.forecast_time,{}), profiles, t)
        if info:
            f.visibility_m = round(info["before"]*(1-info["reduction"]),1)
            f.mos_values = dict(f.mos_values or {}, regime_visibility=info)
