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
    def drying_case(self):
        # Minimal fixture for the archived 25-Dec 07/08 VN transition.
        x=rows()
        start=START.replace(day=25,hour=7)
        for i,r in enumerate(x):
            r.update(forecast_time=(start+timedelta(hours=i)).isoformat(),
                temperature_2m=(17.3,17.2)[i],dew_point_2m=(14.8,14.1)[i],
                surface_pressure=(1021.9,1023.4)[i],relative_humidity_2m=(85.254,82.001)[i],
                wind_speed_10m=(8.223,8.174)[i],wind_direction_10m=(29,24)[i],
                cloud_cover=100,cloud_cover_low=100,relative_humidity_850hPa=100,
                weather_code=51,precipitation=(.3,.1)[i],
                visibility_raw=(5020,8680)[i],visibility_m=(4514.665,3978)[i])
            a=r["mos_values"]["aviation_v2"]
            a["fog_signal"]="none"
            a["ensemble"]["visibility_members_m"]={"IFS":(5020,8680)[i],"GFS":10000}
        return x,start

    def test_vvtx_drizzle_drying_regression(self):
        x,start=self.drying_case()
        self.assertEqual(f.local_target("VVTX",x[1],x[0],start+timedelta(hours=1)),2200)
        self.assertEqual(f.apply(x,"VVTX",SITES["VVTX"],start+timedelta(minutes=15),parse),1)
        self.assertEqual(x[1]["visibility_m"],8680)
        h=x[1]["mos_values"][f.VERSION]
        self.assertEqual(h["revision"],f.VVTX_REVISION)
        self.assertEqual(h["visibility_reason"],"vvtx_drying_model_recovery")
        self.assertTrue(h["local_mos_veto"])
        self.assertEqual(x[1]["weather_code"],51)
        self.assertIsNone(h["ceiling_ft"])
        saved=deepcopy(x)
        self.assertEqual(f.apply(x,"VVTX",SITES["VVTX"],start+timedelta(minutes=15),parse),0)
        self.assertEqual(x,saved)

    def test_vvtx_moderate_amount_only_veto(self):
        x,start=self.drying_case();x[1]["precipitation"]=.2
        f.apply(x,"VVTX",SITES["VVTX"],start+timedelta(minutes=15),parse)
        self.assertEqual(x[1]["visibility_m"],3978)
        self.assertEqual(x[1]["mos_values"][f.VERSION]["visibility_reason"],"local_mos_veto_drying")

    def test_vvtx_drying_safety_guards(self):
        for mutate in (
            lambda x:x[1].update(weather_code=53),
            lambda x:x[1].update(weather_code=56),
            lambda x:x[1].update(weather_code=45,precipitation=0),
            lambda x:x[1].update(precipitation=.5),
            lambda x:x[1].update(dew_point_2m=16.9,relative_humidity_2m=98),
            lambda x:x[1].update(relative_humidity_2m=87),
            lambda x:x[1].update(dew_point_2m=14.9),
            lambda x:x[1].update(visibility_raw=2500),
            lambda x:x[1]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":8680}),
            lambda x:x[1]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":8680,"GFS":10000,"ICON":800}),
            lambda x:x[0]["mos_values"]["aviation_v2"]["ensemble"].update(visibility_members_m={"IFS":1000,"GFS":10000}),
            lambda x:x[1]["mos_values"]["aviation_v2"].update(fog_signal="radiation"),
            lambda x:x[1]["mos_values"]["quality_control"].update(surface_ok=False),
        ):
            x,start=self.drying_case();mutate(x)
            dt=start+timedelta(hours=1);ev=f.evidence(x[1],x[0],None,"VVTX",SITES["VVTX"],dt)
            self.assertIsNone(f.vvtx_drying_evidence(x[1],x[0],SITES["VVTX"],dt,ev))
        x,start=self.drying_case()
        for r in x:r["visibility_m"]=800
        f.apply(x,"VVTX",SITES["VVTX"],start+timedelta(minutes=15),parse)
        self.assertEqual(x[1]["visibility_m"],800)
        self.assertEqual(x[1]["mos_values"][f.VERSION]["visibility_1km_signal"],"forecast_below")
        # A strong model-supported fog event still crosses the threshold.
        z=self.scenario({"IFS":400,"GFS":600,"ICON":900})
        self.apply(z,"VVTX")
        self.assertLess(z[1]["visibility_m"],1000)
        # No effects on another airport even with identical drying inputs.
        x,start=self.drying_case()
        f.apply(x,"VVTH",SITES["VVTH"],start+timedelta(minutes=15),parse)
        self.assertEqual(x[1]["visibility_m"],3978)
        self.assertNotIn("revision",x[1]["mos_values"][f.VERSION])
if __name__=="__main__":unittest.main()

