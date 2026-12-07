import hmac
import streamlit as st


def _verify_credentials(username: str, password: str) -> bool:
    auth_cfg = st.secrets.get("auth", {})
    expected_user = str(auth_cfg.get("username", ""))
    expected_pass = str(auth_cfg.get("password", ""))

    if not expected_user or not expected_pass:
        return False

    user_ok = hmac.compare_digest(username.strip(), expected_user)
    pass_ok = hmac.compare_digest(password, expected_pass)
    return user_ok and pass_ok


def require_login(title: str = "Đăng nhập hệ thống") -> None:
    if st.session_state.get("is_authenticated"):
        return

    st.markdown(f"### {title}")
    st.caption("Vui lòng nhập tài khoản được cấp để sử dụng bản thử nghiệm.")

    with st.form("app_login_form", clear_on_submit=False):
        username = st.text_input("Tên đăng nhập")
        password = st.text_input("Mật khẩu", type="password")
        submitted = st.form_submit_button("Đăng nhập")

    if submitted:
        if _verify_credentials(username, password):
            st.session_state["is_authenticated"] = True
            st.session_state["login_user"] = username.strip()
            st.rerun()
        else:
            st.error("Tên đăng nhập hoặc mật khẩu không đúng.")

    st.stop()


def render_logout_button() -> None:
    if st.session_state.get("is_authenticated"):
        user = st.session_state.get("login_user", "")
        st.sidebar.markdown(f"Đang đăng nhập: **{user}**")
        if st.sidebar.button("Đăng xuất"):
            st.session_state["is_authenticated"] = False
            st.session_state.pop("login_user", None)
            st.rerun()