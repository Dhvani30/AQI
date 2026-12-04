import pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from services import station_cache

ROOT = Path(__file__).resolve().parent
st = pd.read_csv(ROOT.parent / "data" / "india" / "station_table.csv")
for c in ("station_id", "latitude", "longitude"):
    st[c] = pd.to_numeric(st[c], errors="coerce")
st = st.dropna(subset=["station_id", "latitude", "longitude"])

import numpy as np
def hav(lat1, lon1, lat2, lon2):
    R = 6371.0
    la1, lo1, la2, lo2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((la2-la1)/2)**2 + np.cos(la1)*np.cos(la2)*np.sin((lo2-lo1)/2)**2
    return 2*R*np.arcsin(np.sqrt(a))

CITIES = {"Mumbai": (19.076, 72.8777), "Delhi": (28.6139, 77.2090), "Bengaluru": (12.9716, 77.5946)}
cutoff = pd.Timestamp.now(tz="UTC").floor("h")
print("cache_status:", station_cache.cache_status())
for city, (lat, lon) in CITIES.items():
    d = hav(lat, lon, st.latitude.to_numpy(), st.longitude.to_numpy())
    near = st.assign(distance_km=d).query("distance_km <= 50").nsmallest(3, "distance_km")
    print(f"\n== {city} == {len(near)} candidates")
    for row in near.itertuples():
        sid = int(row.station_id)
        win = station_cache.get_latest_complete_window(sid, cutoff, lookback_hours=72)
        meta = station_cache.get_refresh_meta(sid) or {}
        print(f"  {sid} {getattr(row, 'station_name', '')} d={row.distance_km:.1f}km "
              f"complete24={win['is_complete']} as_of={win['data_as_of']} "
              f"refresh={meta.get('status')} reason={meta.get('reason')} newest={meta.get('newest_hour')}")