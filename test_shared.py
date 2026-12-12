from unittest import TestCase
from unittest.mock import patch
import shared_ifs as s
from airports import AIRPORT_DATABASE
from meteo_limit import Limited


class SharedGridTests(TestCase):
    def setUp(self):
        self.stamp="2026-12-12T18:00"
        self.items=[dict(latitude=y,longitude=x,utc_offset_seconds=25200,
            hourly_units={"pressure_msl":"hPa","surface_pressure":"hPa"},
            hourly={"time":[self.stamp],"pressure_msl":[1000+y],"surface_pressure":[960]})
            for y,x in s.POINTS]
        s.shared_grid.clear()

    def test_one_call_per_cycle(self):
        with patch.object(s.gate,'get') as get:
            get.return_value.json.return_value=self.items
            for site in AIRPORT_DATABASE.values():
                g=s.shared_grid("cycle1")
                p,rows=s.report(g,site["lat"],site["lon"])
                self.assertEqual(rows[self.stamp]["count"],25)
                self.assertEqual(len(rows[self.stamp]["checks"]),23)
                self.assertEqual(p[self.stamp]['ns'],5)
            get.assert_called_once()
            self.assertEqual(len(get.call_args.kwargs["params"]["latitude"].split(",")),25)
            s.shared_grid("cycle2")
            self.assertEqual(get.call_count,2)

    def test_rejected_response_not_cached(self):
        with patch.object(s.gate,'get') as get:
            get.side_effect=Limited()
            with self.assertRaises(Limited):s.shared_grid("cycle")
            get.side_effect=None
            get.return_value.json.return_value=self.items
            self.assertEqual(len(s.shared_grid("cycle")[self.stamp]),25)

    def test_missing_corner_and_wraparound(self):
        pts=s.box(19.9,105.4)
        g={k:dict(p=1010,s850=6,d850=359 if i%2 else 1) for i,k in enumerate(pts)}
        self.assertAlmostEqual(s.cell_profile(g,pts)['d850']%360,0,places=4)
        del g[pts[0]]['d850']
        self.assertNotIn('div850',s.cell_profile(g,pts))
        with self.assertRaises(ValueError):s.decode(self.items[::-1])
