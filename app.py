# -*- coding: utf-8 -*-
"""Module xác thực đăng nhập tách riêng ở màn hình khởi đầu."""

from __future__ import annotations

import hmac
import streamlit as st


def _has_secrets_auth() -> bool:
    try:
        auth_cfg = st.secrets.get("auth", {})
        return bool(str(auth_cfg.get("username", "")).strip() and str(auth_cfg.get("password", "")))
    except Exception:
        return False


def _verify_credentials(username: str, password: str) -> bool:
    u = username.strip()
    if _has_secrets_auth():
        auth_cfg = st.secrets["auth"]
        expected_user = str(auth_cfg.get("username", "")).strip()
        expected_pass = str(auth_cfg.get("password", ""))
        return hmac.compare_digest(u, expected_user) and hmac.compare_digest(password, expected_pass)

    # Fallback khi chạy cục bộ chưa cấu hình st.secrets["auth"]
    return hmac.compare_digest(u, "admin") and hmac.compare_digest(password, "123")


def is_user_logged_in() -> bool:
    return bool(st.session_state.get("logged_in") or st.session_state.get("is_authenticated"))


def set_user_logged_in(status: bool, username: str = "") -> None:
    st.session_state["logged_in"] = status
    st.session_state["is_authenticated"] = status
    if status and username:
        st.session_state["login_user"] = username
    elif not status:
        st.session_state.pop("login_user", None)


def require_login(title: str = "✈️ Đăng nhập Hệ thống Khí tượng Sân bay") -> None:
    """Hiển thị màn hình đăng nhập riêng biệt ngay từ đầu; chặn phần còn lại nếu chưa đăng nhập."""
    if is_user_logged_in():
        return

    has_sec = _has_secrets_auth()
    caption_txt = (
        "Vui lòng đăng nhập để truy cập hệ thống dự báo khí tượng hàng không."
        if has_sec
        else "Chế độ cục bộ mặc định — Tài khoản: admin | Mật khẩu: 123"
    )
    default_user = "admin" if not has_sec else ""

    st.markdown("<br>", unsafe_allow_html=True)
    _, col_center, _ = st.columns([1, 1.25, 1])
    with col_center:
        st.markdown(f"## {title}")
        st.caption(caption_txt)
        with st.form("standalone_login_form", clear_on_submit=False):
            username = st.text_input("Tên đăng nhập", value=default_user)
            password = st.text_input("Mật khẩu", type="password")
            submitted = st.form_submit_button("Đăng nhập", use_container_width=True)

        if submitted:
            if _verify_credentials(username, password):
                set_user_logged_in(True, username.strip())
                st.rerun()
            else:
                st.error("Tên đăng nhập hoặc mật khẩu không chính xác.")

    st.stop()


def render_logout_button() -> None:
    if is_user_logged_in():
        user = st.session_state.get("login_user", "admin")
        st.sidebar.markdown(f"Đang đăng nhập: **{user}**")
        if st.sidebar.button("Đăng xuất", key="standalone_logout_btn", use_container_width=True):
            set_user_logged_in(False)
            st.rerun()
