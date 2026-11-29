**Neeraj Mayekar**  
- **College Mail:** 1272250478@mitwpu.edu.in  
- **Personal Mail:** neerajmayekar16@gmail.com  
- **Video Link:** https://drive.google.com/file/d/1ZLXqJ25K4d7l8DhNbrNKpuYwBM7-JUdy/view?usp=sharing  
- **Run:** `python check.py <path-to-pack-folder>`

# Weather network checker

Reads a weather data pack (`stations.csv`, `data/<id>.csv`, `gps/<id>.nmea`) and writes
`flags.csv` into the folder you run it from. Each row in `flags.csv` names a station, a channel
and a time range, says what is wrong, and gives an action (`exclude`, `correct` or `keep`) with
one sentence of evidence. The checker only reads the pack. It never changes the original files,
and every `correct` row says exactly how to fix the value, including the units.

## How to run

Needs Python 3 with pandas and NumPy, both free (tested with Python 3.14 and pandas 2.3).

```
pip install -r requirements.txt
python check.py <path-to-pack-folder>
```

The pack folder is the one that contains `stations.csv`. `check.py` works from any folder, so
`flags.csv` lands wherever you run the command. Example, when the pack is the parent folder of
this repo:

```
python check.py ..
```

The console also prints:
- a GPS summary for each station (sentences read, sentences that failed their checksum and were
  ignored, sentences with no fix);
- a list headed **"Checks NOT run"**, if any check could not run because a column is missing,
  there are no usable GPS fixes, or there are fewer than 2 other stations to compare with. A
  check that did not run produces no flags, so having no flag does not mean the data is fine.

Tests (synthetic packs, the real data is not needed):

```
python -m unittest discover -s tests -t .
```

The data pack is not in this repository (see `.gitignore`).

## How it works

The checks run in this order. Each stage works on the output of the one before it, and readings
already excluded are hidden from later checks so the same problem is not reported twice. No
station, date or fault size from this pack is written into the code. Every step, factor and
start time is measured from the data each time it runs. The maintenance log is not read.

### 1. Logger clock (`checker/clock.py`, `structure.py`)
- Uses only GPS sentences of the RMC type that pass their checksum and have a valid fix
  (status `A`).
- Offset = logger timestamp − GPS time, rounded to whole minutes. An offset is only accepted
  when at least 3 sentences in a row agree on it.
- Where the offset changes, the checker finds the exact CSV row where the logger's own times
  jump, and every row after it is moved to true UTC.
- → `correct` on `timestamp_utc`, e.g. "add 6 h to these timestamp_utc values". All later
  checks use the corrected times.

### 2. File structure (`structure.py`)
- **Unreadable timestamps** and **rows off the 10-minute grid** → `exclude`.
- **Duplicate rows:**
  - Exact copies → `exclude` the copies and keep the originals. The note says if the copies were
    appended after the last row.
  - Same time but different values → `exclude` both.
- **Gaps:** every timestamp in the network's period that has no row → `exclude` on `all`. The
  note says whether the GPS file kept logging during the gap.
- **Empty or non-numeric values** → `exclude` on that channel.
- **Station in `stations.csv` with no data file** → `exclude` on `all`.

### 3. Station position (`gps_meta.py`)
- Compares `stations.csv` with the median of the valid GPS fixes. A position more than 200 m
  off, or an elevation more than 50 m off, → `correct` on `metadata` with the new value.
- When the sheet position is wrong, the GPS position is used for the sun calculations later on.

### 4. Single-station checks (`single.py`)
- **Humidity sensor saturated:** at least 97% for 12 h or more, while the other stations are
  mostly below 80% and no rain is falling → `exclude`.
- **Stuck sensor:** exactly the same value for more than 6 h while the station's other channels
  keep changing → `exclude`. Zero wind (calm), zero or night sunlight, and saturated humidity
  are not counted as stuck.
- **Single impossible readings (spikes):** one reading that jumps away and straight back
  (temperature by more than 10 °C, humidity by 40%, pressure by 5 hPa) → `exclude`. The note
  says when the value is a known sensor error code (−40, 85, −999).
- **Physical limits:** values no working sensor can give, e.g. humidity above 100% or negative
  rain → `exclude`.
- **Impossible sunlight:** more than 1.5 × clear-sky sunlight + 50 W/m² with the sun at least 5°
  up. The clear-sky value comes from the Haurwitz model at the sun height for that station and
  time. When at least half of 3 or more stations do this at the same moment, the issue is
  marked "network-wide", meaning it comes from the pack rather than one sensor. The readings are
  still excluded.
- **Sunlight sensor covered:** a mostly clear day when a station gets less than 30% of the
  sunlight the others got → `exclude`.

