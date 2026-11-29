"""Stage 1-3 rules on small synthetic packs (no real data needed).

Run: python -m unittest discover -s tests   (from the repo root)
"""
import csv
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from checker.__main__ import run

LAT, LON, ELEV = 45.5, -73.6, 100


def nmea_rmc(t: pd.Timestamp, status="A", lat=LAT, lon=LON, break_checksum=False):
    def dm(v, pos, neg, w):
        h = pos if v >= 0 else neg
        v = abs(v); d = int(v)
        return f"{d:0{w}d}{(v - d) * 60:07.4f}", h
    la, ns = dm(lat, "N", "S", 2)
    lo, ew = dm(lon, "E", "W", 3)
    body = (f"GPRMC,{t:%H%M%S}.00,{status},{la},{ns},{lo},{ew},0.0,0.0,{t:%d%m%y},,,A"
            if status == "A" else f"GPRMC,{t:%H%M%S}.00,V,,,,,,,{t:%d%m%y},,,N")
    c = 0
    for ch in body:
        c ^= ord(ch)
    if break_checksum:
        c ^= 0x5A
    return f"${body}*{c:02X}"


def make_pack(folder: Path, rows_fn=None, gps_fn=None, sheet_lat=LAT, days=2):
    """One station 'X1'. rows_fn(list_of_dicts) and gps_fn(list_of_(logged, sentence))
    may edit the clean rows in place to inject a fault."""
    (folder / "data").mkdir(parents=True)
    (folder / "gps").mkdir()
    with open(folder / "stations.csv", "w", newline="") as f:
        f.write("station_id,name,lat,lon,elevation_m,installed,logger_interval_min\n")
        f.write(f"X1,Test,{sheet_lat},{LON},{ELEV},2024-01-01,10\n")
    times = pd.date_range("2025-01-01", periods=days * 144, freq="10min")
    rows = [dict(timestamp_utc=t.strftime("%Y-%m-%d %H:%M"), temp_c=f"{i % 50 / 10:.1f}",
                 rh_pct=f"{40 + i % 30}.0") for i, t in enumerate(times)]   # varying, so not 'stuck'
    gps = [(t + pd.Timedelta(seconds=1), nmea_rmc(t)) for t in pd.date_range(times[0], times[-1], freq="h")]
    if rows_fn:
        rows_fn(rows)
    if gps_fn:
        gps_fn(gps)
    with open(folder / "data" / "X1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    with open(folder / "gps" / "X1.nmea", "w") as f:
        for logged, s in gps:
            f.write(f"{logged:%Y-%m-%d %H:%M:%S},{s}\n")


def shift_rows(rows, start, delta):
    for r in rows[start:]:
        r["timestamp_utc"] = (pd.Timestamp(r["timestamp_utc"]) + delta).strftime("%Y-%m-%d %H:%M")


def shift_gps(gps, from_true, delta):
    for i, (logged, s) in enumerate(gps):
        if logged >= from_true:
            gps[i] = (logged + delta, s)


class Base(unittest.TestCase):
    def flags(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            make_pack(Path(d) / "pack", **kw)
            out = Path(d) / "flags.csv"
            run(Path(d) / "pack", out)
            return pd.read_csv(out, dtype=str, keep_default_na=False)


class TestStructure(Base):
    def test_clean_pack_has_no_flags(self):
        self.assertEqual(len(self.flags()), 0)

    def test_gap_with_gps_still_running(self):
        f = self.flags(rows_fn=lambda r: r.__delitem__(slice(50, 62)))
        self.assertEqual(len(f), 1)
        self.assertEqual((f.channel[0], f.action[0], f.start_utc[0], f.end_utc[0]),
                         ("all", "exclude", "2025-01-01 08:20", "2025-01-01 10:10"))
        self.assertIn("logger was running", f.note[0])

    def test_exact_duplicate_block_appended(self):
        f = self.flags(rows_fn=lambda r: r.extend([dict(x) for x in r[10:16]]))
        self.assertEqual(len(f), 1)
        self.assertEqual(f.issue[0], "duplicated rows")
        self.assertIn("appended after the last row", f.note[0])

    def test_conflicting_duplicate(self):
        def inject(r):
            r.insert(21, dict(r[20], temp_c="9.9"))
        f = self.flags(rows_fn=inject)
        self.assertEqual(list(f.issue), ["conflicting rows for the same time"])

    def test_empty_value(self):
        def inject(r):
            r[5]["rh_pct"] = ""
        f = self.flags(rows_fn=inject)
        self.assertEqual((f.channel[0], f.start_utc[0]), ("rh_pct", "2025-01-01 00:50"))


class TestClock(Base):
    def test_clock_falls_back_mid_file(self):
        # like the real pack: after row 100 the logger runs 6 h behind
        f = self.flags(rows_fn=lambda r: shift_rows(r, 100, -pd.Timedelta(hours=6)),
                       gps_fn=lambda g: shift_gps(g, pd.Timestamp("2025-01-01 16:40"), -pd.Timedelta(hours=6)))
        self.assertEqual(len(f), 1, f.to_string())
        self.assertEqual((f.channel[0], f.action[0], f.start_utc[0]), ("timestamp_utc", "correct", "2025-01-01 16:40"))
        self.assertIn("add 6 h", f.note[0])

    def test_clock_jumps_forward_mid_file(self):
        f = self.flags(rows_fn=lambda r: shift_rows(r, 100, pd.Timedelta(hours=1)),
                       gps_fn=lambda g: shift_gps(g, pd.Timestamp("2025-01-01 16:40"), pd.Timedelta(hours=1)))
        self.assertEqual(len(f), 1, f.to_string())
        self.assertIn("subtract 1 h", f.note[0])

    def test_clock_wrong_from_start(self):
        f = self.flags(rows_fn=lambda r: shift_rows(r, 0, pd.Timedelta(minutes=30)),
                       gps_fn=lambda g: shift_gps(g, pd.Timestamp("2000-01-01"), pd.Timedelta(minutes=30)))
        self.assertEqual(len(f), 1, f.to_string())
        self.assertEqual(f.start_utc[0], "2025-01-01 00:00")
        self.assertIn("subtract 30 min", f.note[0])

    def test_bad_checksum_sentences_are_ignored(self):
        # sentences claiming a big offset but failing checksum must not create a clock flag
        def inject(g):
            for i in range(5, 10):
                logged, _ = g[i]
                g[i] = (logged, nmea_rmc(logged - pd.Timedelta(hours=3), break_checksum=True))
        self.assertEqual(len(self.flags(gps_fn=inject)), 0)

    def test_no_fix_sentences_are_ignored(self):
        def inject(g):
            for i in range(5, 10):
                logged, _ = g[i]
                g[i] = (logged, nmea_rmc(logged - pd.Timedelta(hours=3), status="V"))
        self.assertEqual(len(self.flags(gps_fn=inject)), 0)


class TestPosition(Base):
    def test_sheet_latitude_typo(self):
        f = self.flags(sheet_lat=45.05)
        self.assertEqual((f.channel[0], f.action[0]), ("metadata", "correct"))
        self.assertIn("lat 45.05 -> 45.5000", f.note[0])


if __name__ == "__main__":
    unittest.main()
