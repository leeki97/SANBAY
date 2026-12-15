from unittest import TestCase
import mos
import vvtx_cloud_rain as model
from datetime import datetime

class CheckModel(TestCase):
    def test_wind(self):
        data={k:[v] for k,v in zip(mos.FIELDS,[2000,22,21,85,7.2,.2,51,20,18,99,1010])}
        u=dict(cloud_cover="%",pressure_msl="hPa",wind_speed_10m="km/h",wind_gusts_10m="km/h")
        dt=datetime(2026,12,15,11)
        x=model.predict(dt,data,0,u)
        self.assertTrue(0<x["wet"]<1 and x["base"]>0)
        data.update(wind_speed_10m=[2],wind_gusts_10m=[5])
        u.update(wind_speed_10m="m/s",wind_gusts_10m="m/s")
        self.assertEqual(model.predict(dt,data,0,u),x)
        data["visibility"]=[None]
        self.assertIsNone(model.predict(dt,data,0,u))
