"""Trường dữ liệu và tọa độ dùng chung giữa bước tải và bước tính."""

SYNOPTIC_FIELDS = {"pressure_msl":"hPa","surface_pressure":"hPa","temperature_850hPa":"°C",
          "relative_humidity_850hPa":"%","relative_humidity_700hPa":"%",
          "vertical_velocity_700hPa":"m/s","geopotential_height_500hPa":"m"}
for level in (925,850,700,500,200):
    SYNOPTIC_FIELDS[f"wind_direction_{level}hPa"]="°"
    SYNOPTIC_FIELDS[f"wind_speed_{level}hPa"]="m/s"


SYNOPTIC_FIELDS.update({"temperature_925hPa":"°C","relative_humidity_925hPa":"%",
               "temperature_2m":"°C","geopotential_height_700hPa":"m",
               "precipitation":"mm","wind_speed_10m":"m/s","wind_direction_10m":"°"})

YS=(6,11,16,21,26)
XS=(96,101,106,111,116)
POINTS=[(y,x) for y in YS for x in XS]
GRID_FIELDS=[k for k in SYNOPTIC_FIELDS if k not in ("wind_speed_10m","wind_direction_10m","precipitation","geopotential_height_700hPa")]


IFS_STATION_FIELDS = "visibility temperature_2m dew_point_2m cloud_cover_low wind_speed_10m precipitation weather_code wind_direction_10m wind_gusts_10m cloud_cover pressure_msl".split()
EXTRA_MODELS = {"ecmwf_ifs": "IFS", "icon_global": "ICON", "gfs_global": "GFS"}
EXTRA_FIELDS = "temperature_2m,dew_point_2m,wind_speed_10m,wind_direction_10m,visibility"

# Các trạm cần bộ biến IFS mở rộng ngay cả khi thay hệ số hiệu chỉnh.
IFS_STATION_CODES = frozenset((
    "VVBM", "VVCI", "VVCR", "VVCT", "VVDN", "VVNB", "VVPC",
    "VVPK", "VVPL", "VVTH", "VVTX", "VVVH", "VVTS",
))
