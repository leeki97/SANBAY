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

    def test_triangle_only_with_one_terrain_corner(self):
        corners=s.box(19.9,105.4)
        for missing in range(4):
            frame={pt:dict(p=1000,ps=990,rh925=60+10*(i%2),s925=5,d925=270)
                   for i,pt in enumerate(corners)}
            frame[corners[missing]]=dict(p=1000,ps=914)
            profile=s.cell_profile(frame,corners)
            dx=5*111200*s.math.cos(s.math.radians(18.5))
            self.assertAlmostEqual(profile["triangle925"],-21600*5*10/dx)
            self.assertNotIn("advrh925",profile)
            _,reports=s.report({self.stamp:frame},19.9,105.4)
            self.assertEqual(sum(q[1]==-2 for q in reports[self.stamp]["checks"]),4)
            frame[corners[missing]]=dict(ps=980)
            self.assertNotIn("triangle925",s.cell_profile(frame,corners))
            frame[corners[missing]]=dict(p=1000,ps=914)
            frame[corners[(missing+1)%4]]=dict(ps=912)
            self.assertNotIn("triangle925",s.cell_profile(frame,corners))

    def test_terrain_850_and_unknown_pressure(self):
        pts=s.box(21.7167,104.8833)
        frame={pt:dict(p=1000,ps=990) for pt in pts}
        frame[pts[0]]["ps"]=760
        frame[pts[1]]["ps"]=None
        _,reports=s.report({self.stamp:frame},21.7167,104.8833)
        flags={q[0]:q[1] for q in reports[self.stamp]["checks"]}
        self.assertEqual(flags["Hội tụ 850 hPa"],-2)
        self.assertEqual(flags["Hội tụ 700 hPa"],-1)

    def test_opposing_vectors_are_not_a_prevailing_wind(self):
        pts=s.box(19.9,105.4)
        frame={pt:dict(p=1010,s850=10,d850=180 if i<2 else 0) for i,pt in enumerate(pts)}
        a=s.cell_profile(frame,pts)
        self.assertAlmostEqual(a["coherence850"],0)
        self.assertNotIn("d850",a)
        self.assertGreater(a["s850"],0)
