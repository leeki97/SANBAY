"""Tạm dừng chung cho các phiên trên cùng tiến trình SANBAY."""
from email.utils import parsedate_to_datetime
from threading import Lock
import math
import time
import requests


class Limited(requests.HTTPError):
    pass


def delay(response,now,attempt):
    raw=str(response.headers.get("Retry-After","")).strip()
    try:
        seconds=int(raw) if raw.isdigit() else math.ceil(parsedate_to_datetime(raw).timestamp()-now)
        if seconds>0:
            return seconds,True
    except (ValueError,TypeError,OverflowError,OSError):
        pass
    return (60,180,600,1800)[min(attempt,3)],False


class Gate:
    def __init__(self):
        self.lock=Lock()
        self.until=0
        self.attempt=0
        self.server=False

    def status(self):
        with self.lock:
            seconds=max(0,math.ceil(self.until-time.time()))
            return dict(seconds=seconds,server=self.server) if seconds else {}

    def get(self,url,*,session=None,**kwargs):
        with self.lock:
            if self.until>time.time():
                raise Limited("HTTP 429")
        response=(session if session is not None else requests).get(url,**kwargs)
        with self.lock:
            now=time.time()
            if response.status_code==429:
                seconds,server=delay(response,now,self.attempt)
                if now+seconds>self.until:
                    self.until,self.server=now+seconds,server
                self.attempt+=1
                raise Limited("HTTP 429",response=response)
            if self.until<=now and response.status_code==200:
                self.attempt=0
        return response


gate=Gate()


def transient(exc):
    if isinstance(exc, Limited):
        return False
    if isinstance(exc, requests.HTTPError):
        return getattr(exc.response, "status_code", None) in (408, 500, 502, 503, 504)
    return isinstance(exc, (requests.Timeout, requests.ConnectionError,
                            requests.exceptions.ChunkedEncodingError, ValueError))


def download(label, url, params, parse, attempts=3, read=45, session=None):
    """One retry budget, including malformed/truncated responses."""
    for attempt in range(attempts):
        if gate.status():
            raise Limited("HTTP 429")
        start = time.monotonic()
        try:
            response = gate.get(url, session=session, params=params, timeout=(15, read))
            response.raise_for_status()
            result = parse(response.json())
            print(label, "OK", round(time.monotonic()-start, 1), "s", flush=True)
            return result
        except (requests.RequestException, ValueError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", "")
            print(label, f"lần {attempt+1}/{attempts}", type(exc).__name__, status,
                  round(time.monotonic()-start, 1), "s", flush=True)
            if not transient(exc) or attempt+1 >= attempts or gate.status():
                raise
            time.sleep((6, 18)[attempt])
