import unittest
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import requests
from airports import TIMEZONE
from dashboard import archive, build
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
