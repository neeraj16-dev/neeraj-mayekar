"""Stage 4-5 rules on a synthetic network. Every fault here has a size, time and
station that do not occur in the real pack, so passing means the rule measures
the fault rather than recognising a known one.

Run: python -m unittest discover -s tests   (from the repo root)
"""
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from checker.__main__ import run
from tests.synth import weather, write_pack, START


def day(n, hh="00:00"):
    return START + pd.Timedelta(days=n) + pd.Timedelta(hh + ":00")


def check(data):
    with tempfile.TemporaryDirectory() as d:
        write_pack(Path(d) / "pack", data)
        out = Path(d) / "flags.csv"
        run(Path(d) / "pack", out)
        return pd.read_csv(out, dtype=str, keep_default_na=False)


def acting(f):
    """Flags that change the data (exclude/correct), ignoring keep rows."""
    return f[f.action != "keep"]


class TestCleanNetwork(unittest.TestCase):
    def test_no_false_alarms(self):
        for seed in (1, 2, 3):
            f = acting(check(weather(seed)))
            self.assertEqual(len(f), 0, f"seed {seed}:\n" + f[["station_id", "channel", "issue", "note"]].to_string())


class TestFaults(unittest.TestCase):
    def setUp(self):
        self.w = weather(7)

    def only(self, f, sid, ch):
        x = acting(f)
        x = x[(x.station_id == sid) & (x.channel == ch)]
        others = acting(f)[~acting(f).index.isin(x.index)]
        self.assertEqual(len(others), 0, "unexpected flags:\n" + others[["station_id", "channel", "issue", "note"]].to_string())
        return x

    def test_pressure_step_is_measured(self):
        self.w["A3"].loc[day(6, "09:30"):, "pressure_hpa"] -= 4.2
        x = self.only(check(self.w), "A3", "pressure_hpa")
        self.assertEqual(list(x.action), ["correct"])
        self.assertEqual(x.start_utc.iloc[0], "2024-06-07 09:30")
        self.assertRegex(x.note.iloc[0], r"add 4\.[0-4] hPa")

    def test_wind_unit_change_is_corrected(self):
        self.w["A2"].loc[day(8, "13:00"):, "wind_kmh"] = (self.w["A2"].loc[day(8, "13:00"):, "wind_kmh"] / 1.852).round(1)
        x = self.only(check(self.w), "A2", "wind_kmh")
        fix = x[x.action == "correct"]
        self.assertEqual(len(fix), 1)
        self.assertIn("knots", fix.issue.iloc[0])
        self.assertIn("multiply wind_kmh by 1.85", fix.note.iloc[0])

    def test_wind_change_without_unit_is_excluded(self):
        self.w["A4"].loc[day(8):, "wind_kmh"] *= 0.45
        x = self.only(check(self.w), "A4", "wind_kmh")
        self.assertEqual(list(x.action), ["exclude"])

    def test_stuck_temperature(self):
        self.w["A1"].loc[day(4, "02:00"):day(4, "13:00"), "temp_c"] = 11.3
        x = self.only(check(self.w), "A1", "temp_c")
        self.assertEqual((x.issue.iloc[0], x.start_utc.iloc[0], x.end_utc.iloc[0]),
                         ("stuck sensor", "2024-06-05 02:00", "2024-06-05 13:00"))

    def test_error_code_spike(self):
        self.w["A5"].loc[day(10, "07:20"), "temp_c"] = 85.0
        x = self.only(check(self.w), "A5", "temp_c")
        self.assertEqual(x.start_utc.iloc[0], "2024-06-11 07:20")
        self.assertIn("error code", x.note.iloc[0])

    def test_humidity_saturated(self):
        sl = slice(day(6, "20:00"), day(8, "08:00"))
        self.w["A4"].loc[sl, "rh_pct"] = np.random.default_rng(0).integers(99, 104, len(self.w["A4"].loc[sl]))
        x = self.only(check(self.w), "A4", "rh_pct")
        self.assertEqual(x.issue.iloc[0], "humidity sensor saturated")

    def test_blocked_gauge_then_release(self):
        a3 = self.w["A3"]
        a3.loc[day(5):day(12, "23:50"), "rain_mm"] = 0.0        # misses the day-5, 9 and 12 rain
        a3.loc[day(13, "10:00"):day(13, "10:20"), "rain_mm"] = [8.0, 7.6, 6.2]
        x = self.only(check(self.w), "A3", "rain_mm")
        self.assertEqual(sorted(x.issue), ["rain gauge blocked", "stored water released"])
        rel = x[x.issue == "stored water released"]
        self.assertEqual((rel.start_utc.iloc[0], rel.end_utc.iloc[0]), ("2024-06-14 10:00", "2024-06-14 10:20"))

    def test_sunshine_bias(self):
        a1 = self.w["A1"]
        late = a1.index >= day(7)
        a1.loc[late, "temp_c"] = (a1.temp_c[late] + 0.004 * a1.ghi_wm2[late]).round(1)   # up to ~+3.5 C at noon
        x = self.only(check(self.w), "A1", "temp_c")
        self.assertEqual(x.issue.iloc[0], "temperature biased in sunshine")
        self.assertIn(x.start_utc.iloc[0][:10], ("2024-06-07", "2024-06-08", "2024-06-09"))


if __name__ == "__main__":
    unittest.main()
