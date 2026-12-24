import unittest
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests
from airports import TIMEZONE
from dashboard import archive, build, merge_history
from history_store import init_history_db,save_forecast_snapshots_once_per_hour
import meteorology as m


class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026,12,31,23,20,tzinfo=ZoneInfo(TIMEZONE))
        start = self.now.replace(minute=0) - timedelta(hours=1)
        stamps = [(start+timedelta(hours=i)).isoformat(timespec="minutes") for i in range(4)]
        raw = dict(hourly=dict(time=stamps,visibility=[650,None,980,5000]))
        with patch.object(m,"fetch_open_meteo",return_value=raw), patch.object(m.requests,"get",side_effect=requests.Timeout()):
            self.hours = m.get_processed_airport_forecasts.__wrapped__(21.5,108,"VVMC","kmh","test")[0]

    def test_missing(self):
        rows,_ = build(self.hours,21.5,self.now,{}, {})
        self.assertEqual(len(rows),4)
        self.assertIsNone(rows[1]["visibility_m"])
        self.assertEqual(rows[1]["vis_source"],"Thiếu dữ liệu")
        self.assertLess(rows[2]["visibility_m"],1000)
        self.assertEqual(rows[2]["stamp"],"2027-01-01T00:00")
        self.assertEqual(rows[0]["kind"],"Mô hình giờ đã qua")

    def test_qc2_null_dashboard(self):
        from dataclasses import replace
        from dashboard import pack
        fc=replace(self.hours[0],visibility_m=None,estimated_cloud_base_ft=None,
                   estimated_cloud_top_ft=None,temperature_2m=None,dew_point_2m=None,
                   relative_humidity_2m=None,precipitation=None,rain=None,showers=None,
                   weather_code=None,cloud_cover=None,wind_speed_10m=None,wind_gusts_10m=None,
                   mos_values={"quality_control":{"direct_visibility_only":True,"cloud":"missing"},
                               "aviation_v2":{"visibility_trial_m":None}})
        r=pack(fc,21.5,"Dự báo")
        self.assertIsNone(r["amount"])
        self.assertIsNone(r["estimated_cloud_base_ft"])
        self.assertEqual(r["wx"],"Thiếu dữ liệu hiện tượng")
        self.assertIsNone(m.convert_forecast_wind(fc,"ms").wind_speed_10m)
        self.assertIn("aviation_v2",r["mos_values"])

    def test_midnight_history(self):
        now = self.now + timedelta(hours=2)
        saved = {}
        forecasts = merge_history(self.hours[2:], saved, now, [(self.hours, self.now)])
        rows, pairs = build(forecasts, 21.5, now, saved, {})
        self.assertEqual([r["stamp"][11:] for r in rows], ["22:00", "23:00", "00:00", "01:00"])
        self.assertEqual([r["kind"] for r in rows[:3]], ["Mô hình giờ đã qua"]*2+["Dự báo đã lưu"])
        self.assertEqual([r["stamp"] for r in pairs], ["2027-01-01T00:00"])

    def test_prior_run_filter(self):
        from central import Repository
        repo = Repository("https://example.invalid", "test")
        midnight = self.now.replace(hour=0,minute=0)
        with patch.object(repo, "request") as request:
            request.return_value.json.return_value = []
            self.assertIsNone(repo.latest("site-test", before=midnight))
            params = request.call_args.kwargs["params"]
            self.assertEqual(params["captured"], "lt.2026-12-31T00:00:00+07:00")
            self.assertEqual(params["limit"], 1)

    def test_history(self):
        with TemporaryDirectory() as folder, patch("history_store.st.session_state",{}):
            db = folder+"/test.db"
            init_history_db(db)
            for age,kind in [(0,"snapshot"),(0,"observed")]:
                save_forecast_snapshots_once_per_hour(self.hours,"VVMC","kmh",self.now-timedelta(hours=age),kind,db)
            saved,obs = archive("VVMC",self.now,db)
            self.assertFalse(saved)
            self.assertEqual(len(obs),2)
            save_forecast_snapshots_once_per_hour(self.hours,"VVMC","kmh",self.now-timedelta(hours=2),"snapshot",db)
            saved,obs = archive("VVMC",self.now,db)
            rows,pairs = build(self.hours,21.5,self.now,saved,obs)
            self.assertEqual(len(pairs),2)
            self.assertEqual(rows[0]["kind"],"Dự báo đã lưu")
            self.assertTrue(all(r["kind"]=="Dự báo" for r in rows[1:]))
            self.assertFalse(archive("VVTX",self.now,db)[0])


if __name__ == "__main__":
    unittest.main()

