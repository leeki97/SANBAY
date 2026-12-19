import unittest
from types import SimpleNamespace
from test_visibility import SITES, calculate, sample, parse_local_dt
from forecast_engine.regime_visibility import adjust, ZONE, SEA, moisture, sun_height_sine


def apply(code, unit="m/s", vis=1800, gap=False, mode=True):
    rows = [SimpleNamespace(
        forecast_time="2026-02-01T%02d:00" % h, wind_speed_10m=2 if unit=="m/s" else 7.2,
        wind_unit=unit, wind_direction_10m=90, relative_humidity_2m=99,
        temperature_2m=18, dew_point_2m=17.9, cloud_cover_low=95, cloud_cover=100,
        drizzle_risk=True, weather_code=51, precipitation=.1, rain=.1, showers=0,
        visibility_m=vis, mos_values={}) for h in (3,5 if gap else 4)]
    prof = {r.forecast_time:dict(rh850=95, s850=4, coherence850=.9, d850=90) for r in rows}
    for _ in range(2):
        adjust(rows,code,SITES[code],{},prof if mode else {},parse_local_dt)
    return rows[-1]


class SiteVisibility(unittest.TestCase):
    def test_profiles(self):
        self.assertEqual(set(SITES),set(ZONE))
        self.assertEqual(set(SEA),{c for c,s in SITES.items() if s["terrain"]=="coastal"})
        for code in SITES:
            with self.subTest(code=code):
                row=apply(code)
                self.assertEqual(row.mos_values["regime_visibility"]["station"],code)
                self.assertEqual(row.visibility_m,apply(code,"km/h").visibility_m)
                self.assertLess(row.visibility_m,apply(code,mode=False).visibility_m)
                self.assertEqual(apply(code,gap=True).visibility_m,1800)
                for v in [0,50,99,100,199,200,499,500,999,10000,None]:
                    self.assertEqual(apply(code,vis=v).visibility_m,v)
                self.assertEqual(row.mos_values["regime_visibility"]["before"],1800)

    def test_local_night(self):
        for site in SITES.values():
            self.assertLess(sun_height_sine(site,parse_local_dt("2026-06-01T02:00")),0)
            self.assertGreater(sun_height_sine(site,parse_local_dt("2026-06-01T12:00")),.8)

    def test_accumulation(self):
        from forecast_engine.fog_context import surface
        rainfall = surface(dict(hourly=dict(time=list(range(24)),precipitation=[.1]*24),
                                hourly_units=dict(precipitation="mm")))
        self.assertEqual(rainfall[23],dict(rain3=.3,rain6=.6,rain12=1.2,rain24=2.4))
        self.assertNotIn("rain12",rainfall[10])
        self.assertAlmostEqual(moisture(rainfall[23]),.4)

    def test_all_pipelines(self):
        for code in SITES:
            raw=sample([1800]*3,51)
            r=calculate({"best_match":raw},code)[1]
            self.assertEqual(r["mos_values"]["regime_visibility"]["station"],code)
