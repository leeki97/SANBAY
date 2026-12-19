"""Thử nghiệm theo giờ. Không dùng mùa hay hoàn lưu đơn lẻ để suy ra sương."""
from datetime import timedelta
from math import isfinite
from .fog_context import wet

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


def adjust(rows, code, site, ground, profiles, parse):
    """Giới hạn cường độ điều chỉnh. Không đặt sàn cho tầm nhìn mù dày."""
    terrain = site.get("terrain")
    if code not in ZONE or terrain not in TERRAIN:
        return
    previous = None
    for f in rows:
        prev, previous = previous, f
        t = parse(f.forecast_time)
        if prev is None or t - parse(prev.forecast_time) != timedelta(hours=1):
            continue
        v = f.visibility_m
        if v is None or not 200 <= v < 10000 or (f.mos_values or {}).get("regime_visibility"):
            continue
        pair = (prev, f)
        if not all(92 <= x.relative_humidity_2m <= 100 and
                   0 <= x.temperature_2m - x.dew_point_2m <= 1.4 for x in pair):
            continue
        speed = max(x.wind_speed_10m / (1 if x.wind_unit in ("ms", "m/s") else 3.6) for x in pair)
        low = all(x.cloud_cover_low >= 70 for x in pair)
        drizzle = low and all(x.drizzle_risk or x.weather_code in (51, 53, 55, 56, 57) for x in pair)
        night = t.hour < 8 or t.hour >= 19
        moist = wet(ground.get(f.forecast_time, {}))
        mode = circulation(profiles.get(f.forecast_time, {}))
        if mode != circulation(profiles.get(prev.forecast_time, {})):
            mode = ""
        period = season(code, t.month)
        cool = period in ("Mùa đông", "Cuối đông và xuân")
        rainy = period in ("Mùa mưa", "Mưa thu đông")
        if drizzle and speed <= 5 and max(f.precipitation, f.rain, f.showers) < .5:
            reason = "Mưa phùn, mây thấp kéo dài"
            weight = .13 + .05 * cool + .03 * (terrain == "coastal")
        elif low and mode and max(f.precipitation, f.rain, f.showers) >= .2:
            reason = "Mưa trong lớp ẩm"
            weight = .08 + .05 * rainy
        elif (night and speed <= min(2, site["wind_cap_kmh"]/3.6)
              and prev.temperature_2m > f.temperature_2m and prev.cloud_cover <= 55
              and all(max(x.precipitation,x.rain,x.showers) < .1 for x in pair)):
            reason = "Lạnh đi ban đêm, gió yếu"
            weight = .08 + .06 * (terrain == "valley_basin") + .03 * cool
        elif low and terrain == "highland" and f.estimated_cloud_base_ft <= 500 and speed <= 4:
            reason = "Mây thấp trên cao nguyên"
            weight = .10 + .05 * rainy
        elif low and mode and terrain == "coastal" and 1 <= speed <= 6:
            lo, hi = (110, 180) if code == "VVPT" else (45, 135)
            if not all(lo <= x.wind_direction_10m <= hi for x in pair):
                continue
            reason = "Gió ẩm ven biển, mây thấp"
            weight = .08 + .04 * (cool or rainy)
        else:
            continue
        saturation = min(1, (f.relative_humidity_2m-92)/7,
                         max(0, (1.4-f.temperature_2m+f.dew_point_2m)/1.2))
        reduction = min(.28, weight + .04*moist + .05*bool(mode))*saturation
        if reduction < .01:
            continue
        f.visibility_m = round(v*(1-reduction), 1)
        info = dict(before=v, reason=" · ".join(filter(None, (reason, mode))),
                    season=period, terrain=TERRAIN[terrain])
        f.mos_values = dict(f.mos_values or {}, regime_visibility=info)
