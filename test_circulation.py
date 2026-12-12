import unittest
import circulation as c

class TestCirculation(unittest.TestCase):
    def test_missing(self):
        report=c.diagnose({"2026-12-12T06:00":{}},{"lat":20,"lon":105})
        row=next(iter(report.values()))
        self.assertEqual(len(row["checks"]),32)
        self.assertTrue(all(r[1]==-1 for r in row["checks"]))

    def test_trough(self):
        g={p:dict(p=1004+abs(p[0]-16)) for p in c.INNER}
        criteria={name:flag for name,flag,*_ in c.region(g,{})}
        self.assertEqual(criteria["Rãnh áp thấp mặt đất"],1)
        self.assertEqual(criteria["Rãnh áp thấp bị nén"],-1)
        self.assertEqual(criteria["Dải hội tụ nhiệt đới nghi vấn"],-1)
        self.assertFalse(c.band([(12,100),(12,102),(12,108),(12,110)]))

    def test_station(self):
        site={"lat":21.7167,"lon":104.8833}
        t="2026-12-12T06:00"
        row=c.diagnose({t:{(22,104):{"p":1010,"t2":22,"t925":19}}},site,{t:{"t2":15,"t925":18}})[t]
        flags={n:s for n,s,*_ in row["checks"]}
        self.assertEqual(flags["Nghịch nhiệt giữa 2 m và 925 hPa"],1)
        self.assertEqual(flags["Gió mùa Tây Nam"],-1)
