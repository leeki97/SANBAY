from unittest import TestCase
from unittest.mock import patch,MagicMock
from email.utils import formatdate
import requests
import meteo_limit as ml
import circulation as c
import meteorology as m


def response(status,delay=None):
    r=requests.Response()
    r.status_code=status
    if delay is not None:r.headers["Retry-After"]=delay
    return r


class QuotaTests(TestCase):
    def test_retry_header(self):
        for header in ("123",formatdate(1123,usegmt=True)):
            gate=ml.Gate()
            client=MagicMock()
            client.get.side_effect=[response(429,header),response(200)]
            with patch("meteo_limit.time.time",return_value=1000) as clock:
                with self.assertRaises(ml.Limited):gate.get("test",session=client)
                self.assertEqual(gate.status(),dict(seconds=123,server=True))
                with self.assertRaises(ml.Limited):gate.get("test",session=client)
                self.assertEqual(client.get.call_count,1)
                clock.return_value=1124
                self.assertEqual(gate.get("test",session=client).status_code,200)
                self.assertFalse(gate.status())

    def test_fallback(self):
        gate=ml.Gate()
        with patch("requests.get",return_value=response(429)),patch("meteo_limit.time.time",return_value=1000) as clock:
            for expected in [60,180,600,1800,1800]:
                with self.assertRaises(ml.Limited):gate.get("test")
                self.assertEqual(gate.status(),dict(seconds=expected,server=False))
                clock.return_value+=expected+1

    def test_stop_scan_and_vvtx(self):
        gate=ml.Gate()
        with patch.object(c,"gate",gate),patch.object(m,"gate",gate),patch("requests.get",side_effect=[response(200),response(429)]) as call,patch.object(c,"decode",return_value={"t":{}}):
            call.side_effect=[MagicMock(status_code=200),response(429)]
            with self.assertRaises(ml.Limited):c.fetch_grid()
            self.assertEqual(call.call_count,2)
            with patch("requests.Session.get") as session:
                with self.assertRaises(ml.Limited):
                    m.fetch_open_meteo.__wrapped__(19.9017,105.4678,"kmh","limited")
                session.assert_not_called()

    def test_grid_fields(self):
        self.assertEqual(len(c.query([(40,90)])["hourly"].split(",")),4)
        self.assertIn("vertical_velocity_700hPa",c.query([(20,104)])["hourly"])
