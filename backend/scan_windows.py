import pandas as pd, numpy as np
from pathlib import Path
from services import station_cache

ROOT = Path(__file__).resolve().parent
st = pd.read_csv(ROOT.parent / "data" / "india" / "station_table.csv")
for c in ("station_id", "latitude", "longitude"):
    st[c] = pd.to_numeric(st[c], errors="coerce")
st = st.dropna(subset=["station_id", "latitude", "longitude"]).copy()

def dist_to_mumbai(la, lo):
    a = (np.sin(np.radians(la - 19.076) / 2) ** 2 +
         np.cos(np.radians(19.076)) * np.cos(np.radians(la)) * np.sin(np.radians(lo - 72.8777) / 2) ** 2)
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))

cutoff = pd.Timestamp.now(tz="UTC").floor("h")
hits = []
for sid in sorted(st.station_id.astype(int).unique()):
    win = station_cache.get_latest_complete_window(int(sid), cutoff, lookback_hours=72)
    if win["is_complete"]:
        r = st[st.station_id == sid].iloc[0]
        hits.append((int(sid), r.station_name, dist_to_mumbai(r.latitude, r.longitude), str(win["data_as_of"])))

print(f"complete 24h windows within 72h: {len(hits)} of {st.station_id.nunique()}")
for sid, name, d, asof in sorted(hits, key=lambda x: x[2]):
    print(f"  {sid} {name} as_of={asof} dist_to_Mumbai={d:.1f}km")