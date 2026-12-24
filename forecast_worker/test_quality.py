"""Regression tests for missing and inconsistent model inputs."""
import json
import unittest
from test_visibility import sample, calculate, SITES
from forecast_engine.quality_control import SPECS, prepare


def complete(code=3, visibility=6000):
    d = sample([visibility]*3, code)
    data = {"cloud_cover": 90, "cloud_cover_low": 80, "cloud_cover_mid": 30,
            "cloud_cover_high": 0, "rain": 0, "showers": 0, "cape": 100,
            "relative_humidity_850hPa": 85, "relative_humidity_700hPa": 70,
            "vertical_velocity_700hPa": 0.05, "surface_pressure": 1010,
            "wind_gusts_10m": 15, "precipitation_probability": 20}
    for k, v in data.items():
        d["hourly_units"][k] = SPECS[k][2][0]
        d["hourly"][k] = [v]*3
    return d


def row(d, code="VVTX", **kwargs):
    return calculate(dict(best_match=d, **kwargs), code)[1]


class Quality(unittest.TestCase):
    def test_empty_all_sites(self):
        for site in SITES:
            with self.subTest(site=site):
                d = sample([None]*3)
                d["hourly"] = {"time": d["hourly"]["time"]}
                r = row(d, site)
                for k in ("visibility_m", "temperature_2m", "dew_point_2m",
                          "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
                          "precipitation", "weather_code", "estimated_cloud_base_ft",
                          "estimated_cloud_top_ft", "pop_calibrated", "thunder_probability"):
                    self.assertIsNone(r[k], k)
                json.dumps(r, allow_nan=False)

    def test_wrong_unit_and_range(self):
        d = complete()
        d["hourly_units"]["temperature_2m"] = "°F"
        d["hourly"]["wind_speed_10m"][1] = -1
        d["hourly"]["weather_code"][1] = 44
        r = row(d)
        self.assertIsNone(r["temperature_2m"])
        self.assertIsNone(r["wind_speed_10m"])
        self.assertIsNone(r["weather_code"])
        self.assertEqual(r["visibility_m"], 6000)

    def test_clear_and_conflict(self):
        for code, status in [(0, "clear"), (51, "conflict")]:
            d = complete(code)
            for field in ("cloud_cover", "cloud_cover_low", "cloud_cover_mid"):
                d["hourly"][field] = [0]*3
            r = row(d)
            self.assertIsNone(r["estimated_cloud_base_ft"])
            self.assertIsNone(r["estimated_cloud_top_ft"])
            self.assertEqual(r["mos_values"]["quality_control"]["cloud"], status)

    def test_direct_ifs_same_hour_only(self):
        d = complete(visibility=None)
        ifs = sample([70,904,77])
        r = row(d, ifs=ifs, ifs_extended=False)
        self.assertEqual(r["visibility_m"], 904)
        self.assertTrue(r["mos_values"]["quality_control"]["direct_visibility_only"])
        self.assertFalse(r["station_calibrated"])

    def test_trace(self):
        d = complete()
        d["hourly"]["precipitation"][1] = 0.01
        self.assertEqual(row(d)["precipitation"], 0.01)

    def test_valid_fields(self):
        d = complete()
        r = row(d)
        self.assertTrue(r["mos_values"]["quality_control"]["surface_ok"])
        self.assertEqual(r["mos_values"]["quality_control"]["cloud"], "estimated")
        self.assertIsNotNone(r["estimated_cloud_base_ft"])
        json.dumps(r, allow_nan=False)

    def test_derived_rh_and_gust_units(self):
        d = complete()
        d["hourly"]["relative_humidity_2m"][1] = None
        d["hourly_units"]["wind_gusts_10m"] = "m/s"
        d["hourly"]["wind_gusts_10m"] = [5]*3
        out, q = prepare(d)
        self.assertIn("relative_humidity_2m", q[1]["derived"])
        self.assertGreater(q[1]["values"]["relative_humidity_2m"], 90)
        self.assertAlmostEqual(out["hourly"]["wind_gusts_10m"][1], 18)
        self.assertAlmostEqual(row(d)["wind_gusts_10m"], 18)

    def test_invalid_dewpoint(self):
        d = complete()
        d["hourly"]["dew_point_2m"][1] = 30
        r = row(d)
        self.assertIsNone(r["dew_point_2m"])
        self.assertIsNone(r["estimated_cloud_base_ft"])
        self.assertEqual(r["visibility_m"], 6000)

    def test_duplicates(self):
        d = complete()
        d["hourly"]["time"][1] = d["hourly"]["time"][0]
        with self.assertRaises(ValueError):
            row(d)


if __name__ == "__main__":
    unittest.main()
