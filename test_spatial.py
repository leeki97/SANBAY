from unittest import TestCase
from shared_ifs import spatial_signals,box,POINTS


class SpatialTests(TestCase):
    def setUp(self):
        self.frame={pt:dict(p=1010,ps=960,t2=33,t850=21,z500=5800) for pt in POINTS}

    def calculate(self,previous=None):
        return spatial_signals(self.frame,previous or {},box(19.9,105.47),19.9,105.47)

    def test_east_west(self):
        for x in (96,101,106):
            self.frame[16,x]["p"]=1008
        self.assertEqual(self.calculate()["troughEW"],2)
        self.assertLess(self.calculate()["troughNS"],0.5)
        del self.frame[16,101]
        self.assertLess(self.calculate().get("troughEW",0),.5)

    def test_north_south(self):
        for y in (11,16,21):
            self.frame[y,106]["p"]=1009
        self.assertEqual(self.calculate()["troughNS"],1)

    def test_west_terrain(self):
        self.assertEqual(self.calculate()['westT2'],33)
        for y in (16,21):
            self.frame[y,101]['ps']=804
        self.assertNotIn('westT2',self.calculate())

    def test_upper(self):
        for y in (16,21):
            self.frame[y,106]["z500"]=5780
        self.assertEqual(self.calculate()['upperLow'],20)
        self.assertEqual(self.calculate()['zDiff'],-20)
        del self.frame[21,111]['z500']
        self.assertNotIn('upperLow',self.calculate())

    def test_north(self):
        old={pt:p.copy() for pt,p in self.frame.items()}
        for y,x in POINTS:
            if y==26:
                old[y,x]['p']=1018 if x<106 else 1016
                self.frame[y,x]['p']=1012 if x<106 else 1015
        a=self.calculate(old)
        self.assertEqual((a['eastBias'],a['oldBias']),(3,-2))
        self.assertLess(a['northChange'],-1)
        del old[26,116]
        self.assertNotIn('oldBias',self.calculate(old))

    def test_rotation_needs_pressure_and_four_tangents(self):
        for key,pressure,offset in (("cyclone",1007,0),("anticyclone",1013,180)):
            self.setUp()
            self.frame[16,106]["p"]=pressure
            self.assertNotIn(key,self.calculate())
            for pt,d in [((16,111),180),((21,106),90),((16,101),0),((11,106),270)]:
                self.frame[pt].update(s850=5,d850=(d+offset)%360)
            result=self.calculate()
            self.assertEqual(result[key],3)
            self.assertEqual(result[key+"At"],[16,106])
            self.frame[11,106]["d850"]=(90+offset)%360
            self.assertNotIn(key,self.calculate())

    def test_opposing_flows(self):
        for (y,x),p in self.frame.items():
            p.update(s850=6,d850=225 if y==16 else 45)
        a=self.calculate()
        self.assertEqual(a["monsoonShear"],3)
        self.assertEqual(a["confluent"],3)
        self.assertEqual(a["swArea"],0)
        del self.frame[16,106]["s850"]
        self.assertNotIn("monsoonShear",self.calculate())

    def test_ridge_needs_both_rows(self):
        for (y,x),p in self.frame.items():
            p["z500"]=5800+3*(x-100)
        self.assertEqual(self.calculate()["riseEast500"],15)
        self.frame[21,111]["z500"]=5750
        self.assertLess(self.calculate()["riseEast500"],0)

    def test_axis_requires_two_complete_candidates(self):
        for x in (96,101,106):
            self.frame[16,x]["p"]=1008
        self.assertEqual(self.calculate()["troughEWAxis"],16)
        del self.frame[26,111]
        self.assertNotIn("troughEWAxis",self.calculate())

    def test_upper_rotation_requires_height_and_wind(self):
        self.frame[16,106]["z500"]=5820
        ring=[((16,111),0),((21,106),270),((16,101),180),((11,106),90)]
        for pt,d in ring:
            self.frame[pt].update(s500=5,d500=d)
        self.assertEqual(self.calculate()["high500"],20)
        self.frame[16,111]["d500"]=180
        self.assertNotIn("high500",self.calculate())

    def test_north_flank_needs_two_nearby_profiles(self):
        for y,pressure in [(26,1016),(21,1013),(16,1010)]:
            self.frame[y,106]['p']=pressure
        self.assertEqual(self.calculate()['northFlank'],0)
        for y,pressure in [(26,1015),(21,1012),(16,1010)]:
            self.frame[y,111]['p']=pressure
        self.assertEqual(self.calculate()['northFlank'],1)
        del self.frame[21,106]
        self.assertNotIn('northFlank',self.calculate())
