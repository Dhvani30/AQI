"""Add the US EPA 2024 PM2.5 AQI target; input and output are data/raw/openaq_hourly.csv, with aqi_pm25 added from pm25."""

from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "raw" / "openaq_hourly.csv"

# 2024 US EPA PM2.5 concentration (µg/m³) to AQI breakpoint table:
# concentration: 0.0–9.0 => AQI 0–50; 9.1–35.4 => 51–100;
# 35.5–55.4 => 101–150; 55.5–125.4 => 151–200;
# 125.5–225.4 => 201–300; 225.5–325.4 => 301–500.
# Formula: I = ((I_hi - I_lo) / (C_hi - C_lo)) * (C_p - C_lo) + I_lo.
# EPA concentration inputs are truncated to 0.1 µg/m³; AQI is rounded to integer.
BREAKPOINTS = (
    (0.0, 9.0, 0, 50),
    (9.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 125.4, 151, 200),
    (125.5, 225.4, 201, 300),
    (225.5, 325.4, 301, 500),
)


def pm25_to_aqi(value):
    if pd.isna(value) or value < 0:
        return np.nan
    concentration = np.floor(float(value) * 10.0) / 10.0
    for c_low, c_high, i_low, i_high in BREAKPOINTS:
        if c_low <= concentration <= c_high:
            index = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
            return int(np.floor(index + 0.5))
    if concentration > BREAKPOINTS[-1][1]:
        return 500
    return np.nan


def main() -> None:
    data = pd.read_csv(DATA_PATH)
    if "pm25" not in data.columns:
        raise SystemExit("Cannot calculate aqi_pm25: the OpenAQ dataset has no pm25 column.")
    data["aqi_pm25"] = pd.to_numeric(data["pm25"], errors="coerce").map(pm25_to_aqi)
    data.to_csv(DATA_PATH, index=False)
    print(f"Added aqi_pm25 to {DATA_PATH} without changing pm25.")


if __name__ == "__main__":
    main()
