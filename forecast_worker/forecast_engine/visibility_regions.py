"""Chỉ áp dụng hệ số tại sân bay có dữ liệu của chính trạm đó."""
from .mos import models

LOCAL_CODES = frozenset(("VVTX", "VVCT", "VVDN", "VVPC"))
SUPPORTED = frozenset(models()) | {"VVPL"}


def predict(code, adjacent_m, **inputs):
    if code == "VVTX":
        from .visibility_vvtx import estimate_vvtx
        return estimate_vvtx(apply_local_fog=False, **inputs)
    if code in LOCAL_CODES:
        from .visibility_stations import estimate_station
        return estimate_station(code, **inputs)
    return min(10000., max(0., inputs["visibility_m"]))
