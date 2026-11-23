You are a senior Python data scientist. Write complete, runnable code only.
Rules: use pandas, numpy, matplotlib, seaborn, scikit-learn. Use pathlib for paths. Add short comments. Do not invent column names. Do not use placeholder functions.
Project: AQI prediction system. Root folder: D:\Projects\AQI
Input file: data/raw/environmental_data.csv
Dataset columns and sample (real data):
df.dtypes:
timestamp           str
location            str
AQI             float64
humidity        float64
temperature     float64
traffic_info    float64
latitude        float64
longitude       float64
dtype: object

df.head():
                          timestamp     location  ...  latitude  longitude
0  2026-11-11 14:27:32.083272+00:00  19.07,72.87  ...     19.07      72.87
1  2026-11-11 14:27:55.729413+00:00  19.07,72.87  ...     19.07      72.87
2  2026-11-11 17:11:39.030342+00:00  19.07,72.87  ...     19.07      72.87
3  2026-11-11 17:13:27.094542+00:00  19.07,72.87  ...     19.07      72.87
4  2026-11-11 17:49:09.474586+00:00  19.07,72.87  ...     19.07      72.87

[5 rows x 8 columns]
Data covers: AQI, PM2.5, PM10, NO2, O3, CO, temperature, humidity, wind speed, traffic information, timestamps, and location coordinates.
