# -*- coding: utf-8 -*-
"""Bảng số liệu từng giờ, kéo chuột ngang và biểu đồ khí tượng hàng không."""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Dict, List, Tuple
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from airports import TIMEZONE
from meteorology import (
    HourlyForecast,
    convert_cloud_ft,
    format_temp_signed,
    parse_local_dt,
    wind_deg_to_dir,
)


_RP5_TABLE_CSS = """<style>
div.rp5-container {
    --rp5-label-width: clamp(108px, 25vw, 148px);
    --rp5-day-height: 34px;
    width: 100%;
    max-height: min(590px, 72vh);
    overflow: auto;
    border: 1px solid #dbe3ed;
    border-radius: 10px;
    background: #fff;
    box-shadow: none;
}
div.rp5-container:focus-visible {
    outline: 2px solid #2563eb;
    outline-offset: 2px;
}
.rp5-container .rp5-table {
    width: max-content;
    min-width: 100%;
    margin: 0;
    border: 0;
    border-spacing: 0;
    border-collapse: separate;
    color: #172b44;
    font-size: 12px;
    font-variant-numeric: tabular-nums;
    line-height: 1.3;
    text-align: center;
}
.rp5-container .rp5-table th,
.rp5-container .rp5-table td {
    box-sizing: border-box;
    padding: 5px 7px;
    border: 0;
    border-right: 1px solid #edf2f7;
    border-bottom: 1px solid #edf2f7;
    text-align: center;
    vertical-align: middle;
    white-space: nowrap;
}
.rp5-container .rp5-table td,
.rp5-container .rp5-table th.hour-cell {
    min-width: 57px;
}
.rp5-container .rp5-table .sticky-col {
    width: var(--rp5-label-width);
    min-width: var(--rp5-label-width);
    max-width: var(--rp5-label-width);
    padding-inline: 10px;
    border-right: 1px solid #d8e2ee !important;
    background: #f5f8fc !important;
    color: #233b55;
    text-align: left !important;
    white-space: normal;
}
.rp5-container .rp5-table .rp5-unit {
    color: #526880;
    font-size: 10px;
    font-weight: 450;
    white-space: nowrap;
}
.rp5-container .rp5-table .sticky-top-day {
    height: var(--rp5-day-height);
}
.rp5-container .rp5-table .sticky-top-hour {
    top: var(--rp5-day-height);
    border-bottom: 1px solid #cddbeb !important;
}
.rp5-container .rp5-table .day-header {
    background: #143457;
    color: #fff;
    font-size: 12px;
    text-align: left;
}
.rp5-container .rp5-table .day-header.day-selected {
    background: #1d4ed8;
}
.rp5-container .rp5-table .day-label {
    position: sticky;
    left: calc(var(--rp5-label-width) + 8px);
    display: inline-block;
}
.rp5-container .rp5-table .day-start-col {
    border-left: 2px solid #b5c7db !important;
}
.rp5-container .rp5-table .hour-cell {
    background: #edf3fa;
    color: #233b55;
    font-weight: 650;
}
.rp5-container .rp5-table .hour-current {
    background: #dbeafe;
    color: #1745a0;
    box-shadow: inset 0 -2px #2563eb;
}
.rp5-container .rp5-table .hour-tag {
    display: block;
    margin-top: 2px;
    font-size: 9px;
    font-weight: 600;
}
.rp5-container .rp5-table .hour-cell.past-hour-col {
    color: #526880;
}
.rp5-container .rp5-table tbody tr:nth-child(even) td {
    background: #f7faff;
}
.rp5-container .rp5-table tbody .section-start > * {
    border-top: 2px solid #cddbeb;
}
.rp5-container .rp5-table td.cloud-hint-cell {
    min-width: 79px;
    max-width: 104px;
    white-space: normal;
    overflow-wrap: anywhere;
    font-size: 11px;
}
</style>"""


def get_selected_day_from_query() -> str | None:
    try:
        val = st.query_params.get("rp5_day", None)
        if isinstance(val, list):
            val = val[0] if val else None
        return str(val).strip() if val else None
    except Exception:
        return None


