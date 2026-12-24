import unittest
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from vvth_history import VERSION, visibility, ceiling, apply

TZ = timezone(timedelta(hours=7))
STAMP = datetime(2026,12,1,7,tzinfo=TZ)

def row(**patch):
    base = dict(forecast_time="2026-12-01T09:00", visibility_m=5000,
                temperature_2m=27, dew_point_2m=24, precipitation=.1,
                weather_code=3, cloud_cover_low=50, cloud_cover=90,
                relative_humidity_850hPa=80, wind_speed_10m=12,
                wind_direction_10m=45, wind_unit="kmh", vis_source="IFS",
                mos_values=dict(ceiling=3400,bkn=.7,quality_control=dict(
                    surface_ok=True,direct_visibility_only=False,cloud="estimated")))
    base.update(patch)
    return base

def parse(s):
    return datetime.fromisoformat(s).replace(tzinfo=TZ)

class TestVVTHHistory(unittest.TestCase):
    def test_visibility_only_dry_nonextreme(self):
        self.assertEqual(visibility(row()),8000)
        self.assertEqual(visibility(row(visibility_m=9000)),10000)
        for patch in (dict(visibility_m=1800),dict(visibility_m=None),
                      dict(precipitation=1),dict(weather_code=65),
                      dict(weather_code=45),dict(weather_code=95),
                      dict(dew_point_2m=26),dict(temperature_2m=None)):
            with self.subTest(patch=patch):
                r=row(**patch);self.assertEqual(visibility(r),r["visibility_m"])

    def test_missing_context_never_invented(self):
        r=row();r["mos_values"]["quality_control"]["surface_ok"]=False
        self.assertEqual(visibility(r),5000)
        r["mos_values"]["quality_control"]["cloud"]="missing"
        self.assertEqual(ceiling(r),(None,None,None))

    def test_ceiling_retains_existing_height_and_signal(self):
        r=row();height,score,signal=ceiling(r)
        self.assertEqual(height,3400)
        self.assertGreaterEqual(score,0);self.assertLessEqual(score,1)
        r["mos_values"]["ceiling"]=700;r["mos_values"]["bkn"]=.1
        r["cloud_cover_low"]=5
        height,score,signal=ceiling(r)
        self.assertEqual(height,700);self.assertIs(signal,True)
        r["relative_humidity_850hPa"]=None
        self.assertEqual(ceiling(r),(700,None,True))

    def test_conditional_height_not_cloud_base(self):
        r=row(cloud_cover_low=20,estimated_cloud_base_ft=200)
        r["mos_values"]["bkn"]=.1
        h,s,flag=ceiling(r)
        self.assertIsNone(h);self.assertIsNotNone(s)

    def test_station_time_guard_and_idempotence(self):
        rows=[row(),row(forecast_time="2026-12-01T07:00"),
              row(forecast_time="2026-12-03T08:00")]
        before=deepcopy(rows)
        self.assertEqual(apply(rows,"VVTX",STAMP,parse),0)
        self.assertEqual(rows,before)
        self.assertEqual(apply(rows,"VVTH",STAMP,parse,publication=STAMP+timedelta(hours=1)),1)
        self.assertEqual(rows[0]["visibility_m"],8000)
        self.assertIn(VERSION,rows[0]["mos_values"])
        self.assertEqual(rows[1:],before[1:])
        snapshot=deepcopy(rows);self.assertEqual(apply(rows,"VVTH",STAMP,parse),0)
        self.assertEqual(rows,snapshot)
        summer=[row(forecast_time="2026-07-01T09:00")]
        self.assertEqual(apply(summer,"VVTH",STAMP.replace(month=7),parse),0)
        self.assertNotIn(VERSION,summer[0]["mos_values"])
        no_future=[row()]
        self.assertEqual(apply(no_future,"VVTH",STAMP,parse,publication=STAMP+timedelta(hours=3)),0)
        self.assertNotIn(VERSION,no_future[0]["mos_values"])

class TestMultiStationPublish(unittest.TestCase):
    def test_bias_configuration_not_replaced_by_grid_profiles(self):
        from unittest.mock import Mock, patch
        import compute
        from central import TZ
        first, second = {"31": 300}, {"41": 400}
        config = Mock()
        def request(method, params):
            values = {"VVTX": first, "VVTH": second} if params["id"] == "eq."+compute.site_bias.VERSION else {}
            return Mock(json=lambda: [{"parameters": values}])
        config.request.side_effect = request
        raw, products = Mock(), Mock()
        stamp = datetime(2026,12,1,7,tzinfo=TZ)
        def latest(name, metadata=False, cycle=None):
            if name == compute.GRID:
                return None
            return (stamp, "2026-12-01T00:00:00+00:00") if metadata else ({}, stamp, "2026-12-01T00:00:00+00:00")
        raw.latest.side_effect = latest
        products.published.return_value = False
        with patch.object(compute,"configured_store",return_value=config), \
             patch.object(compute,"calculate",return_value=[]), \
             patch.object(compute,"has_coverage",return_value=True), \
             patch.object(compute,"refresh_product"), \
             patch.object(compute.site_bias,"apply") as bias:
            self.assertTrue(compute.publish(raw,products,["VVTX","VVTH"]))
            self.assertEqual([call.args[2] for call in bias.call_args_list],[first,second])
            self.assertTrue(all(compute.site_bias.VERSION in call.args[4] for call in products.publish.call_args_list))


if __name__=="__main__":
    unittest.main()
