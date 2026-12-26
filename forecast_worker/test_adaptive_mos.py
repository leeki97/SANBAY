import unittest
from datetime import datetime,timedelta,timezone
import adaptive_mos as m

UTC=timezone.utc
NOW=datetime(2026,12,26,3,tzinfo=UTC)
CODES={"VVNB","VVTS"}
def report(code="VVNB",raw=None):
    return {"icaoId":code,"obsTime":NOW.timestamp(),"rawOb":raw or f"METAR {code} 260300Z 04005KT 0800 R11/0900 FG BKN003 OVC010 16/15 Q1020 NOSIG"}
def base(visibility=5000):
    return dict(visibility_m=visibility,temperature_2m=19,dew_point_2m=15,wind_speed_10m=18,wind_direction_10m=45,wind_unit="kmh",
                estimated_cloud_base_ft=200,mos_values={"fog-physics-v2":{"ceiling_ft":1500}})

class AdaptiveTests(unittest.TestCase):
    def test_parse_full_observation(self):
        o=m.parse_metar(report(),CODES,NOW)
        self.assertEqual(o["visibility_m"],800)
        self.assertEqual(o["ceiling_ft"],300)
        self.assertEqual(o["qnh_hpa"],1020)
        self.assertAlmostEqual(o["wind_speed_ms"],2.57222)
        self.assertEqual(o["temperature_c"],16)
        self.assertEqual(o["dewpoint_c"],15)
        self.assertEqual(o["weather"],["FG"])
    def test_censored_and_cavok(self):
        for token in ("9999","CAVOK"):
            o=m.parse_metar(report(raw=f"VVNB 260300Z 00000KT {token} 20/18 Q1015"),CODES,NOW)
            self.assertEqual(o["visibility_m"],10000)
            self.assertTrue(o["visibility_censored"])
            self.assertNotIn("ceiling_ft",o)
    def test_rvr_not_visibility(self):
        o=m.parse_metar(report(raw="VVNB 260300Z 03005KT R11/0500 VV002 18/18 Q1010"),CODES,NOW)
        self.assertNotIn("visibility_m",o)
        self.assertNotIn("ceiling_ft",o)
        self.assertEqual(o["cloud_state"],"vertical_visibility")
    def test_ignore_forecast_trend(self):
        o=m.parse_metar(report(raw="VVNB 260300Z 03005KT 9999 SCT020 20/18 Q1010 TEMPO 0200 BKN001"),CODES,NOW)
        self.assertEqual(o["visibility_m"],10000)
        self.assertNotIn("ceiling_ft",o)
    def test_reject_bad_station_time(self):
        self.assertIsNone(m.parse_metar(report(code="VVTX"),CODES,NOW))
        self.assertIsNone(m.parse_metar(report(raw="VVNB 260400Z 03005KT 9999"),CODES,NOW))
        self.assertIsNone(m.parse_metar(report(raw="VVTS 260300Z 03005KT 9999"),CODES,NOW))
    def test_preserve_low_risk(self):
        self.assertEqual(m.candidate("visibility_m",800,800,10000,1),800)
        self.assertEqual(m.candidate("ceiling_ft",500,500,2000,1),500)
        self.assertIsNone(m.candidate("visibility_m",5000,5000,8000,4))
        self.assertLess(m.candidate("visibility_m",5000,5000,800,1),5000)
    def test_causal_station_specific(self):
        o=m.parse_metar(report(),CODES,NOW)
        rows={NOW:base(),NOW+timedelta(hours=1):base(),NOW+timedelta(hours=4):base()}
        self.assertEqual(m.make_rows("VVTS",rows,[o],NOW),(None,[]))
        self.assertEqual(m.make_rows("VVNB",rows,[o],NOW-timedelta(minutes=1)),(None,[]))
        self.assertEqual(m.make_rows("VVNB",rows,[o],NOW+timedelta(hours=2)),(None,[]))
        _,trial=m.make_rows("VVNB",rows,[o],NOW)
        self.assertEqual(len(trial),1)
        self.assertEqual(trial[0]["baseline"]["visibility_m"],5000)
        self.assertLess(trial[0]["candidate"]["visibility_m"],5000)
        self.assertEqual(rows[NOW]["visibility_m"],5000)
    def test_no_cloudbase_as_ceiling(self):
        row=base();row["mos_values"]={}
        self.assertIsNone(m.forecast_values(row)["ceiling_ft"])
    def test_missing_and_invalid_data(self):
        self.assertIsNone(m.candidate("visibility_m",None,5000,800,1))
        self.assertIsNone(m.candidate("visibility_m",5000,5000,float("nan"),1))
        self.assertIsNone(m.legacy_observation({"code":"VVNB","observed":"2026-12-26T03:00:00Z","visibility_m":-1}))
    def test_validation_refuses_no_events(self):
        s=m.prospective_score("VVNB",[],[],"v")
        self.assertFalse(s["eligible"])
        self.assertEqual(s["1000"]["events"],0)
        self.assertEqual(s["3000"]["events"],0)
    def test_replay_never_promotes(self):
        s=m.replay("VVNB",[],[])
        self.assertFalse(s["activation"])
        self.assertEqual(s["reason"],"replay_not_prospective")
    def test_prospective_gate_real_future(self):
        snaps=[];obs=[]
        start=NOW-timedelta(days=7)
        for d in range(6):
            for h in range(24):
                target=start+timedelta(days=d,hours=h)
                issue=target-timedelta(hours=1)
                value=700 if h%3==0 else 9000
                obs.append(dict(code="VVNB",observed=target.isoformat(),visibility_m=value))
                snaps.append(dict(code="VVNB",version=m.VERSION,baseline_version="v",issued_at=issue.isoformat(),
                    observation=dict(code="VVNB",observed=(issue-timedelta(minutes=30)).isoformat(),received=(issue-timedelta(minutes=20)).isoformat()),
                    rows=[dict(valid_at=target.isoformat(),baseline={"visibility_m":4000},candidate={"visibility_m":value})]))
        score=m.prospective_score("VVNB",snaps,obs,"v")
        self.assertTrue(score["eligible"])
        self.assertFalse(m.prospective_score("VVTS",snaps,obs,"v")["eligible"])
        self.assertFalse(m.prospective_score("VVNB",snaps,obs,"new_version")["eligible"])
    def test_never_leak_late_receipt(self):
        o=m.parse_metar(report(),CODES,NOW)
        o["received"]=(NOW+timedelta(minutes=30)).isoformat()
        self.assertIsNone(m.choose_observation([o],"VVNB",NOW))

if __name__=="__main__": unittest.main()
