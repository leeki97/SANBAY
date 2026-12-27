"""Chạy trong forecast_worker bằng python -m unittest test_visibility."""
import unittest
from dataclasses import asdict
from airports import AIRPORT_DATABASE
from forecast_engine.meteorology import calculate_airport_forecasts
SITES = {s["code"]:s for s in AIRPORT_DATABASE.values()}

def calculate(inputs,code):
    return [asdict(r) for r in calculate_airport_forecasts(inputs,SITES[code]["lat"],code)[0]]
from forecast_engine.fog_context import low_visibility
from forecast_engine.meteorology import parse_local_dt


def sample(vis, code=45, unit="km/h"):
    fields = dict(temperature_2m=("°C",18), dew_point_2m=("°C",17.9),
                  relative_humidity_2m=("%",99), wind_speed_10m=(unit,3.6 if unit=="km/h" else 1),
                  wind_direction_10m=("°",90), cloud_cover_low=("%",95), cloud_cover=("%",100),
                  precipitation=("mm",0), weather_code=("wmo code",code))
    units = {k:v[0] for k,v in fields.items()}
    units["visibility"] = "m"
    h = {k:[v[1]]*3 for k,v in fields.items()}
    h.update(visibility=vis,time=["2026-12-15T0%d:00"%i for i in (4,5,6)])
    return dict(utc_offset_seconds=25200,hourly_units=units,hourly=h)


class Check(unittest.TestCase):
    def test_all(self):
        self.assertEqual(len(SITES),21)
        self.assertNotIn("VVMC",SITES)
        for site in SITES:
            for vis,expected in [([60,5000,80],80),([3000,50,4000],50),
                                 ([90,5000,100],100),([300,5000,400],400)]:
                with self.subTest(site=site, vis=vis):
                    row=calculate(dict(best_match=sample(vis)),site)[1]
                    self.assertEqual(row['visibility_m'],expected)
                    self.assertEqual(row['visibility_raw'],vis[1])
            for best,ifs in [(5000,70),(70,5000)]:
                row=calculate(dict(best_match=sample([5000,best,5000]),
                                   ifs=sample([5000,ifs,5000]),ifs_extended=False),site)[1]
                self.assertEqual(row['visibility_m'],70)
    def test_negative(self):
        for vis in ([60,5000,5000],[5000,5000,60],[None,5000,60],[5000]*3):
            self.assertGreater(calculate(dict(best_match=sample(vis)),"VVTX")[1]["visibility_m"],100)
        for k,v in [('dew_point_2m',15),('wind_speed_10m',None),('precipitation',3),
                    ('time','2026-12-15T11:00'),('weather_code',95),('visibility',None)]:
            d=sample([60,5000,70])
            d["hourly"][k][1]=v
            self.assertNotIn(parse_local_dt(d["hourly"]["time"][1]),low_visibility(d,'X',parse_local_dt,{}))
    def test_kinds(self):
        dt=parse_local_dt("2026-12-15T05:00")
        for unit in ("km/h","m/s"):
            for kind,code in [("bức xạ",0),("bình lưu",3),("mưa phùn",51)]:
                d=sample([60,5000,75],code,unit)
                h=d["hourly"]
                if code==0:
                    h["cloud_cover"][0]=30
                    h["temperature_2m"][0]=18.4
                if code==3:
                    h["wind_speed_10m"]=[3 if unit=="m/s" else 10.8]*3
                if code==51:
                    h["precipitation"]=[.2]*3
                result=low_visibility(d,"X",parse_local_dt,{dt:{"skin":17}})
                self.assertEqual(result[dt][0],75)
                self.assertIn(kind,result[dt][1])
    def test_no_single_hour_transfer(self):
        for code in SITES:
            row=calculate(dict(best_match=sample([5000]*3),ifs=sample([55,5000,5000]),
                               ifs_extended=False),code)[1]
            self.assertGreaterEqual(row["visibility_m"], 1000, code)
    def test_missing(self):
        row=calculate(dict(best_match=sample([60,None,90])),"VVTX")[1]
        self.assertIsNone(row["visibility_m"])
