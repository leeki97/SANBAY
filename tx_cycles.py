"""Shared cache for VVTX experiments. Keys are actual UTC initialisation times."""
from datetime import timedelta, timezone
import logging
from threading import Lock
from urllib.error import HTTPError

class Latest:
    def __init__(self):
        self.lock = Lock()
        self.checked = self.cycle = None
        self.rows = []
        self.message = ""

    def get(self, now, source, calculate):
        now = now.astimezone(timezone.utc)
        with self.lock:
            if self.checked is None or now >= self.checked + timedelta(minutes=15):
                self._refresh(now, source, calculate)
                self.checked = now
            return self.cycle, self.rows, self.checked, self.message

    def _refresh(self, now, source, calculate):
        newest = now.replace(hour=now.hour//6*6, minute=0, second=0, microsecond=0)
        if self.cycle and self.cycle < newest - timedelta(hours=24):
            self.cycle, self.rows = None, []
        self.message = ""
        for step in range(5):
            run = newest - timedelta(hours=6*step)
            if self.cycle and run <= self.cycle:
                break
            key = run.strftime("%Y-%m-%dT%H:%M")
            try:
                rows = calculate(key,source(key,"ecmwf_ifs"),source(key,"gfs_global"))
                if (len(rows)!=61 or any(row[1]!=idx or row[2] is None
                                        for idx,row in enumerate(rows,12))):
                    continue
                self.cycle, self.rows = run, rows
                break
            except HTTPError as exc:
                if exc.code==429:
                    self.message="Open-Meteo đang giới hạn lượt gọi. Sẽ kiểm tra lại sau 15 phút."
                    break
                if exc.code not in (400,404):
                    self.message="Nguồn dự báo tạm thời không phản hồi bình thường."
                    break
            except (ValueError,KeyError,IndexError,TypeError):
                logging.warning("VVTX missing or incomplete cycle %s", key)
            except Exception:
                logging.exception("VVTX unavailable %s",key)
                self.message="Chưa kết nối được nguồn dự báo."
                break
        if not self.message and self.cycle!=newest:
            local = newest+timedelta(hours=7)
            self.message=f"Chưa lấy đủ IFS và GFS phiên {local:%Hh %d/%m} giờ VN."
