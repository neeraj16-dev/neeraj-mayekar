"""A small synthetic network with believable shared weather, for testing rules
on faults whose size, time and station differ from the real pack."""
import csv
from pathlib import Path

import numpy as np
import pandas as pd

from checker.network import solar_elevation, clear_sky_ghi

LAT, LON = 47.0, 8.0                      # deliberately not the real pack's location
ELEV = {"A1": 400, "A2": 520, "A3": 610, "A4": 450, "A5": 700}
START, DAYS = pd.Timestamp("2024-06-01"), 16
RAIN_DAYS = [2, 5, 9, 12]


def _rmc(t):
    def dm(v, w):
        v = abs(v); d = int(v)
        return f"{d:0{w}d}{(v - d) * 60:07.4f}"
    body = f"GPRMC,{t:%H%M%S}.00,A,{dm(LAT, 2)},N,{dm(LON, 3)},E,0.0,0.0,{t:%d%m%y},,,A"
    c = 0
    for ch in body:
        c ^= ord(ch)
    return f"${body}*{c:02X}"


def weather(seed=1):
    """Return {station: DataFrame} of clean readings indexed by time."""
    rng = np.random.default_rng(seed)
    t = pd.date_range(START, periods=DAYS * 144, freq="10min")
    n = len(t)
    hours = (t - START) / pd.Timedelta(hours=1)
    slow = np.sin(2 * np.pi * hours / (24 * 5.3))                       # multi-day weather wave
    cloud = np.clip(0.75 + 0.25 * np.sin(2 * np.pi * hours / 31) + rng.normal(0, 0.05, n), 0.2, 1)
    elev = solar_elevation(t, LAT, LON)
    ghi0 = clear_sky_ghi(elev) * cloud
    diurnal = 6 * np.sin(2 * np.pi * (hours - 9) / 24)                  # warmest mid-afternoon
    rain_on = np.zeros(n)
    for d in RAIN_DAYS:
        rain_on[(hours >= d * 24 + 6) & (hours < d * 24 + 14)] = 1
    wind0 = np.clip(9 + 4 * slow + 3 * np.sin(2 * np.pi * hours / 24) + rng.normal(0, 1, n), 0.5, None)
    out = {}
    for sid, z in ELEV.items():
        temp = 15 + diurnal + 3 * slow - 0.0065 * z + rng.normal(0, 0.3, n)
        p_sl = 1013 + 7 * slow + rng.normal(0, 0.15, n)
        pres = p_sl * np.exp(-z * 9.80665 / (287.05 * (temp + 273.15)))
        rh = np.clip(55 - 2.0 * (diurnal + 3 * slow) + 30 * rain_on + rng.normal(0, 2, n), 8, 97)
        wind = np.clip(wind0 * rng.uniform(0.85, 1.15) + rng.normal(0, 0.8, n), 0, None)
        rain = np.round(rain_on * rng.choice([0, 0.2, 0.4], n, p=[0.3, 0.5, 0.2]) / 0.2) * 0.2
        ghi = np.clip(ghi0 * rng.uniform(0.95, 1.05) + rng.normal(0, 8, n), 0, None) * (elev > -1)
        out[sid] = pd.DataFrame({
            "temp_c": temp.round(1), "rh_pct": rh.round(0), "pressure_hpa": pres.round(1),
            "wind_kmh": wind.round(1), "wind_dir_deg": rng.integers(200, 300, n),
            "rain_mm": rain.round(1), "ghi_wm2": ghi.round(0).astype(int)}, index=t)
    return out


def write_pack(folder: Path, data: dict):
    (folder / "data").mkdir(parents=True)
    (folder / "gps").mkdir()
    with open(folder / "stations.csv", "w", newline="") as f:
        f.write("station_id,name,lat,lon,elevation_m,installed,logger_interval_min\n")
        for sid, z in ELEV.items():
            f.write(f"{sid},{sid},{LAT},{LON},{z},2023-01-01,10\n")
    for sid, df in data.items():
        out = df.copy()
        out.insert(0, "timestamp_utc", out.index.strftime("%Y-%m-%d %H:%M"))
        out.to_csv(folder / "data" / f"{sid}.csv", index=False)
        with open(folder / "gps" / f"{sid}.nmea", "w") as g:
            for t in pd.date_range(df.index[0], df.index[-1], freq="h"):
                g.write(f"{t + pd.Timedelta(seconds=1):%Y-%m-%d %H:%M:%S},{_rmc(t)}\n")