def get_available_days_24h(forecasts: List[HourlyForecast]) -> List[Tuple[str, str]]:
    """Trả về danh sách (dd/mm, 'Thứ X, dd/mm') theo thứ tự xuất hiện."""
    seen: List[Tuple[str, str]] = []
    viet_days = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    existing_keys = set()
    for fc in forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_key = dt.strftime("%d/%m")
        if day_key not in existing_keys:
            existing_keys.add(day_key)
            seen.append((day_key, f"{viet_days[dt.weekday()]}, {day_key}"))
    return seen


def filter_forecasts_by_day_24h(
    forecasts: List[HourlyForecast], day_str: str | None
) -> List[HourlyForecast]:
    if not day_str:
        return forecasts
    matched = [
        fc for fc in forecasts if parse_local_dt(fc.forecast_time).strftime("%d/%m") == day_str
    ]
    return matched if matched else forecasts


def get_weather_icon(fc: HourlyForecast) -> str:
    if fc.thunder_probability >= 45:
        return "⛈️"
    if fc.pop_calibrated >= 60 or max(fc.precipitation, fc.rain) >= 0.5:
        return "🌧️"
    if fc.pop_calibrated >= 35 or max(fc.precipitation, fc.rain) >= 0.1:
        return "🌦️"
    if fc.cloud_cover >= 75:
        return "☁️"
    if fc.cloud_cover >= 35:
        return "⛅"
    return "☀️"


def get_temp_bg(temp: float) -> str:
    if temp >= 35:
        return "#fee2e2; color:#7f1d1d;"
    if temp >= 30:
        return "#ffedd5; color:#7c2d12;"
    if temp >= 25:
        return "#fef9c3; color:#713f12;"
    if temp >= 20:
        return "#e0f2fe; color:#0c4a6e;"
    return "#dbeafe; color:#1e3a8a;"


def get_pop_bg(pop: float) -> str:
    if pop >= 75:
        return "#fecaca; font-weight:700; color:#7f1d1d;"
    if pop >= 50:
        return "#fed7aa; font-weight:600; color:#7c2d12;"
    if pop >= 30:
        return "#fef9c3; color:#713f12;"
    return "#ffffff; color:#64748b;"


def get_vis_bg(vis_km: float) -> str:
    if vis_km < 0.8:
        return "#fecaca; font-weight:700; color:#7f1d1d;"
    if vis_km < 1.6:
        return "#fed7aa; font-weight:700; color:#7c2d12;"
    if vis_km < 5.0:
        return "#fef08a; font-weight:600; color:#713f12;"
    return "#ffffff; color:#0f172a;"


def get_gust_bg(gust: float, wind_unit_text: str) -> str:
    gust_kmh = gust * 3.6 if wind_unit_text == "m/s" else gust
    if gust_kmh >= 50:
        return "#fecaca; font-weight:700; color:#7f1d1d;"
    if gust_kmh >= 35:
        return "#ffedd5; font-weight:700; color:#9a3412;"
    return "#ffffff; color:#334155;"


def get_ceiling_bg(base_ft: float) -> str:
    if base_ft < 500:
        return "#fecaca; font-weight:700; color:#7f1d1d;"
    if base_ft < 1000:
        return "#fef08a; font-weight:600; color:#713f12;"
    return "#f8fafc; color:#0f172a;"


