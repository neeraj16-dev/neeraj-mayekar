"""Packs with less to work with: missing columns, too few stations.

The checker must not crash, must not make corrections it has no reference
for, and must say which checks it could not run.
"""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from checker.__main__ import run
from tests.synth import weather, write_pack, START


def run_pack(data):
    with tempfile.TemporaryDirectory() as d:
        write_pack(Path(d) / "pack", data)
        out = Path(d) / "flags.csv"
        run(Path(d) / "pack", out)
        return pd.read_csv(out, dtype=str, keep_default_na=False), run.skipped


def with_faults(data, sid):
    later = START + pd.Timedelta(days=7)
    data[sid].loc[later:, "pressure_hpa"] += 5.0
    data[sid].loc[later:, "wind_kmh"] = (data[sid].loc[later:, "wind_kmh"] / 3.6).round(1)
    return data


class TestDegraded(unittest.TestCase):
    def test_missing_columns_everywhere(self):
        w = {s: df.drop(columns=["pressure_hpa", "ghi_wm2"]) for s, df in weather(4).items()}
        flags, skipped = run_pack(w)
        what = {(s, c) for s, c, _ in skipped}
        for sid in w:
            self.assertIn((sid, "pressure step vs neighbours"), what)
            self.assertIn((sid, "impossible sunlight"), what)
            self.assertIn((sid, "temperature bias in sunshine"), what)
        self.assertFalse((flags.channel.isin(["pressure_hpa", "ghi_wm2"])).any())

    def test_one_station_missing_a_column(self):
        w = weather(4)
        w["A2"] = w["A2"].drop(columns=["rain_mm"])
        _, skipped = run_pack(w)
        rain_skips = [s for s, c, _ in skipped if c == "rain gauge blocked / released"]
        self.assertEqual(rain_skips, ["A2"])

    def test_single_station_makes_no_cross_station_corrections(self):
        w = with_faults({"A1": weather(5)["A1"]}, "A1")
        flags, skipped = run_pack(w)
        self.assertFalse((flags.action == "correct").any(), flags.to_string())
        what = {c for _, c, _ in skipped}
        self.assertTrue({"pressure step vs neighbours", "wind units / sensor change"} <= what)

    def test_two_stations_is_not_enough_for_a_reference(self):
        full = weather(5)
        w = with_faults({"A1": full["A1"], "A2": full["A2"]}, "A1")
        flags, skipped = run_pack(w)
        self.assertFalse((flags.action == "correct").any(), flags.to_string())
        self.assertTrue(any("only 1 other station" in why for _, _, why in skipped))

    def test_three_stations_is_enough(self):
        full = weather(5)
        w = with_faults({k: full[k] for k in ("A1", "A2", "A3")}, "A1")
        flags, _ = run_pack(w)
        fixed = set(flags[flags.action == "correct"].channel)
        self.assertEqual(fixed, {"pressure_hpa", "wind_kmh"}, flags.to_string())


if __name__ == "__main__":
    unittest.main()
