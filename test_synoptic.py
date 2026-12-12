import unittest
from copy import deepcopy
from synoptic import analyze,FIELDS


class RegionalTest(unittest.TestCase):
    def setUp(self):
        self.t="2026-12-12T18:00"
        self.grid=[]
        for lat,lon,pressure,angle in [(20,105,1010,120),(22,105,1014,0),(18,105,1010,180),(20,107,1010,90),(20,103,1010,270)]:
            self.grid.append(dict(latitude=lat,longitude=lon,utc_offset_seconds=25200,hourly_units=dict(FIELDS),
                hourly=dict(time=[self.t],pressure_msl=[pressure],surface_pressure=[950],temperature_850hPa=[14],
                            wind_direction_700hPa=[angle],wind_speed_700hPa=[5],vertical_velocity_700hPa=[.05])))

    def test_convergence(self):
        p=analyze(self.grid,20,105)[self.t]
        self.assertEqual(p["ns"],4)
        self.assertGreater(p["conv"],0)
        self.grid[1]["hourly"]["time"]=["2026-12-12T17:00"]
        self.assertNotIn("conv",analyze(self.grid,20,105)[self.t])

    def test_missing(self):
        self.grid[0]["hourly"]["surface_pressure"]=[810]
        self.grid[0]["hourly_units"]["vertical_velocity_700hPa"]="Pa/s"
        p=analyze(self.grid,20,105)[self.t]
        self.assertNotIn("t850",p)
        self.assertNotIn("w700",p)
        self.assertFalse(analyze(self.grid[::-1],20,105))

