from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from meteorology import parse_forecasts, parse_local_dt
from saved_weather import GRID, POINTS, obtain


class SavedWeatherTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "saved.sqlite3"
        self.now = parse_local_dt("2026-12-12T10:00")
        self.end = "2026-12-13T11:00"
        self.rows = parse_forecasts({"hourly": {"time": [self.end], "visibility": [500]}})
        self.load = Mock(return_value=self.rows)

    def test_reopen(self):
        obtain("VVTX", self.now, self.load, db=self.db)
        saved = obtain("VVTX", self.now + timedelta(hours=15), self.load, db=self.db)
        self.assertEqual(saved, (self.rows, self.now, "saved", None))
        self.load.assert_called_once()
        self.assertEqual(obtain("VVYB", self.now, db=self.db)[2], "missing")

    def test_manual_failure_keeps_copy(self):
        obtain("VVTX", self.now, self.load, db=self.db)
        error = RuntimeError("HTTP 429")
        self.load.side_effect = error
        retry = obtain("VVTX", self.now, self.load, True, self.db)
        self.assertEqual(retry, (self.rows, self.now, "saved", error))
        self.assertEqual(obtain("VVTX", self.now, db=self.db)[0], self.rows)

    def test_expiry_does_not_fetch(self):
        obtain("VVTX", self.now, self.load, db=self.db)
        later = self.now + timedelta(days=2)
        self.assertEqual(obtain("VVTX", later, self.load, db=self.db)[2], "expired")
        self.load.assert_called_once()

    def test_grid(self):
        frames = {self.end: {point: {"p": 1005} for point in POINTS}}
        self.assertEqual(obtain(GRID, self.now, db=self.db)[2], "missing")
        obtain(GRID, self.now, lambda token: frames, True, self.db)
        self.assertEqual(obtain(GRID, self.now + timedelta(hours=14), db=self.db),
                         (frames, self.now, "saved", None))
