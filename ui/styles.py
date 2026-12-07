# -*- coding: utf-8 -*-
"""CSS giao diện hệ thống."""

from __future__ import annotations

import streamlit as st

APP_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif !important;
}

.main { background-color: #f8fafc; }

.hero-card {
    background: linear-gradient(135deg, rgba(15, 23, 42, 0.92) 0%, rgba(30, 58, 138, 0.88) 100%);
    color: #f8fafc;
    border-radius: 14px;
    padding: 24px 28px;
    margin-bottom: 14px;
    box-shadow: 0 8px 20px rgba(15, 23, 42, 0.14);
}

.hero-badge {
    display: inline-block;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #e2e8f0;
    font-size: 12px;
    font-weight: 600;
    padding: 4px 12px;
    border-radius: 999px;
    margin-bottom: 10px;
}

.hero-heading {
    font-size: 28px;
    font-weight: 700;
    line-height: 1.25;
    margin-bottom: 10px;
    color: #ffffff;
}

.hero-subtext {
    font-size: 14.5px;
    line-height: 1.6;
    color: #e2e8f0;
    margin: 0 0 14px 0;
    max-width: 820px;
}

.hero-prompt {
    font-size: 15px;
    font-weight: 600;
    color: #fde68a;
}

.summary-box {
    background-color: #ffffff;
    border-left: 5px solid #1e3a8a;
    padding: 16px 20px;
    border-radius: 6px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.08);
    margin-bottom: 16px;
    font-size: 14.5px;
    line-height: 1.65;
    color: #1e293b;
}

.legend-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-bottom: 10px;
    font-size: 12.5px;
    color: #334155;
}

.legend-pill {
    padding: 3px 9px;
    border-radius: 999px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
}

.rp5-container {
    width: 100%;
    max-height: 580px;
    overflow: auto;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    background: #ffffff;
    box-shadow: 0 2px 6px rgba(0,0,0,0.06);
    cursor: grab;
}

.rp5-table {
    border-collapse: separate;
    border-spacing: 0;
    width: max-content;
    font-family: 'Inter', sans-serif;
    font-size: 13px;
    text-align: center;
}

.rp5-table th, .rp5-table td {
    border-right: 1px solid #e2e8f0;
    border-bottom: 1px solid #e2e8f0;
    padding: 6px 10px;
    white-space: nowrap;
}

.day-start-col {
    border-left: 2.5px solid #475569 !important;
}

.sticky-col {
    position: sticky;
    left: 0;
    background-color: #f1f5f9 !important;
    z-index: 3;
    text-align: left !important;
    font-weight: 600;
    color: #1e293b;
    border-right: 2px solid #94a3b8 !important;
}

.sticky-top-day {
    position: sticky;
    top: 0;
    z-index: 4;
    height: 34px;
    box-sizing: border-box;
}

.sticky-col.sticky-top-day {
    z-index: 6 !important;
}

.sticky-top-hour {
    position: sticky;
    top: 34px;
    z-index: 4;
    border-bottom: 2px solid #94a3b8 !important;
}

.sticky-col.sticky-top-hour {
    z-index: 6 !important;
}

.day-header {
    background-color: #1e3a8a;
    color: white;
    font-size: 13px;
    padding: 7px 8px;
}

.hour-cell {
    background-color: #f8fafc;
    font-weight: bold;
    color: #334155;
}

.stButton>button {
    border-radius: 6px;
    font-weight: 600;
}
</style>
"""


def inject_app_styles() -> None:
    st.markdown(APP_CSS, unsafe_allow_html=True)
