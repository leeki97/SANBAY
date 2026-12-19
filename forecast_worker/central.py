"""Đọc kho số liệu dùng chung và xuất sản phẩm riêng của SANBAY."""
import base64
from datetime import datetime, timedelta
import json
from os import environ
from zoneinfo import ZoneInfo
import zlib

import requests

from airports import TIMEZONE

TZ = ZoneInfo(TIMEZONE)
GRID = "ifs25-v1"
RETENTION = timedelta(days=7)


def station_key(code, site):
    return f"site-v1-{code}-{site['lat']}-{site['lon']}"


def encode(data):
    body = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    return base64.b64encode(zlib.compress(body, 3)).decode()


def decode(body):
    return json.loads(zlib.decompress(base64.b64decode(body, validate=True)))


class SourceError(Exception):
    pass


class Repository:
    def __init__(self, url, key, table):
        if not url.startswith("https://") or not key or key.startswith("sb_publishable_"):
            raise SourceError("Kiểm tra SUPABASE_URL và SUPABASE_SECRET_KEY của workflow.")
        self.url = f"{url.rstrip('/')}/rest/v1/{table}"
        self.headers = {"apikey": key}
        if key.startswith("eyJ"):
            self.headers["Authorization"] = f"Bearer {key}"

    def request(self, method, *, prefer=None, **kwargs):
        headers = self.headers | ({"Prefer": prefer} if prefer else {})
        response = requests.request(method, self.url, headers=headers, timeout=(5, 30),
                                    allow_redirects=False, **kwargs)
        if not 200 <= response.status_code < 300:
            raise SourceError(f"Supabase {method} trả về HTTP {response.status_code}.")
        return response

    def latest(self, name, metadata=False, *, cycle=None):
        params = dict(name=f"eq.{name}", limit=1, order="captured.desc",
                      select="captured,cycle" if metadata else "captured,cycle,body")
        if cycle is not None:
            params["cycle"] = f"eq.{cycle}"
        rows = self.request("GET", params=params).json()
        if not rows:
            return None
        row = rows[0]
        stamp = datetime.fromisoformat(row["captured"]).astimezone(TZ)
        if metadata == "cycle":
            return stamp, row["cycle"]
        return stamp if metadata else (decode(row["body"]), stamp, row["cycle"])

    def published(self, name, stamp, version):
        rows = self.request("GET", params={
            "select": "captured", "limit": 1, "name": f"eq.{name}",
            "captured": f"eq.{stamp.isoformat()}", "formula_version": f"eq.{version}",
        }).json()
        return bool(rows)

    def publish(self, name, data, stamp, cycle, version):
        self.request("POST", params={"on_conflict": "name,captured"},
                     prefer="resolution=merge-duplicates",
                     json={"name": name, "captured": stamp.isoformat(),
                           "raw_cycle": cycle, "formula_version": version, "body": encode(data)})
        self.prune(name, stamp)

    def prune(self, name, stamp):
        self.request("DELETE", params={"name": f"eq.{name}",
                                       "captured": f"lt.{(stamp - RETENTION).isoformat()}"})


def configured_store(table):
    url = environ.get("SUPABASE_URL", "")
    key = environ.get("SUPABASE_SECRET_KEY", "")
    if table == "sanbay_raw_runs":
        raw_url = environ.get("SANBAY_RAW_SUPABASE_URL", "").strip()
        raw_key = environ.get("SANBAY_RAW_SUPABASE_SECRET_KEY", "").strip()
        if raw_url or raw_key:
            if not raw_url or not raw_key:
                raise SourceError("Cần cả URL và khóa nếu kho gốc nằm ở dự án riêng.")
            url, key = raw_url, raw_key
    return Repository(url.strip(), key.strip(), table)
