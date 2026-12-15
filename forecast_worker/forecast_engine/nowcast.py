"""Hiệu chỉnh tầm nhìn VVTX 1–3 giờ bằng quan trắc, theo gói 3H."""
from math import isfinite


def visibility_3h(baseline_m, observed_m, lead_hours):
    """Trả về tầm nhìn ngang theo mét, hoặc None khi dự báo nền thiếu."""
    if lead_hours not in (1, 2, 3):
        raise ValueError("Hạn dự báo phải là 1, 2 hoặc 3 giờ.")
    if not isfinite(observed_m) or observed_m < 0:
        raise ValueError("Tầm nhìn quan trắc phải là số mét không âm.")
    if baseline_m is None or not isfinite(baseline_m) or baseline_m < 0:
        return None
    obs = min(10000, observed_m)
    base = min(10000, baseline_m)
    if obs < 1000:
        k = (0, .05, .10)[lead_hours - 1]
        return (obs + 50) ** (1 - k) * (base + 50) ** k - 50
    weights = (.85, .65, .45) if obs < 5000 else (1, 1, .75)
    weight = weights[lead_hours - 1]
    return weight * obs + (1 - weight) * base
