import io
import unittest
from verify_visibility import read, compare


class Verification(unittest.TestCase):
    def test_common_and_coverage(self):
        out=compare([("VVTX",12,400,400,400),("VVTX",12,700,2000,700),
                     ("VVTX",12,10000,10000,900),("VVTX",12,500,500,None)])["all"]
        self.assertEqual(out["common_cases"],3)
        self.assertEqual(out["candidate_available"],3)
        self.assertEqual(out["baseline_available"],4)
        self.assertEqual(out["baseline"]["thresholds"]["1000"]["POD"],.5)
        self.assertEqual(out["candidate"]["thresholds"]["1000"]["POD"],1)
        self.assertEqual(out["candidate"]["thresholds"]["1000"]["FAR"],.33333)

    def test_reject_leakage(self):
        header="icao,issued_at,valid_at,observed_at,observed_m,baseline_m,candidate_m\n"
        with self.assertRaises(ValueError):
            list(read(io.StringIO(header+"VVTX,2026-12-01T08:00Z,2026-12-01T08:00Z,2026-12-01T08:00Z,600,700,500\n")))

    def test_censored(self):
        f=io.StringIO("icao,issued_at,valid_at,observed_at,observed_m,baseline_m,candidate_m\n"
                      "VVTX,2026-12-01T00:00Z,2026-12-01T08:00Z,2026-12-01T08:00Z,9999,20000,10000\n")
        self.assertEqual(compare(read(f))["all"]["candidate"]["mae_capped_m"],0)
