# Decisions — Spring Weather Network QC

## 01. The Visit
**Target station:** Station Number 04 - Foothills Community Garden

- This station has a temperature sensor problem. The sensors readings have been increased by 2 to 4°C than that of other stations.
- They should first inspect the thermometer’s radiation shield, ventilation, and mounting.
- They should also the inspect the recently cleared rain gauge to verify if it is draining properly.

**Why this station over the second best?**

- The second best station to check was **Station Number 03 - Valley Library**.
- This station had a problem of temperature sensor recording directly at the lower and upper limits of the sensor i.e. -40°C to 85°C. Also it recorded a same value for 481 readings.
- These state that there might be a temperature connection issue might be there instead of a immediate problem to fix (can't say surely without a hard evidence).
- The Station Number 04 had a problem of temperature gradually increase over a time period and this tells us of a much bigger problem to address than loose connection issues.


## 02. Least Certain Call
- The call (S07, wind_kmh, multiply by 3.60): This is my riskiest decision because I am rewriting 16 days of numbers based on a guess from nearby stations instead of hard proof like GPS fixes.
- Evidence for & against: The drop starts right after the 26 March sensor swap and matches the m/s to km/h conversion (0.272× vs 0.278×), but without hardware docs, noisy wind speeds could easily hide a different sensor scaling bug (0.25×)—making exclude safer.
- What settles it: A quick check of the logger's unit setting or a photo of the new sensor's label from the S07 volunteer confirming if it outputs m/s or km/h.


## 03. Where the AI Was Wrong
**First**
- Because of the shape (rows x columns) check the S08 was supposed to have only 70 missing rows.
- But after tests 214 rows were missing and 144 were duplicated rows.

**Second**
- Initially the AI looked for 100% humidity readings instead of 101-105% in S05, causing the faulty sensor to appear less problematic.


## 04. Next year
**1. What to change?**
- At 500 stations comparing all the stations middle value to a single station will give us inaccurate results.
- With 500 stations across different regions, hills, coast, and cities, we would compare the nearest 5-10 stations at similar height rather than a large number.
- With this the regions accurate results will be recorded.

**2. What to drop?**
- We should drop the "keep" flag.
- We are using keep flags for entries like warm/cold days, heavy local rain, etc., adds entries to the results file.
- Across 500 stations, this creates a lot of useless rows that hide broken sensors.
- Only output the actual problems.

**3. What to refuse to automate?**
- We should avoid adding math fixes to adjust the sensor's faulty readings. A human should confirm about the sensor changes.


## 05. By Hand
- By looking at the columns, we identify two columns which can be used to tell what time the sun was at highest.
> temp_c and ghi_wm2 columns.
- However, temperature can remain high even if the sun is not at the highest due to other factors.
- So we use the ghi_wm2 column, which tells how much of the downward sunlight is hitting the flat surface.
- **Result:** 
    - **Row:** 2854
    - **GHI:** 830 W/m²
    - **UTC:** 19:40 on 20 March 2025
- Knowing that the sun is at its strongest at 19:40 this allows us verify that around this time only the sun's light should be the highest, if it appears around more further hours then it should be flagged.