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
        times=["2026-12-01T%02d:00"%h for h in range(24)]
        rainfall = surface(dict(utc_offset_seconds=25200,hourly=dict(time=times,precipitation=[.1]*24),
                                hourly_units=dict(precipitation="mm")))
        self.assertEqual(rainfall[times[23]],dict(rain3=.3,rain6=.6,rain12=1.2,rain24=2.4))
        self.assertNotIn("rain12",rainfall[times[10]])
        self.assertAlmostEqual(moisture(rainfall[times[23]]),.4)

    def test_all_pipelines(self):
        for code in SITES:
            raw=sample([1800]*3,51)
            r=calculate({"best_match":raw},code)[1]
            self.assertEqual(r["mos_values"]["regime_visibility"]["station"],code)


class MistRegression(unittest.TestCase):
    def test_ifs_guards(self):
        from forecast_engine.meteorology import _apply_mist
        for code in SITES:
            def run(v=700, wind=18., unit="km/h", gap=False, rain=0., omit=False):
                times = ["2026-07-01T10:00", "2026-07-01T12:00" if gap else "2026-07-01T11:00"]
                h = dict(time=times, visibility=[5000, v], temperature_2m=[30]*2,
                         dew_point_2m=[23]*2, wind_speed_10m=[wind]*2, wind_direction_10m=[90]*2)
                u = dict(visibility="m", temperature_2m="°C", dew_point_2m="°C",
                         wind_speed_10m=unit, wind_direction_10m="°")
                if omit:
                    del h["dew_point_2m"]
                rows = [SimpleNamespace(forecast_time=t, visibility_m=v, precipitation=rain,
                                        mos_values={}, weather_code=3, drizzle_risk=False,
                                        vis_source="IFS") for t in times]
                raw = dict(ifs=dict(hourly=h, hourly_units=u, utc_offset_seconds=25200))
                _apply_mist(rows, raw, code)
                first = rows[1].visibility_m
                _apply_mist(rows, raw, code)
                self.assertEqual(first, rows[1].visibility_m)
                return first
            with self.subTest(code=code):
                self.assertGreater(run(), 1000)
                self.assertEqual(run(), run(wind=5, unit="m/s"))
                self.assertEqual(run(unit="kn"), 700)
                self.assertEqual(run(gap=True), 700)
                self.assertEqual(run(omit=True), 700)
                self.assertEqual(run(rain=2), 700)
                for v in (0, 50, 99, 199, 499):
                    self.assertEqual(run(v), v)


class DenseMist(unittest.TestCase):
    def run_case(self, code, v, gap=False, drizzle=False):
        from forecast_engine.meteorology import _dense_mist
        rows = [SimpleNamespace(
            forecast_time="2026-11-18T%02d:00" % hr, weather_code=53 if drizzle else 45,
            visibility_m=v, precipitation=.5 if drizzle else 0, cloud_cover_low=95,
            drizzle_risk=drizzle, vis_source="IFS", mos_values={})
            for hr in ((6, 7, 8) if drizzle else (10, 11, 13 if gap else 12))]
        points = {r.forecast_time: (distance, 20, 19.7, 1.5, 30)
                  for r, distance in zip(rows, (3200, 1800 if drizzle else v, 3000))}
        _dense_mist(rows, code, points, {})
        first = rows[1].visibility_m
        _dense_mist(rows, code, points, {})
        self.assertEqual(first, rows[1].visibility_m)
        return first

    def test_threshold_guards(self):
        from forecast_engine.meteorology import _CHECKED
        self.assertEqual(len(_CHECKED), 12)
        for code in SITES:
            for v in (0, 50, 99, 199, 199.9):
                self.assertEqual(self.run_case(code, v), v)
            self.assertEqual(self.run_case(code, 400, gap=True), 400)
            for v in (300, 700):
                new = self.run_case(code, v)
                self.assertGreater(new, v)
                if code not in _CHECKED:
                    for k in (500, 1000):
                        self.assertEqual(v < k, new < k)

    def test_drizzle(self):
        self.assertLess(self.run_case("VVVH", 1800, drizzle=True), 500)
        self.assertGreaterEqual(self.run_case("VVKP", 1800, drizzle=True), 1000)

