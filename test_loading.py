from unittest.mock import patch
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from tempfile import TemporaryDirectory
from unittest import TestCase
import requests
import meteorology as m
from dashboard import last_snapshot,explain_error
from history_store import init_history_db,save_forecast_snapshots_once_per_hour

class Loading(TestCase):
    def test_retry(self):
        args=(21.72,104.88,"VVYB","kmh","test-refresh")
        m.get_processed_airport_forecasts.clear(*args)
        raw={"hourly":{"time":["2026-12-12T12:00"],"visibility":[500]}}
        with patch.object(m,"fetch_open_meteo",side_effect=[requests.Timeout(),raw]) as fetch,patch.object(m.requests,"get",side_effect=requests.Timeout()):
            with self.assertRaises(requests.Timeout):
                m.get_processed_airport_forecasts(*args)
            rows,_=m.get_processed_airport_forecasts(*args)
            self.assertEqual(len(rows),1)
            self.assertEqual(fetch.call_count,2)
    def test_rate(self):
        r=requests.Response()
        r.status_code=429
        self.assertIn("429",explain_error(requests.HTTPError(response=r)))
    def test_snapshot(self):
        now=datetime(2026,12,12,12,20,tzinfo=ZoneInfo(m.TIMEZONE))
        with TemporaryDirectory() as folder,patch("history_store.st.session_state",{}):
            db=folder+"/load.db"
            self.assertEqual(last_snapshot("VVYB",now,db),([],""))
            init_history_db(db)
            rows=m.parse_forecasts({"hourly":{"time":["2026-12-12T12:00","2026-12-12T22:00"],"visibility":[500,2000]}})
            save_forecast_snapshots_once_per_hour(rows,"VVYB","kmh",now,"snapshot",db)
            self.assertEqual(len(last_snapshot("VVYB",now,db)[0]),2)
            self.assertFalse(last_snapshot("VVTX",now,db)[0])
            self.assertFalse(last_snapshot("VVYB",now+timedelta(hours=7),db)[0])