### 5. Comparing with other stations (`network.py`, `cross.py`)
Each station is compared with the **median of the other stations** (its *residual*):
- Temperature is moved to the station's height with the standard lapse rate (−6.5 °C per km).
- Pressure is moved with the hypsometric formula, using neighbours within 800 m of height where
  possible.

Weather moves the whole network together, so a residual that changes level and stays there
points to the instrument. Change points are found by splitting the residual where the
difference in mean is most significant (Welch t statistic), then refining to the exact
10-minute reading.

- **Pressure step:** a lasting step of 2 hPa or more → `correct`, "subtract X hPa from every
  pressure_hpa reading in this period". X is measured from the data. The side that is far from
  the network is the wrong side.
- **Wind units or sensor change:** a lasting change of 1.5× or more in the ratio to the network.
  - It is only corrected when all three of these hold:
    1. the factor matches a unit conversion (m/s ↔ km/h 3.6, knots 1.852, mph 1.609) within 10%;
    2. it is about the same against every neighbour separately (spread within 1.35×);
    3. it is about the same in light and strong wind (spread within 1.5× across speed bands).
  - Then → `correct`, "multiply wind_kmh by 3.60 to get km/h", and the change-over readings are
    excluded.
  - Otherwise → `exclude`, with the reason.
  - The note says the units are inferred from the network, not from sensor documentation.
- **Temperature biased in sunshine** (e.g. a damaged radiation shield): a lasting change in the
  *daytime* residual of at least 1 °C, when:
  - the night residual changes by no more than half as much;
  - the bias grows with sunlight.

  → `exclude` from the earliest change point that passes. The note gives how sure the start date
  is: the start is recomputed leaving out one neighbour at a time.
- **Rain gauge:**
  - **Blocked:** wet days (network median ≥ 2 mm) when the gauge recorded nearly nothing, adding
    up to at least 10 mm missed → `exclude`.
  - **Stored water released:** a burst of at least 5 mm in 10 minutes while no other gauge has
    1 mm within 2 hours → `exclude`. A burst at the end of a blockage is marked as released
    water.
- **`keep` rows** for readings that look odd but are real:
  - a day much warmer or colder than usual that still follows the neighbours closely
    (correlation above 0.9);
  - a day with clearly more rain than the neighbours;
  - humidity at 99–100% for 3 h or more during rain or when the network is also humid (fog).

## What the tests show, and what they do not

`tests/` builds small synthetic packs and runs the checker on them:
- a clean 5-station network (3 random seeds) gives no false alarms;
- planted faults are found, with sizes, dates and a location different from the real pack:
  pressure step, wind in knots, a wind factor that is not a unit (must be excluded, not
  corrected), stuck sensor, spike, saturated humidity, blocked and released gauge, sunshine
  bias, clock jumps both ways, duplicates, gaps, a wrong latitude;
- a degraded pack does not crash, and every skipped check is listed: missing columns, one
  station without rain, only 1 or 2 stations (no cross-station corrections are made).

These tests show that the rules work on the scenarios I designed. **They do not prove that
every unseen pack will be handled correctly.** A pack with different faults, much more noise,
or a different layout may need different thresholds.

## What I did not get to

- **Maintenance log not used.** Every decision comes from the data alone. Some onset times
  therefore differ from what the log suggests (e.g. the station 4 temperature bias is found
  from 21 Mar, while the log reports the problem earlier). Adding the log as context to the
  notes was left out.
- **Start dates of slow faults are approximate.** The temperature-bias start can move by days
  depending on which neighbours are used. The note reports this rather than hiding it.
- **GPS checksum failures** are counted in the console only. They are not written to
  `flags.csv`, because a bad GPS sentence does not make the weather readings wrong.
- **Not checked:**
  - wind direction against the neighbours (only stuck and limit checks);
  - slow sensor drift (only sudden or lasting steps are found);
  - humidity bias against the neighbours other than saturation;
  - consistency between channels (e.g. dew point vs temperature).
- **Thresholds were set by looking at this pack and the synthetic tests**, not tuned on other
  networks. They are named constants at the top of `single.py` and `cross.py`.
- **The checker needs at least 2 other stations** for any cross-station check. With fewer, those
  checks are skipped and listed, not guessed.

## Files

```
check.py              entry point: python check.py <pack>
checker/loader.py     read stations.csv, data CSVs, NMEA (checksums, fixes)
checker/clock.py      logger clock offsets from GPS
checker/structure.py  clock correction, gaps, duplicates, unreadable values
checker/gps_meta.py   station position and elevation vs GPS
checker/network.py    network references, sun position, clear-sky model
checker/single.py     single-station checks
checker/cross.py      cross-station checks and keep rows
checker/coverage.py   list of checks that could not run
checker/flags.py      flags.csv format
tests/                synthetic packs and unit tests
```
