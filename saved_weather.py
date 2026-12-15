"""Bản gần nhất của từng sân bay và một lưới chung. Đọc trước khi gọi API."""
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from threading import Lock
import json
import sqlite3
import zlib
import logging
from uuid import uuid4

from meteorology import HourlyForecast, parse_local_dt
from shared_ifs import POINTS

DB=Path("sanbay_saved.sqlite3")
GRID="ifs25-v1"
_lock=Lock()


def station_key(code,site):
    return f"site-v1-{code}-{site['lat']}-{site['lon']}"


def encode(key,data):
    if key==GRID:
        data={stamp:[[y,x,p] for (y,x),p in points.items()] for stamp,points in data.items()}
    else:
        data=[asdict(row) for row in data]
    return zlib.compress(json.dumps(data,allow_nan=False,separators=(",",":")).encode(),3)


def decode(key,blob):
    raw=json.loads(zlib.decompress(blob))
    if key==GRID:
        return {stamp:{(y,x):p for y,x,p in points} for stamp,points in raw.items()}
    return [HourlyForecast(**row) for row in raw]


def read(key,db):
    if not Path(db).exists():
        return None
    with sqlite3.connect(db) as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='latest'").fetchone():
            return None
        row=con.execute("SELECT saved,body FROM latest WHERE name=?",(key,)).fetchone()
    if row:
        return decode(key,row[1]),datetime.fromisoformat(row[0])


def write(key,value,now,db):
    blob=encode(key,value)
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE IF NOT EXISTS latest(name TEXT PRIMARY KEY,saved TEXT,body BLOB)")
        con.execute("INSERT OR REPLACE INTO latest VALUES(?,?,?)",(key,now.isoformat(),blob))


def current(key,data,now):
    hour=now.replace(minute=0,second=0,microsecond=0)
    if key==GRID:
        return any(parse_local_dt(t)>=hour and len(frame)==len(POINTS) for t,frame in data.items())
    return any(parse_local_dt(row.forecast_time)>=hour for row in data)


def obtain(key,now,loader=None,refresh=False,db=DB):
    """Nạp khi chưa có, hoặc theo lệnh mới. Trả dữ liệu, giờ lưu, trạng thái, lỗi."""
    with _lock:
        try:
            old=read(key,db)
        except (sqlite3.Error,ValueError,TypeError,KeyError,zlib.error):
            logging.exception("Lỗi đọc bản lưu")
            old=None
        valid=old and current(key,old[0],now)
        if old and not refresh:
            return (*old,"saved" if valid else "expired",None)
        if loader is None:
            return None,None,"missing",None
        try:
            value=loader(uuid4().hex)
            if not value or not current(key,value,now):
                raise ValueError("Không có giờ dự báo còn hiệu lực")
        except Exception as exc:
            if valid:return (*old,"saved",exc)
            raise
        try:
            write(key,value,now,db)
        except (sqlite3.Error,OSError,ValueError,TypeError):
            logging.exception("Không ghi được dự báo")
            return value,now,"unsaved",None
        return value,now,"new",None
