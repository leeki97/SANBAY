import unittest
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from airports import AIRPORT_DATABASE
import terrain_physics as t

SITES={s["code"]:s for s in AIRPORT_DATABASE.values()}
TZ=timezone(timedelta(hours=7))
START=datetime(2026,12,24,20,tzinfo=TZ)
def parse(s):return datetime.fromisoformat(s)
def rows():
    a={"forecast_time":START.isoformat(),"visibility_m":6000,"temperature_2m":16.3,
       "dew_point_2m":16.0,"relative_humidity_2m":98,"relative_humidity_850hPa":90,
       "wind_speed_10m":3,"wind_unit":"kmh","wind_direction_10m":90,"weather_code":3,
       "precipitation":0,"cloud_cover":30,"cloud_cover_low":20,"estimated_cloud_base_ft":100,
       "mos_values":{"quality_control":{"surface_ok":True,"direct_visibility_only":False,"cloud":"estimated"},
                     "aviation_v2":{"ensemble":{"visibility_members_m":{"IFS":4000,"GFS":3500}}}}}
    b=deepcopy(a);b.update(forecast_time=(START+timedelta(hours=1)).isoformat(),temperature_2m=16.0)
    return [a,b]

class Terrain(unittest.TestCase):
    def run_apply(self,x,code="VVYB",**kw):
        return t.apply(x,code,SITES[code],START-timedelta(hours=1),parse,**kw)
    def test_coverage(self):
        self.assertEqual(set(t.PROFILES),set(SITES)-{"VVTX","VVTH"})
        self.assertEqual(set(t.SAMPLES),set(t.PROFILES))
        for code,sample in t.SAMPLES.items():
            self.assertEqual((sample["lat"],sample["lon"]),(SITES[code]["lat"],SITES[code]["lon"]))
            self.assertEqual(len(sample["ring5_m"]),8);self.assertEqual(len(sample["ring15_m"]),8)
    def test_radiation_and_bounds(self):
        x=rows();self.assertEqual(self.run_apply(x),1)
        h=x[1]["mos_values"][t.VERSION]
        self.assertEqual(h["mechanism"],"radiation")
        self.assertGreater(x[1]["visibility_m"],3000)
        self.assertLess(x[1]["visibility_m"],6000)
        self.assertLessEqual(6000-x[1]["visibility_m"],540)
        self.assertIsNone(h["ceiling_ft"]) # never infer from base
        saved=deepcopy(x);self.assertEqual(self.run_apply(x),0);self.assertEqual(x,saved)
    def test_safety(self):
        for transform in (
            lambda x:x[1].update(visibility_m=2500),
            lambda x:x[1]["mos_values"].update(mist_adjust={}),
            lambda x:x[1]["mos_values"].update(regime_visibility={}),
            lambda x:x[1]["mos_values"].update(dense_mist={}),
            lambda x:x[1].update(weather_code=95),
            lambda x:x[1].update(temperature_2m=None),
            lambda x:x[1].update(relative_humidity_2m=60),
            lambda x:x[1]["mos_values"]["quality_control"].update(surface_ok=False),
            lambda x:x[1]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":2000}),
            lambda x:x[1]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":2000,"GFS":10000}),
            lambda x:x[0].update(forecast_time=(START-timedelta(hours=3)).isoformat()),
        ):
            x=rows();transform(x);old=x[1]["visibility_m"];self.assertEqual(self.run_apply(x),0);self.assertEqual(x[1]["visibility_m"],old)
    def test_floor_and_ceiling(self):
        x=rows();x[1]["visibility_m"]=3010;x[1]["mos_values"]["aviation_v2"]["ensemble"]["visibility_members_m"]={"IFS":1000,"ICON":1500}
        x[1]["mos_values"].update(ceiling=800,bkn=.1)
        self.run_apply(x)
        self.assertEqual(x[1]["visibility_m"],3000)
        h=x[1]["mos_values"][t.VERSION];self.assertEqual(h["ceiling_ft"],800);self.assertEqual(h["low_cloud_signal"],"strong")
    def test_profile_and_cloud(self):
        for code in t.PROFILES:
            x=rows();self.run_apply(x,code)
            self.assertEqual(x[1]["mos_values"][t.VERSION]["profile"],t.PROFILES[code][0])
        x=rows()
        for r in x:r.update(cloud_cover_low=90,weather_code=51)
        self.run_apply(x)
        h=x[1]["mos_values"][t.VERSION];self.assertEqual(h["low_cloud_signal"],"strong");self.assertIsNone(h["ceiling_ft"])
    def test_domain(self):
        for code in ("VVTX","VVTH"):
            x=rows();old=deepcopy(x);self.assertEqual(self.run_apply(x,code),0);self.assertEqual(x,old)
        x=rows();old=deepcopy(x);self.run_apply(x,publication=START+timedelta(hours=2));self.assertEqual(x,old)
        x=rows();old=deepcopy(x);t.apply(x,"VVYB",SITES["VVYB"],START-timedelta(hours=49),parse);self.assertEqual(x,old)

if __name__=="__main__":unittest.main()