def render_rp5_horizontal_table(
    forecasts: List[HourlyForecast],
    wind_unit_text: str,
    cloud_unit: str = "ft",
    group_filter: str = "Tất cả thông số",
    selected_day: str | None = None,
    reference_now: datetime | None = None,
    show_past_hours: bool = False,
) -> str:
    if not forecasts:
        return "<p>Không có dữ liệu hiển thị.</p>"

    local_tz = ZoneInfo(TIMEZONE)
    now_local = reference_now or datetime.now(local_tz)
    if now_local.tzinfo is None:
        now_local = now_local.replace(tzinfo=local_tz)
    else:
        now_local = now_local.astimezone(local_tz)

    past_cutoff = now_local.replace(minute=0, second=0, microsecond=0)

    display_forecasts = forecasts
    if not show_past_hours:
        # Giữ dữ liệu của ngày đã chọn nếu cả ngày chỉ có giờ đã qua.
        display_forecasts = [
            fc for fc in forecasts if parse_local_dt(fc.forecast_time) >= past_cutoff
        ] or forecasts

    days_map: Dict[str, List[HourlyForecast]] = {}
    viet_days = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    for fc in display_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_label = f"{viet_days[dt.weekday()]}, {dt.strftime('%d/%m')}"
        days_map.setdefault(day_label, []).append(fc)

    unit_label_pair = "ft / m" if cloud_unit == "ft" else "m / ft"
    wind_unit = html.escape(wind_unit_text)
    active_day = selected_day if selected_day is not None else get_selected_day_from_query()

    header_days = ['<th class="sticky-col sticky-top-day row-title">Ngày</th>']
    for idx_day, (day_label, items) in enumerate(days_map.items()):
        day_sep = " day-start-col" if idx_day > 0 else ""
        day_key = parse_local_dt(items[0].forecast_time).strftime("%d/%m")
        is_sel = " day-selected" if day_key == active_day else ""
        header_days.append(
            f'<th scope="colgroup" colspan="{len(items)}" data-day-key="{day_key}" '
            f'class="day-header sticky-top-day{day_sep}{is_sel}">'
            f'<span class="day-label">{html.escape(day_label)}</span></th>'
        )

    row_labels = {
        "icon": ("Hiện tượng", ""),
        "cloud_hint": ("Mây / Đối lưu", ""),
        "pop": ("Xác suất mưa", "%"),
        "thunder": ("Nguy cơ dông", "%"),
        "rain": ("Lượng mưa", "mm"),
        "temp": ("Nhiệt độ 2 m", "°C"),
        "dew": ("Điểm sương", "°C"),
        "cloud_base": ("Chân mây", unit_label_pair),
        "cloud_top": ("Đỉnh mây", unit_label_pair),
        "wind": ("Gió duy trì", wind_unit),
        "gust": ("Gió giật", wind_unit),
        "rh": ("Độ ẩm 2 m", "%"),
        "vis_cal": ("Tầm nhìn", "km"),
        "vis_raw": ("Tầm nhìn gốc", "km"),
        "cloud_total": ("Mây tổng", "%"),
        "cloud_low": ("Mây thấp", "%"),
        "cloud_mid": ("Mây trung", "%"),
        "cloud_high": ("Mây cao", "%"),
        "rh850": ("Độ ẩm 850 hPa", "%"),
        "press": ("Áp suất", "hPa"),
    }
    rows_by_key: Dict[str, List[str]] = {}
    for key, (label, unit) in row_labels.items():
        unit_label = f' <span class="rp5-unit">({unit})</span>' if unit else ""
        rows_by_key[key] = [f'<th scope="row" class="sticky-col">{label}{unit_label}</th>']
    hour_headers = ['<th class="sticky-col sticky-top-hour row-title">Giờ địa phương</th>']

    fmt_wind = ".1f" if wind_unit_text == "m/s" else ".0f"
    prev_day_str: str | None = None

    for fc in display_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        curr_day_str = dt.strftime("%d/%m")
        sep_cls = " day-start-col" if (prev_day_str is not None and curr_day_str != prev_day_str) else ""
        prev_day_str = curr_day_str

        is_past = dt < past_cutoff
        past_cls = " past-hour-col" if is_past else ""
        cell_cls = f"{sep_cls}{past_cls}".strip()

        rain_val = max(fc.precipitation, fc.rain, fc.showers)
        vis_km = fc.visibility_m / 1000.0
        wind_dir = wind_deg_to_dir(fc.wind_direction_10m)

        if cloud_unit == "ft":
            base_main = f"{fc.estimated_cloud_base_ft:.0f} ft"
            base_sub = f"{int(round(fc.estimated_cloud_base_ft * 0.3048))} m"
            top_main = f"{fc.estimated_cloud_top_ft:.0f} ft"
            top_sub = f"{int(round(fc.estimated_cloud_top_ft * 0.3048))} m"
        else:
            base_main = f"{convert_cloud_ft(fc.estimated_cloud_base_ft, 'm'):.0f} m"
            base_sub = f"{fc.estimated_cloud_base_ft:.0f} ft"
            top_main = f"{convert_cloud_ft(fc.estimated_cloud_top_ft, 'm'):.0f} m"
            top_sub = f"{fc.estimated_cloud_top_ft:.0f} ft"

        if "Cb cao" in fc.convection_alert:
            hint_bg = "#fee2e2; color:#7f1d1d; font-weight:600;"
        elif "Đối lưu mạnh" in fc.convection_alert:
            hint_bg = "#ffedd5; color:#9a3412; font-weight:600;"
        else:
            hint_bg = "#f8fafc; color:#334155;"

        current_cls = " hour-current" if dt == past_cutoff else ""
        hour_badge = '<span class="hour-tag">Đã qua</span>' if is_past else ""
        if current_cls:
            hour_badge = '<span class="hour-tag">Hiện tại</span>'
        hour_headers.append(
            f'<th scope="col" class="hour-cell sticky-top-hour{current_cls} {cell_cls}">'
            f'{dt:%H:%M}{hour_badge}</th>'
        )
        rows_by_key["icon"].append(f'<td class="{cell_cls}" style="font-size:17px;">{get_weather_icon(fc)}</td>')
        rows_by_key["cloud_hint"].append(
            f'<td class="cloud-hint-cell {cell_cls}" style="background:{hint_bg}">{html.escape(fc.cloud_type_hint)}</td>'
        )
        rows_by_key["pop"].append(f'<td class="{cell_cls}" style="background:{get_pop_bg(fc.pop_calibrated)}">{fc.pop_calibrated:.0f}%</td>')
        rows_by_key["thunder"].append(
            f'<td class="{cell_cls}" style="background:{get_pop_bg(fc.thunder_probability)}">{fc.thunder_probability:.0f}%</td>'
        )
        rows_by_key["rain"].append(
            f'<td class="{cell_cls}" style="font-weight:600;color:#0f172a;">{rain_val:.1f}</td>'
            if rain_val > 0
            else f'<td class="{cell_cls}" style="color:#94a3b8;">0.0</td>'
        )
        rows_by_key["temp"].append(
            f'<td class="{cell_cls}" style="background:{get_temp_bg(fc.temperature_2m)};font-weight:600;">{format_temp_signed(fc.temperature_2m).replace("°C", "")}</td>'
        )
        rows_by_key["dew"].append(f'<td class="{cell_cls}">{fc.dew_point_2m:.1f}</td>')
        rows_by_key["cloud_base"].append(
            f'<td class="{cell_cls}" style="background:{get_ceiling_bg(fc.estimated_cloud_base_ft)}">'
            f'<div>{base_main}</div><div class="rp5-unit">{base_sub}</div></td>'
        )
        rows_by_key["cloud_top"].append(
            f'<td class="{cell_cls}" style="background:#f8fafc;color:#0f172a;">'
            f'<div>{top_main}</div><div class="rp5-unit">{top_sub}</div></td>'
        )
        rows_by_key["wind"].append(f'<td class="{cell_cls}">{wind_dir} {fc.wind_speed_10m:{fmt_wind}}</td>')
        rows_by_key["gust"].append(
            f'<td class="{cell_cls}" style="background:{get_gust_bg(fc.wind_gusts_10m, wind_unit_text)}">{fc.wind_gusts_10m:{fmt_wind}}</td>'
        )
        rows_by_key["rh"].append(f'<td class="{cell_cls}">{fc.relative_humidity_2m:.0f}%</td>')
        rows_by_key["vis_cal"].append(
            f'<td class="{cell_cls}" style="background:{get_vis_bg(vis_km)};font-weight:600;">{vis_km:.1f}</td>'
        )
        rows_by_key["vis_raw"].append(f'<td class="{cell_cls}" style="color:#64748b;">{fc.visibility_raw/1000:.1f}</td>')
        rows_by_key["cloud_total"].append(f'<td class="{cell_cls}">{fc.cloud_cover:.0f}%</td>')
        rows_by_key["cloud_low"].append(f'<td class="{cell_cls}">{fc.cloud_cover_low:.0f}%</td>')
        rows_by_key["cloud_mid"].append(f'<td class="{cell_cls}">{fc.cloud_cover_mid:.0f}%</td>')
        rows_by_key["cloud_high"].append(f'<td class="{cell_cls}">{fc.cloud_cover_high:.0f}%</td>')
        rows_by_key["rh850"].append(f'<td class="{cell_cls}" style="font-weight:600;">{fc.relative_humidity_850hPa:.0f}%</td>')
        rows_by_key["press"].append(f'<td class="{cell_cls}">{fc.surface_pressure:.0f}</td>')

    rain_rows = ("pop", "thunder", "rain")
    aviation_rows = ("vis_cal", "cloud_base", "cloud_top", "wind", "gust", "vis_raw")
    cloud_rows = ("cloud_total", "cloud_low", "cloud_mid", "cloud_high")
    surface_rows = ("temp", "dew", "rh", "rh850", "press")
    if group_filter == "Mưa & Dông":
        row_groups = (("icon", "cloud_hint", *rain_rows), ("rh850",))
    elif group_filter == "Mây, Tầm nhìn & Gió":
        row_groups = (("icon", "cloud_hint"), aviation_rows, cloud_rows, ("temp", "dew"))
    else:
        row_groups = (
            ("icon", "cloud_hint", *rain_rows),
            aviation_rows,
            cloud_rows,
            surface_rows,
        )

    body_rows = []
    for group_index, group in enumerate(row_groups):
        for row_index, key in enumerate(group):
            row_class = ' class="section-start"' if group_index and row_index == 0 else ""
            body_rows.append(f'<tr{row_class}>{"".join(rows_by_key[key])}</tr>')

    return (
        f"{_RP5_TABLE_CSS}"
        '<div class="rp5-container" role="region" aria-label="Bảng dự báo theo giờ" tabindex="0">'
        '<table class="rp5-table">'
        f'<thead><tr>{"".join(header_days)}</tr><tr>{"".join(hour_headers)}</tr></thead>'
        f'<tbody>{"".join(body_rows)}</tbody>'
        '</table></div>'
    )



