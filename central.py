"""Kho dự báo SANBAY. Chỉ truyền dữ liệu JSON đã nén."""
import base64
from datetime import datetime, timedelta
import sqlite3
from zoneinfo import ZoneInfo
import requests
from airports import TIMEZONE
import saved_weather as store

TZ = ZoneInfo(TIMEZONE)


class SourceError(Exception):
    pass


class Repository:
    def __init__(self, url, key):
        if not url.startswith("https://") or not key:
            raise SourceError("Thiếu cấu hình Supabase.")
        self.url = url.rstrip("/") + "/rest/v1/sanbay_runs"
        self.headers = {"apikey": key}
        if key.startswith("eyJ"):
            self.headers["Authorization"] = "Bearer " + key

    def request(self, method, **kwargs):
        response = requests.request(method, self.url, headers=self.headers,
                                    timeout=(5, 20), allow_redirects=False, **kwargs)
        if not 200 <= response.status_code < 300:
            raise SourceError(f"Kho dự báo trả về HTTP {response.status_code}.")
        return response

    def latest(self, name, metadata=False, before=None):
        params = dict(name="eq."+name, limit=1, order="captured.desc",
                      select="captured" if metadata else "captured,body")
        if before is not None:
            params["captured"] = "lt." + before.isoformat()
        rows = self.request("GET", params=params).json()
        if not rows:
            return None
        stamp = datetime.fromisoformat(rows[0]["captured"]).astimezone(TZ)
        if metadata:
            return stamp
        blob = base64.b64decode(rows[0]["body"], validate=True)
        return store.decode(name, blob), stamp

    def upload(self, name, data, stamp):
        if not store.current(name, data, stamp):
            raise SourceError("Thiếu giờ dự báo hợp lệ.")
        body = base64.b64encode(store.encode(name, data)).decode()
        self.request("POST", json=dict(name=name, captured=stamp.isoformat(), body=body))
        # Chỉ dọn lịch sử của đúng chuỗi đã ghi thành công.
        self.request("DELETE", params=dict(name="eq."+name,
                     captured="lt."+(stamp-timedelta(days=7)).isoformat()))


def resolve(name, now, fetch, db=store.DB):
    try:
        old = store.read(name, db)
    except Exception:
        old = None
    try:
        fresh = fetch(name)
        if not fresh:
            raise SourceError("Chưa có dữ liệu trong kho. Kiểm tra lần chạy SANBAY_DATA.")
        data, stamp = fresh
        if stamp > now + timedelta(minutes=5) or not store.current(name, data, now):
            raise SourceError("Bản trong kho không còn giờ dự báo hợp lệ.")
        if old and old[1] > stamp and store.current(name, old[0], now):
            return *old, "Đang giữ bản cục bộ mới hơn."
        if not old or stamp > old[1]:
            try:
                store.write(name, data, stamp, db)
            except (OSError, sqlite3.Error):
                return data, stamp, "Không ghi được bản dự phòng."
        return data, stamp, ""
    except Exception as exc:
        msg = str(exc) if isinstance(exc, SourceError) else "Không đọc được kho dự báo."
        if old and store.current(name, old[0], now):
            return *old, msg + " Đang dùng bản lưu cục bộ."
        raise SourceError(msg) from None
