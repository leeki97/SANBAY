import unittest,json
from types import SimpleNamespace
from test_quality import complete,row
from test_visibility import SITES,calculate
from forecast_engine.aviation_diagnostics import lcl_ft,ensemble,members_by_hour,visibility_trial
from forecast_engine.nowcast_trial import candidate
from forecast_engine.meteorology import parse_local_dt
from forecast_engine.fog_context import surface
from forecast_engine.mos import applied
from verify_weather import verify
from calibrate_weights import fit
from datetime import datetime


def trial(d,code="VVTX",**kw):
    return row(d,code,**kw)["mos_values"]["aviation_v2"]


class Aviation(unittest.TestCase):
    def test_all_sites_and_json(self):
        for site in SITES:
            with self.subTest(site=site):
                r=row(complete(),site)
                d=r["mos_values"]["aviation_v2"]
                self.assertEqual(d["terrain"],SITES[site]["terrain"])
                self.assertEqual(d["visibility_baseline_m"],r["visibility_m"])
                json.dumps(r,allow_nan=False)

    def test_lcl(self):
        self.assertEqual(lcl_ft(20,20),0)
        self.assertTrue(750<lcl_ft(20,18)<900)
        self.assertIsNone(lcl_ft(20,21))
        self.assertIsNone(lcl_ft(None,12))

    def test_ceiling_separate(self):
        d=complete()
        x=calculate(dict(best_match=d),"VVTX")
        self.assertEqual(x[0]["mos_values"]["aviation_v2"]["ceiling"]["state"],"low_deck_signal")
        self.assertEqual(x[1]["mos_values"]["aviation_v2"]["ceiling"]["state"],"low_deck_estimate")
        d["hourly"]["cloud_cover_low"]=[25]*3
        self.assertEqual(trial(d)["ceiling"]["state"],"no_low_deck_signal")
        self.assertIsNone(trial(d)["ceiling"]["estimated_ft"])

    def test_obscuration_not_vv(self):
        d=complete(45,visibility=400)
        c=trial(d)["ceiling"]
        self.assertEqual(c["state"],"possible_obscuration")
        self.assertIsNone(c["estimated_ft"])

    def test_clear_conflict(self):
        for code,status in [(0,"model_clear"),(51,"unknown")]:
            d=complete(code)
            for k in ("cloud_cover","cloud_cover_low","cloud_cover_mid"):d["hourly"][k]=[0]*3
            self.assertEqual(trial(d)["ceiling"]["state"],status)

    def test_wind_vector(self):
        m={"IFS":{"vis":5000,"wind":10,"dir":350},"GFS":{"vis":10000,"wind":10,"dir":10}}
        e=ensemble(m);self.assertEqual(e["wind_direction_deg"],0)
        self.assertEqual(e["visibility_n"],2)
        self.assertEqual(e["visibility_consensus_m"],7071)
        m["GFS"]["dir"]=170
        self.assertIsNone(ensemble(m)["wind_direction_deg"])

    def test_no_duplicate_ifs(self):
        d=complete();t=d["hourly"]["time"]
        extra=dict(utc_offset_seconds=25200,hourly=dict(time=t,visibility_ecmwf_ifs=[700]*3,
                    visibility_gfs_global=[800]*3,visibility_icon_global=[None]*3),
                   hourly_units={k:"m" for k in ("visibility_ecmwf_ifs","visibility_gfs_global","visibility_icon_global")})
        result=members_by_hour({"extra":extra,"ifs":d})
        self.assertEqual(ensemble(result[t[0]])["visibility_members_m"],{"IFS":700,"GFS":800})

    def test_shadow_guard(self):
        e=ensemble({"IFS":{"vis":10000},"GFS":{"vis":10000}})
        f=SimpleNamespace(visibility_m=500,mos_values={},relative_humidity_2m=60,precipitation=0,weather_code=0)
        self.assertEqual(visibility_trial(f,e,"none"),(500,"protect_low_visibility"))
        f.visibility_m=5000
        self.assertEqual(visibility_trial(f,e,"none"),(7071,"agree_clear_and_dry"))
        self.assertEqual(visibility_trial(f,e,"radiation"),(5000,"keep_baseline"))
        f.mos_values={"quality_control":{"direct_visibility_only":True}}
        self.assertIsNone(visibility_trial(f,e,"none")[0])

    def test_fog_and_time_gap(self):
        d=complete(51);self.assertEqual(trial(d)["fog_signal"],"drizzle_stratus")
        d["hourly"]["time"][0]="2026-12-15T03:00"
        self.assertEqual(trial(d)["fog_signal"],"saturation_only")
        self.assertNotIn("rain3",surface(d)[d["hourly"]["time"][2]])

    def test_time_and_mos_units(self):
        self.assertEqual(parse_local_dt("2026-12-15T00:00Z").hour,7)
        d=complete();d["hourly"]["pressure_msl"]=[1010]*3;d["hourly_units"]["pressure_msl"]="hPa"
        d["hourly_units"]["cloud_cover"]="fraction"
        self.assertEqual(applied("VVTX",parse_local_dt(d["hourly"]["time"][1]),d["hourly"],1,d["hourly_units"]),{})

    def test_nowcast(self):
        self.assertEqual(candidate(10000,4000,1),4900)
        self.assertEqual(candidate(900,10000,1),900)
        self.assertIsNone(candidate(None,1000,1))
        self.assertLess(candidate(10000,400,1),1000)
        with self.assertRaises(ValueError):candidate(5000,4000,4)

    def test_prob_and_circular_verification(self):
        r={"icao":"VVTX","issued_at":"2026-12-01T00:00Z","valid_at":"2026-12-01T03:00Z",
           "observed_at":"2026-12-01T03:00Z","observed_direction_deg":"350",
           "baseline_direction_deg":"10","candidate_direction_deg":"355","observed_ceiling_ft":"CLR",
           "baseline_ceiling_ft":"500","candidate_ceiling_ft":"CLR","observed_thunder":"1",
           "baseline_thunder_probability":"0.1","candidate_thunder_probability":"0.9"}
        res=verify([r])["all"]
        self.assertEqual(res["direction_deg"]["baseline"]["MAE"],20)
        self.assertEqual(res["direction_deg"]["candidate"]["MAE"],5)
        self.assertEqual(res["ceiling_ft"]["baseline"]["thresholds"]["1000"]["false_alarms"],1)
        self.assertEqual(res["thunder_probability"]["candidate"]["Brier"],.01)

    def test_grid_point(self):
        from forecast_engine.shared_ifs import box,point_profile
        c=box(19.,105.);frame={k:{"p":1000+i*10,"s850":5,"d850":350 if i%2==0 else 10,"rh850":70+i*5} for i,k in enumerate(c)}
        x=point_profile(frame,c,*c[0]);self.assertEqual(x["p"],1000)
        y=point_profile(frame,c,c[0][0]+2.5,c[0][1]+2.5)
        self.assertEqual(y["p"],1015);self.assertEqual(y["d850"],0)
        frame[c[1]].pop("rh850");self.assertNotIn("rh850",point_profile(frame,c,19.,105.))

    def test_insufficient_calibration_data(self):
        r={"icao":"VVTX","issued_at":"2026-12-01T00:00Z","valid_at":"2026-12-01T03:00Z",
           "observed_at":"2026-12-01T03:00Z","observed_m":"4000","ifs_m":"5000","gfs_m":"3000"}
        result=fit([r],datetime.fromisoformat("2026-12-02T00:00+00:00"))
        self.assertEqual(next(iter(result.values()))["status"],"insufficient_models")


if __name__=="__main__":
    unittest.main()