def enable_horizontal_drag_scroll(
    container_class: str = "rp5-container",
    render_nonce: str = "",
) -> None:
    """Kích hoạt kéo chuột trái để cuộn ngang trên bảng dự báo."""
    container_json = json.dumps(container_class or "rp5-container").replace("<", "\\u003c")
    nonce_json = json.dumps(render_nonce or "").replace("<", "\\u003c")
    components.html(
        f"""
        <script>
        (() => {{
            const parentWindow = window.parent;
            const doc = parentWindow.document;
            const selector = "." + parentWindow.CSS.escape({container_json});
            const nonce = {nonce_json};
            const bindingKey = parentWindow.Symbol.for("sanbay.dragScroll");
            const boundContainers = new WeakSet();

            function bindContainers() {{
                doc.querySelectorAll(selector).forEach((el) => {{
                    if (boundContainers.has(el)) return;
                    boundContainers.add(el);

                    // Streamlit có thể giữ bảng khi tạo lại iframe chứa bộ xử lý kéo.
                    el[bindingKey]?.abort();
                    const binding = new parentWindow.AbortController();
                    el[bindingKey] = binding;
                    const listenerOptions = {{ signal: binding.signal }};
                    el.dataset.renderNonce = nonce;
                    el.dataset.dragScrollBound = "1";
                    el.style.cursor = "grab";

                    let pointerId = null;
                    let startX = 0;
                    let startScrollLeft = 0;

                    function stopDragging(e) {{
                        if (e.pointerId !== pointerId) return;
                        pointerId = null;
                        el.style.cursor = "grab";
                    }}

                    el.addEventListener("pointerdown", (e) => {{
                        if (e.pointerType !== "mouse" || e.button !== 0 || pointerId !== null) return;
                        if (el.scrollWidth <= el.clientWidth || e.target === el) return;
                        if (e.target.closest("a, button, input, select, textarea, [contenteditable]")) return;

                        // Chặn trình duyệt chọn hoặc kéo chữ ngay khi nhấn vào ô.
                        e.preventDefault();
                        pointerId = e.pointerId;
                        startX = e.clientX;
                        startScrollLeft = el.scrollLeft;
                        el.setPointerCapture(pointerId);
                        el.style.cursor = "grabbing";
                        if (el.tabIndex >= 0) el.focus({{ preventScroll: true }});
                    }}, listenerOptions);
                    el.addEventListener("dragstart", (e) => {{
                        if (pointerId !== null) e.preventDefault();
                    }}, listenerOptions);
                    el.addEventListener("pointerup", stopDragging, listenerOptions);
                    el.addEventListener("pointercancel", stopDragging, listenerOptions);
                    el.addEventListener("lostpointercapture", stopDragging, listenerOptions);
                    el.addEventListener("pointermove", (e) => {{
                        if (e.pointerId !== pointerId) return;
                        el.scrollLeft = startScrollLeft - (e.clientX - startX) * 1.15;
                    }}, listenerOptions);
                }});
            }}

            bindContainers();
            const observer = new MutationObserver(bindContainers);
            observer.observe(doc.body || doc.documentElement, {{ childList: true, subtree: true }});
            window.addEventListener("unload", () => observer.disconnect(), {{ once: true }});
        }})();
        </script>
        """,
        height=0,
    )


