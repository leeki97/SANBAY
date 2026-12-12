"""Lát cắt IFS tại sân bay và bốn điểm cách 2 độ theo các hướng chính."""
import math
from meteo_limit import gate, Limited
from airports import OPEN_METEO_URL,TIMEZONE,FORECAST_DAYS

FIELDS = {"pressure_msl":"hPa","surface_pressure":"hPa","temperature_850hPa":"°C",
          "relative_humidity_850hPa":"%","relative_humidity_700hPa":"%",
          "vertical_velocity_700hPa":"m/s","geopotential_height_500hPa":"m"}
for level in (925,850,700,500,200):
    FIELDS[f"wind_direction_{level}hPa"]="°"
    FIELDS[f"wind_speed_{level}hPa"]="m/s"


FIELDS.update({"temperature_925hPa":"°C","relative_humidity_925hPa":"%",
               "temperature_2m":"°C","geopotential_height_700hPa":"m",
               "precipitation":"mm","wind_speed_10m":"m/s","wind_direction_10m":"°"})

def params(lat,lon):
    points=[(lat,lon),(lat+2,lon),(lat-2,lon),(lat,lon+2),(lat,lon-2)]
    return dict(latitude=",".join(f"{a:.4f}" for a,b in points),
                longitude=",".join(f"{b:.4f}" for a,b in points),
                hourly=",".join(FIELDS),wind_speed_unit="ms",models="ecmwf_ifs025",
                timezone=TIMEZONE,forecast_days=FORECAST_DAYS,past_days=1)


def read_point(item):
    if item.get("utc_offset_seconds") != 25200:
        return {}
    h, units = item["hourly"], item["hourly_units"]
    result = {}
    for i, stamp in enumerate(h["time"]):
        values = {}
        for k, unit in FIELDS.items():
            series = h.get(k) or []
            x = series[i] if i < len(series) else None
            if units.get(k) != unit or not isinstance(x,(int,float)) or not math.isfinite(x):
                continue
            if k.startswith("relative_humidity") and not 0 <= x <= 100:
                continue
            if k.startswith("wind_speed") and x < 0:
                continue
            if k.startswith("wind_direction") and not 0 <= x <= 360:
                continue
            values[k] = x
        point = {"p":values.get("pressure_msl"),"ps":values.get("surface_pressure")}
        for field,key in (("temperature_2m","t2"),("precipitation","rain"),
                          ("wind_speed_10m","s10"),("wind_direction_10m","d10")):
            if field in values:
                point[key]=values[field]
        for level in (925,850,700,500,200):
            if values.get("surface_pressure",0) <= level:
                continue
            for name,key in (("wind_speed","s"),("wind_direction","d"),("temperature","t"),
                             ("relative_humidity","rh"),("vertical_velocity","w"),("geopotential_height","z")):
                value = values.get(f"{name}_{level}hPa")
                if value is not None:
                    point[key+str(level)] = value
        result[stamp] = point
    return result


def analyze(grid, lat, lon):
    if not isinstance(grid,list) or len(grid)!=5:
        return {}
    coords=[(lat,lon),(lat+2,lon),(lat-2,lon),(lat,lon+2),(lat,lon-2)]
    for point,(a,b) in zip(grid,coords):
        if abs(point["latitude"]-a)>.5 or abs(point["longitude"]-b)>.5:
            return {}
    center,north,south,east,west=map(read_point,grid)
    dx=111200*(grid[3]["longitude"]-grid[4]["longitude"])*math.cos(math.radians(lat))
    dy=111200*(grid[1]["latitude"]-grid[2]["latitude"])

    def component(point, trig):
        if "s700" in point and "d700" in point:
            return -point["s700"]*trig(math.radians(point["d700"]))

    for stamp,c in center.items():
        n,s,e,w = [g.get(stamp,{}) for g in (north,south,east,west)]
        for key,left,right in (("ns",n,s),("ew",e,w)):
            if left.get("p") is not None and right.get("p") is not None:
                c[key]=round(left["p"]-right["p"],2)
        if all("z500" in p for p in (e,w,c)):
            c["zDiff"]=round(c["z500"]-(e["z500"]+w["z500"])/2,1)
        ue,uw,vn,vs=component(e,math.sin),component(w,math.sin),component(n,math.cos),component(s,math.cos)
        if None not in (ue,uw,vn,vs):
            c["conv"]=round(-1e5*((ue-uw)/dx+(vn-vs)/dy),3)
    return center


def fetch(lat,lon):
    import requests
    res=gate.get(OPEN_METEO_URL,params=params(lat,lon),timeout=(4,12))
    res.raise_for_status()
    return analyze(res.json(),lat,lon)
