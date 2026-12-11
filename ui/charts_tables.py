# -*- coding: utf-8 -*-
"""Bảng số liệu từng giờ, kéo chuột ngang và biểu đồ khí tượng hàng không."""

from __future__ import annotations

import html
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

    now_local = reference_now or datetime.now(ZoneInfo(TIMEZONE))
    if now_local.tzinfo is None:
        now_local = now_local.replace(tzinfo=ZoneInfo(TIMEZONE))
    past_cutoff = now_local.replace(minute=0, second=0, microsecond=0)

    display_forecasts = (
        forecasts
        if show_past_hours
        else [fc for fc in forecasts if parse_local_dt(fc.forecast_time) >= past_cutoff]
    )
    if not display_forecasts:
        display_forecasts = forecasts

    days_map: Dict[str, List[HourlyForecast]] = {}
    viet_days = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]
    for fc in display_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        day_label = f"{viet_days[dt.weekday()]}, {dt.strftime('%d/%m')}"
        days_map.setdefault(day_label, []).append(fc)

    unit_label_pair = "ft / m" if cloud_unit == "ft" else "m / ft"
    active_day = selected_day if selected_day is not None else get_selected_day_from_query()

    header_days = ['<th class="sticky-col sticky-top-day row-title">Ngày / Giờ</th>']
    for idx_day, (day_label, items) in enumerate(days_map.items()):
        day_sep = " day-start-col" if idx_day > 0 else ""
        day_key = parse_local_dt(items[0].forecast_time).strftime("%d/%m") if items else ""
        is_sel = " day-selected" if (active_day and day_key == active_day) else ""
        sel_style = "background:#1d4ed8;color:#ffffff;" if is_sel else ""
        header_days.append(
            f'<th colspan="{len(items)}" data-day-key="{html.escape(day_key)}" '
            f'class="day-header sticky-top-day{day_sep}{is_sel}" '
            f'style="{sel_style}">'
            f'{html.escape(day_label)}</th>'
        )

    rows_by_key: Dict[str, List[str]] = {
        "hour": ['<td class="sticky-col sticky-top-hour row-title">Giờ địa phương</td>'],
        "icon": ['<td class="sticky-col row-title">Hiện tượng</td>'],
        "cloud_hint": ['<td class="sticky-col row-title">Dạng mây / Đối lưu</td>'],
        "pop": ['<td class="sticky-col row-title">PoP hiệu chỉnh (%)</td>'],
        "thunder": ['<td class="sticky-col row-title">Nguy cơ dông (%)</td>'],
        "rain": ['<td class="sticky-col row-title">Lượng mưa (mm)</td>'],
        "temp": ['<td class="sticky-col row-title">Nhiệt độ 2m (°C)</td>'],
        "dew": ['<td class="sticky-col row-title">Điểm sương (°C)</td>'],
        "cloud_base": [f'<td class="sticky-col row-title">Chân mây ({unit_label_pair})</td>'],
        "cloud_top": [f'<td class="sticky-col row-title">Đỉnh mây ({unit_label_pair})</td>'],
        "wind": [f'<td class="sticky-col row-title">Gió duy trì ({wind_unit_text})</td>'],
        "gust": [f'<td class="sticky-col row-title">Gió giật ({wind_unit_text})</td>'],
        "rh": ['<td class="sticky-col row-title">Độ ẩm 2m (%)</td>'],
        "vis_cal": ['<td class="sticky-col row-title">Tầm nhìn (km)</td>'],
        "vis_raw": ['<td class="sticky-col row-title">Tầm nhìn gốc (km)</td>'],
        "cloud_total": ['<td class="sticky-col row-title">Mây tổng (%)</td>'],
        "cloud_low": ['<td class="sticky-col row-title">Mây thấp (%)</td>'],
        "cloud_mid": ['<td class="sticky-col row-title">Mây trung (%)</td>'],
        "cloud_high": ['<td class="sticky-col row-title">Mây cao (%)</td>'],
        "rh850": ['<td class="sticky-col row-title">Độ ẩm 850hPa (%)</td>'],
        "press": ['<td class="sticky-col row-title">Áp suất (hPa)</td>'],
    }

    fmt_wind = ".1f" if wind_unit_text == "m/s" else ".0f"
    prev_day_str: str | None = None
    first_dt = parse_local_dt(display_forecasts[0].forecast_time)
    first_day_label = f"{viet_days[first_dt.weekday()]}, {first_dt.strftime('%d/%m')}"

    for fc in display_forecasts:
        dt = parse_local_dt(fc.forecast_time)
        curr_day_str = dt.strftime("%d/%m")
        curr_day_full = f"{viet_days[dt.weekday()]}, {curr_day_str}"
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
            base_sub = f"{int(round(fc.estimated_cloud_base_ft * 0.3048))}m"
            top_main = f"{fc.estimated_cloud_top_ft:.0f} ft"
            top_sub = f"{int(round(fc.estimated_cloud_top_ft * 0.3048))}m"
        else:
            base_main = f"{convert_cloud_ft(fc.estimated_cloud_base_ft, 'm'):.0f} m"
            base_sub = f"{fc.estimated_cloud_base_ft:.0f}ft"
            top_main = f"{convert_cloud_ft(fc.estimated_cloud_top_ft, 'm'):.0f} m"
            top_sub = f"{fc.estimated_cloud_top_ft:.0f}ft"

        if "Cb cao" in fc.convection_alert:
            hint_bg = "#fee2e2; color:#7f1d1d; font-weight:600;"
        elif "Đối lưu mạnh" in fc.convection_alert:
            hint_bg = "#ffedd5; color:#9a3412; font-weight:600;"
        else:
            hint_bg = "#f8fafc; color:#334155;"

        hour_badge = '<span class="past-tag">Đã qua</span>' if is_past else ""
        rows_by_key["hour"].append(
            f'<td class="hour-cell sticky-top-hour {cell_cls}" data-day-label="{html.escape(curr_day_full)}">'
            f'<div>{dt.strftime("%H:%M")}</div>{hour_badge}</td>'
        )
        rows_by_key["icon"].append(f'<td class="{cell_cls}" style="font-size:17px;">{get_weather_icon(fc)}</td>')
        rows_by_key["cloud_hint"].append(
            f'<td class="cloud-hint-cell {cell_cls}" style="background:{hint_bg}">{html.escape(fc.cloud_type_hint)}</td>'
        )
        rows_by_key["pop"].append(
            f'<td class="{cell_cls}" style="background:{get_pop_bg(fc.pop_calibrated)}">{fc.pop_calibrated:.0f}%</td>'
        )
        rows_by_key["thunder"].append(
            f'<td class="{cell_cls}" style="background:{get_pop_bg(fc.thunder_probability)}">{fc.thunder_probability:.0f}%</td>'
        )
        rows_by_key["rain"].append(
            f'<td class="{cell_cls}" style="font-weight:600;color:#0f172a;">{rain_val:.1f}</td>'
            if rain_val > 0
            else f'<td class="{cell_cls}" style="color:#94a3b8;">0.0</td>'
        )
        rows_by_key["temp"].append(
            f'<td class="{cell_cls}" style="background:{get_temp_bg(fc.temperature_2m)};font-weight:600;">'
            f'{format_temp_signed(fc.temperature_2m).replace("°C", "")}</td>'
        )
        rows_by_key["dew"].append(f'<td class="{cell_cls}">{fc.dew_point_2m:.1f}</td>')
        rows_by_key["cloud_base"].append(
            f'<td class="{cell_cls}" style="background:{get_ceiling_bg(fc.estimated_cloud_base_ft)}">'
            f'<div>{base_main}</div><div class="sub-unit">{base_sub}</div></td>'
        )
        rows_by_key["cloud_top"].append(
            f'<td class="{cell_cls}" style="background:#f8fafc;color:#0f172a;">'
            f'<div>{top_main}</div><div class="sub-unit">{top_sub}</div></td>'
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

    if group_filter == "Mưa & Dông":
        active_keys = ["hour", "icon", "cloud_hint", "pop", "thunder", "rain", "rh850"]
    elif group_filter == "Mây, Tầm nhìn & Gió":
        active_keys = [
            "hour", "icon", "cloud_hint", "cloud_base", "cloud_top",
            "cloud_low", "cloud_total", "wind", "gust", "vis_cal", "temp", "dew",
        ]
    else:
        active_keys = [
            "hour", "icon", "cloud_hint", "pop", "thunder", "rain",
            "temp", "dew", "cloud_base", "cloud_top", "wind", "gust", "rh", "vis_cal",
        ]

    body_rows_html = "".join(f"<tr>{''.join(rows_by_key[k])}</tr>" for k in active_keys)
    headers_html = "".join(header_days)

    scoped_css = (
        "<style>"
        ".rp5-wrapper { position: relative; width: 100%; }"
        ".rp5-live-day-bar { display: flex; align-items: center; justify-content: space-between; gap: 8px; "
        "padding: 5px 10px; margin-bottom: 6px; background: #eff6ff; border: 1px solid #bfdbfe; "
        "border-radius: 6px; font-size: 12px; color: #1e3a8a; }"
        ".rp5-live-day-badge { font-weight: 700; }"
        ".rp5-container { max-height: 620px !important; overflow: auto !important; width: 100% !important; }"
        ".rp5-table { font-size: 12.5px !important; width: max-content !important; min-width: 100% !important; }"
        ".rp5-table th, .rp5-table td { padding: 6px 7px !important; white-space: nowrap !important; }"
        ".rp5-table td.hour-cell, .rp5-table tbody td:not(.sticky-col):not(.cloud-hint-cell) { min-width: 52px !important; }"
        ".rp5-table td.cloud-hint-cell { white-space: normal !important; min-width: 84px !important; max-width: 108px !important; line-height: 1.25 !important; font-size: 11px !important; }"
        ".rp5-table .sticky-col { min-width: 145px !important; max-width: 175px !important; }"
        ".rp5-table .sub-unit { font-size: 10.5px; color: #64748b; font-weight: 400; line-height: 1.15; }"
        ".rp5-table .past-tag { display: inline-block; margin-top: 2px; padding: 1px 5px; border-radius: 999px; font-size: 9.5px; font-weight: 600; background: #e2e8f0; color: #475569; }"
        ".rp5-table td.past-hour-col { opacity: 0.78; }"
        ".rp5-table th.day-header { color: #ffffff !important; }"
        ".rp5-table th.day-header.day-selected { background: #1d4ed8 !important; color: #ffffff !important; }"
        "</style>"
    )

    return (
        f"{scoped_css}"
        '<div class="rp5-wrapper">'
        '<div class="rp5-live-day-bar">'
        f'<span>📅 Đang xem ngày: <span class="rp5-live-day-badge">{html.escape(first_day_label)}</span></span>'
        '<span style="color:#475569;">Tự động cập nhật theo vị trí cuộn ngang</span>'
        "</div>"
        '<div class="rp5-container">'
        '<table class="rp5-table">'
        f"<thead><tr>{headers_html}</tr></thead>"
        f"<tbody>{body_rows_html}</tbody>"
        "</table>"
        "</div>"
        "</div>"
    )


def enable_horizontal_drag_scroll(container_class: str = "rp5-container", render_nonce: str = "") -> None:
    nonce_safe = html.escape(render_nonce)
    js_code = (
        "<script>"
        "(function() {"
        "try {"
        "const parentDoc = window.parent.document;"
        "const parentWin = window.parent;"
        f"const nonce = '{nonce_safe}';"
        "function updateVisibleDayBadge(el) {"
        "const wrapper = el.closest('.rp5-wrapper');"
        "if (!wrapper) return;"
        "const badge = wrapper.querySelector('.rp5-live-day-badge');"
        "if (!badge) return;"
        "const stickyCol = el.querySelector('.sticky-col');"
        "const leftOffset = stickyCol ? stickyCol.getBoundingClientRect().right : el.getBoundingClientRect().left;"
        "const hourCells = el.querySelectorAll('td.hour-cell[data-day-label]');"
        "for (const cell of hourCells) {"
        "const rect = cell.getBoundingClientRect();"
        "if (rect.right > leftOffset + 2) {"
        "const dLabel = cell.getAttribute('data-day-label');"
        "if (dLabel && badge.textContent !== dLabel) badge.textContent = dLabel;"
        "break;"
        "}"
        "}"
        "}"
        "function bindAllContainers() {"
        f"const els = parentDoc.querySelectorAll('.{container_class}');"
        "els.forEach((el) => {"
        "if (el.dataset.dragNonce === nonce && el.dataset.dragBound === '1') {"
        "updateVisibleDayBadge(el); return;"
        "}"
        "el.dataset.dragNonce = nonce;"
        "el.dataset.dragBound = '1';"
        "el.style.cursor = 'grab';"
        "let isDown = false, startX = 0, scrollLeft = 0, moved = false;"
        "const onMouseDown = (e) => {"
        "if (e.button !== 0) return;"
        "isDown = true; moved = false;"
        "el.style.cursor = 'grabbing'; el.style.userSelect = 'none';"
        "startX = e.pageX - el.offsetLeft; scrollLeft = el.scrollLeft;"
        "};"
        "const onMouseMove = (e) => {"
        "if (!isDown) return;"
        "const x = e.pageX - el.offsetLeft;"
        "if (Math.abs(x - startX) > 4) moved = true;"
        "if (!moved) return;"
        "e.preventDefault();"
        "el.scrollLeft = scrollLeft - (x - startX) * 1.25;"
        "updateVisibleDayBadge(el);"
        "};"
        "const onMouseUp = () => {"
        "if (!isDown) return; isDown = false;"
        "el.style.cursor = 'grab'; el.style.removeProperty('user-select');"
        "updateVisibleDayBadge(el);"
        "setTimeout(() => { moved = false; }, 0);"
        "};"
        "el.addEventListener('mousedown', onMouseDown);"
        "el.addEventListener('mousemove', onMouseMove);"
        "el.addEventListener('scroll', () => updateVisibleDayBadge(el), { passive: true });"
        "parentWin.addEventListener('mouseup', onMouseUp, { once: false });"
        "updateVisibleDayBadge(el);"
        "});"
        "}"
        "bindAllContainers();"
        "const observer = new MutationObserver(() => bindAllContainers());"
        "observer.observe(parentDoc.body, { childList: true, subtree: true });"
        "setTimeout(() => observer.disconnect(), 4000);"
        "} catch (err) {}"
        "})();"
        "</script>"
    )
    components.html(js_code, height=0, width=0)


def render_aviation_charts(forecasts: List[HourlyForecast], airport_name: str) -> None:
    if not forecasts:
        return

    times = [parse_local_dt(fc.forecast_time) for fc in forecasts]
    temps = [fc.temperature_2m for fc in forecasts]
    dew_points = [fc.dew_point_2m for fc in forecasts]
    vis_km = [round(fc.visibility_m / 1000.0, 2) for fc in forecasts]
    rains = [max(fc.precipitation, fc.rain, fc.showers) for fc in forecasts]

    shared_xaxis = dict(
        title=None,
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        tickformat="%H:%M<br>%d/%m",
    )
    bottom_legend = dict(
        orientation="h",
        yanchor="top",
        y=-0.24,
        xanchor="center",
        x=0.5,
        font=dict(size=12),
    )
    chart_config = {"displayModeBar": False, "responsive": True}

    st.markdown(f"**1. Nhiệt độ & Điểm sương (°C)** — {airport_name}")
    fig_temp = go.Figure()
    fig_temp.add_trace(
        go.Scatter(
            x=times,
            y=temps,
            name="Nhiệt độ 2m (°C)",
            line=dict(color="#dc2626", width=2.5),
            mode="lines+markers",
            marker=dict(size=4),
        )
    )
    fig_temp.add_trace(
        go.Scatter(
            x=times,
            y=dew_points,
            name="Điểm sương (°C)",
            line=dict(color="#0284c7", width=2, dash="dot"),
        )
    )
    fig_temp.update_layout(
        xaxis=shared_xaxis,
        yaxis_title="°C",
        hovermode="x unified",
        dragmode=False,
        height=290,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_temp, use_container_width=True, config=chart_config)

    st.markdown(f"**2. Tầm nhìn hiệu chỉnh (km)** — {airport_name}")
    max_vis_y = max(14.0, max(vis_km) + 2.0)
    fig_vis = go.Figure()
    fig_vis.add_trace(
        go.Scatter(
            x=times,
            y=vis_km,
            name="Tầm nhìn hiệu chỉnh (km)",
            fill="tozeroy",
            fillcolor="rgba(5, 150, 105, 0.14)",
            line=dict(color="#059669", width=2.5),
        )
    )
    fig_vis.add_hline(
        y=5.0,
        line_dash="dash",
        line_color="#d97706",
        annotation_text="5.0 km",
        annotation_position="top left",
    )
    fig_vis.add_hline(
        y=1.5,
        line_dash="dot",
        line_color="#dc2626",
        annotation_text="1.5 km",
        annotation_position="bottom left",
    )
    fig_vis.update_layout(
        xaxis=shared_xaxis,
        yaxis=dict(title="km", range=[0, max_vis_y]),
        hovermode="x unified",
        dragmode=False,
        height=290,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_vis, use_container_width=True, config=chart_config)

    st.markdown(f"**3. Lượng mưa (mm)** — {airport_name}")
    fig_rain = go.Figure()
    fig_rain.add_trace(
        go.Bar(
            x=times,
            y=rains,
            name="Lượng mưa (mm)",
            marker_color="#2563eb",
            opacity=0.85,
        )
    )
    fig_rain.update_layout(
        xaxis=shared_xaxis,
        yaxis=dict(title="mm", rangemode="tozero"),
        hovermode="x unified",
        dragmode=False,
        height=270,
        margin=dict(l=12, r=12, t=14, b=65),
        legend=bottom_legend,
    )
    st.plotly_chart(fig_rain, use_container_width=True, config=chart_config)