def render_aviation_charts(
    forecasts: List[HourlyForecast],
    airport_name: str = "",
) -> None:
    """Vẽ biểu đồ Nhiệt độ & Điểm sương, Tầm nhìn & Lượng mưa theo mốc giờ."""
    if not forecasts:
        st.info("Không có dữ liệu biểu đồ.")
        return

    local_hours: List[datetime] = []
    temps: List[float] = []
    dews: List[float] = []
    vis_km: List[float] = []
    rain_mm: List[float] = []

    for fc in forecasts:
        local_hour = parse_local_dt(fc.forecast_time)
        # Dữ liệu trục thời gian dùng giờ sân bay, độc lập múi giờ trình duyệt.
        local_hours.append(local_hour.replace(tzinfo=None))
        temps.append(float(fc.temperature_2m))
        dews.append(float(fc.dew_point_2m))
        vis_km.append(float(fc.visibility_m) / 1000.0)
        rain_mm.append(float(max(fc.precipitation, fc.rain, fc.showers)))

    fig_td = go.Figure()
    fig_td.add_trace(
        go.Scatter(
            x=local_hours,
            y=temps,
            mode="lines+markers",
            name="Nhiệt độ 2m (°C)",
            line=dict(color="#dc2626", width=2.4),
            marker=dict(size=4),
            hovertemplate="%{y:.1f} °C",
        )
    )
    fig_td.add_trace(
        go.Scatter(
            x=local_hours,
            y=dews,
            mode="lines+markers",
            name="Điểm sương (°C)",
            line=dict(color="#2563eb", width=2.1, dash="dash"),
            marker=dict(size=4),
            hovertemplate="%{y:.1f} °C",
        )
    )
    fig_td.update_yaxes(title_text="°C")

    fig_vr = go.Figure()
    fig_vr.add_trace(
        go.Bar(
            x=local_hours,
            y=rain_mm,
            name="Lượng mưa (mm)",
            marker_color="#60a5fa",
            opacity=0.72,
            yaxis="y2",
            hovertemplate="%{y:.1f} mm",
        )
    )
    fig_vr.add_trace(
        go.Scatter(
            x=local_hours,
            y=vis_km,
            mode="lines+markers",
            name="Tầm nhìn (km)",
            line=dict(color="#0f766e", width=2.4),
            marker=dict(size=4),
            hovertemplate="%{y:.1f} km",
        )
    )
    fig_vr.update_layout(
        yaxis=dict(title="Tầm nhìn (km)", rangemode="tozero"),
        yaxis2=dict(
            title="Mưa (mm)",
            overlaying="y",
            side="right",
            rangemode="tozero",
            showgrid=False,
            automargin=True,
        ),
        bargap=0.28,
    )

    airport_line = f"<br><sup>{html.escape(airport_name)}</sup>" if airport_name else ""
    figures = (
        (fig_td, "Nhiệt độ và điểm sương"),
        (fig_vr, "Tầm nhìn và lượng mưa"),
    )
    for figure, title in figures:
        figure.update_layout(
            title=dict(text=f"{title}{airport_line}", x=0.03, font=dict(size=16)),
            height=310,
            margin=dict(l=12, r=12, t=85 if airport_line else 67, b=12),
            legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=11)),
            hovermode="x unified",
        )
        figure.update_xaxes(
            type="date",
            tickformat="%H:%M<br>%d/%m",
            hoverformat="%d/%m/%Y %H:%M",
            nticks=6,
            showgrid=False,
            automargin=True,
        )
        figure.update_yaxes(gridcolor="rgba(100, 116, 139, 0.18)", automargin=True)

    for column, (figure, _) in zip(st.columns(2), figures):
        with column:
            st.plotly_chart(
                figure,
                use_container_width=True,
                config={"displaylogo": False, "displayModeBar": "hover", "scrollZoom": False},
            )
