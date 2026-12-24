from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest
from vvtx_history import apply, visibility, ceiling, VERSION

def make():
    return {"forecast_time":"2026-12-24T14:00","visibility_m":6000,
            "temperature_2m":20,"dew_point_2m":18,"surface_pressure":1020,
            "weather_code":3,"cloud_cover_low":95,"relative_humidity_850hPa":95,
            "estimated_cloud_base_ft":250,"vis_source":"IFS","mos_values":{
            "ceiling":1800,"bkn":.8,"quality_control":{"direct_visibility_only":False,"surface_ok":True,"cloud":"estimated"}}}

def parse(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone(timedelta(hours=7)))

class TestHistoricalVVTX(unittest.TestCase):
    def test_expected_formula(self):
        r=make()
        self.assertEqual(visibility(r),4401)
        self.assertEqual(ceiling(r),2169)
        self.assertEqual(r["estimated_cloud_base_ft"],250)
    def test_protect_categories(self):
        r=make()
        for v in (None,0,450,999,2999,10000,18000):
            r["visibility_m"]=v
            self.assertEqual(visibility(r),v)
        r["visibility_m"]=3000
        self.assertGreaterEqual(visibility(r),3000)
        r["mos_values"]["ceiling"]=700
        self.assertEqual(ceiling(r),700)
        r["mos_values"]["ceiling"]=2900
        self.assertLess(ceiling(r),3000)
        r["mos_values"]["ceiling"]=3500
        self.assertGreaterEqual(ceiling(r),3000)
    def test_missing_and_invalid(self):
        for k,v in (("surface_pressure",None),("temperature_2m",50),("dew_point_2m",25),("weather_code",95)):
            r=make();r[k]=v
            self.assertEqual(visibility(r),6000)
            self.assertIsNone(ceiling(r))
        r=make();r["mos_values"]["quality_control"]["direct_visibility_only"]=True
        self.assertEqual(visibility(r),6000)
        r["mos_values"]["quality_control"]["cloud"]="missing"
        self.assertIsNone(ceiling(r))
    def test_no_deck_inference(self):
        r=make();r["cloud_cover_low"]=0;r["mos_values"]["bkn"]=.2
        self.assertIsNone(ceiling(r))
        r["mos_values"]["ceiling"]=800
        self.assertEqual(ceiling(r),800)
    def test_apply_scope_and_idempotence(self):
        start=parse("2026-12-24T12:00")
        r=make();a=deepcopy(r)
        self.assertEqual(apply([r],"VVTH",start,parse),0);self.assertEqual(r,a)
        self.assertEqual(apply([r],"VVTX",start,parse,publication=parse("2026-12-24T14:00")),0);self.assertEqual(r,a)
        self.assertEqual(apply([r],"VVTX",start,parse),1)
        self.assertEqual(r["visibility_m"],visibility(a))
        self.assertEqual(r["estimated_cloud_base_ft"],250)
        self.assertEqual(r["mos_values"][VERSION]["ceiling_ft"],ceiling(a))
        self.assertEqual(r["mos_values"][VERSION]["visibility_before_m"],6000)
        c=deepcopy(r);self.assertEqual(apply([r],"VVTX",start,parse),0);self.assertEqual(r,c)
        for date in ("2026-12-24T12:00","2026-12-27T14:00","2027-01-01T14:00"):
            r=make();r["forecast_time"]=date;a=deepcopy(r)
            self.assertEqual(apply([r],"VVTX",start,parse),0);self.assertEqual(r,a)

if __name__=="__main__":
    unittest.main()
