import unittest
from copy import deepcopy
from datetime import timedelta
from test_terrain_physics import rows,START,SITES,parse
import fog_physics as f

class FogPhysics(unittest.TestCase):
    def apply(self,x,code="VVYB",**kw):
        return f.apply(x,code,SITES[code],START-timedelta(hours=1),parse,**kw)
    def scenario(self,values,old=6000):
        x=rows()
        for r in x:
            r["visibility_m"]=old
            r["mos_values"]["aviation_v2"]["ensemble"]["visibility_members_m"]=values.copy()
            r["mos_values"]["fog_context"]={"skin":15.8}
        return x
    def test_profiles(self):
        self.assertEqual(set(f.PROFILES),set(SITES))
        self.assertEqual(set(f.SAMPLES),set(SITES))
        self.assertEqual(len(set(f.PROFILES.values())),22)
        for code in SITES:
            s=f.SAMPLES[code]
            self.assertEqual((s["lat"],s["lon"]),(SITES[code]["lat"],SITES[code]["lon"]))
            self.assertEqual(len(s["ring5_m"])+len(s["ring15_m"]),16)
            x=rows();self.apply(x,code)
            self.assertEqual(x[1]["mos_values"][f.VERSION]["profile"],f.PROFILES[code].name)
    def test_thresholds_and_consensus(self):
        for values,th in [({"IFS":1500,"GFS":2000,"ICON":2600},3000),({"IFS":400,"GFS":600,"ICON":900},1000)]:
            x=self.scenario(values)
            self.assertEqual(self.apply(x),1)
            self.assertLess(x[1]["visibility_m"],th)
            self.assertGreaterEqual(x[1]["visibility_m"],sorted(values.values())[1])
            h=x[1]["mos_values"][f.VERSION]
            self.assertEqual(h["visibility_3km_signal"],"forecast_below")
            self.assertIsNone(h["ceiling_ft"])
            saved=deepcopy(x);self.assertEqual(self.apply(x),0);self.assertEqual(x,saved)
        x=self.scenario({"IFS":3500,"GFS":4000,"ICON":4500},8000)
        self.assertEqual(self.apply(x),1)
        self.assertTrue(3000<=x[1]["visibility_m"]<8000)
    def test_guards(self):
        for values in ({"IFS":500},{"IFS":500,"GFS":800,"ICON":10000},{"IFS":2000,"GFS":10000}):
            x=self.scenario(values);self.assertEqual(self.apply(x),0)
        for mutate in (
            lambda x:x[1].update(weather_code=95),
            lambda x:x[1].update(dew_point_2m=None),
            lambda x:x[0].update(forecast_time=(START-timedelta(hours=2)).isoformat()),
            lambda x:x[1]["mos_values"]["quality_control"].update(surface_ok=False),
            lambda x:x[0]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":500}),
        ):
            x=self.scenario({"IFS":400,"GFS":600})
            mutate(x);self.assertEqual(self.apply(x),0)
        x=self.scenario({"IFS":400,"GFS":600},800);self.assertEqual(self.apply(x),0)
        x=self.scenario({"IFS":400,"GFS":600});self.assertEqual(self.apply(x,publication=START+timedelta(hours=2)),0)
        self.assertNotIn(f.VERSION,x[1]["mos_values"])
    def test_ceiling_not_invented(self):
        x=self.scenario({"IFS":400,"GFS":600})
        for r in x:r.update(cloud_cover_low=95,weather_code=51,precipitation=.05)
        self.apply(x)
        h=x[1]["mos_values"][f.VERSION]
        self.assertIsNone(h["ceiling_ft"])
        self.assertIn(h["ceiling_1000ft_signal"],("strong","watch"))
        x[1]["mos_values"].pop(f.VERSION);x[1]["mos_values"]["vvtx-historical-v1"]={"ceiling_ft":700}
        self.apply(x,"VVTX")
        h=x[1]["mos_values"][f.VERSION]
        self.assertEqual(h["ceiling_ft"],700)
        self.assertEqual(h["ceiling_1000ft_signal"],"forecast_below")
    def test_local_guard(self):
        x=rows()
        for r in x:r.update(surface_pressure=1020,cloud_cover_low=95,relative_humidity_2m=92,visibility_m=3000,temperature_2m=16,dew_point_2m=15)
        self.assertIsNotNone(f.local_score(x[1],START))
        self.assertIsNone(f.local_target("VVTH",x[1],x[0],START))
        self.assertIsNone(f.local_score(x[1],START.replace(month=1)))
        x[1]["weather_code"]=95
        self.assertIsNone(f.local_score(x[1],START))
if __name__=="__main__":unittest.main()
