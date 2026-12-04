import pathlib
import pandas as pd
import pyarrow.parquet as pq

p = pathlib.Path("data/india/india_hourly.parquet")
pf = pq.ParquetFile(p)
shards = sorted(pathlib.Path("data/india/shards").glob("loc_*.parquet"))
shard_rows = 0
shard_stations = 0
for shard in shards:
    count = pq.ParquetFile(shard).metadata.num_rows
    shard_rows += count
    shard_stations += int(count > 0)
names = pf.schema_arrow.names
print("columns:", names)
want = [c for c in ["timestamp", "station_id", "station_name", "city", "state",
                    "latitude", "longitude", "pm25", "pm10", "no2", "o3", "co",
                    "temperature", "humidity", "wind_speed", "aqi_pm25"] if c in names]

rows = 0
tmin = tmax = None
st_rows, st_pm, month_rows, miss = {}, {}, {}, {c: 0 for c in want}
meta = {}

for b in pf.iter_batches(batch_size=500_000, columns=want):
    df = b.to_pandas()
    rows += len(df)
    ts = pd.to_datetime(df["timestamp"], utc=True)
    tmin = ts.min() if tmin is None else min(tmin, ts.min())
    tmax = ts.max() if tmax is None else max(tmax, ts.max())
    for c in want:
        miss[c] += int(df[c].isna().sum())
    g = df.groupby("station_id")
    for sid, n in g.size().items():
        st_rows[sid] = st_rows.get(sid, 0) + int(n)
    for sid, n in g["pm25"].count().items():
        st_pm[sid] = st_pm.get(sid, 0) + int(n)
    for m, n in ts.dt.strftime("%Y-%m").value_counts().items():
        month_rows[m] = month_rows.get(m, 0) + int(n)
    first = df.drop_duplicates("station_id")
    for _, r in first.iterrows():
        meta.setdefault(r["station_id"], {k: r.get(k) for k in
                        ["station_name", "city", "state", "latitude", "longitude"]})
    del df, ts

low = {s: n for s, n in st_rows.items() if n < 1000}
out = ["# India dataset report (current aggregate snapshot)", "",
       "- Source: `data/india/india_hourly.parquet`; rebuild and reconcile shard counts before treating this as the complete archive.",
       "- Pollutant units are not retained, so raw pollutant columns are not yet safe as cross-sensor model inputs.",
       f"- Rows: {rows:,}", f"- Date range (UTC): {tmin} to {tmax}",
       f"- Stations: {len(st_rows)}", f"- File size: {p.stat().st_size/1e6:.1f} MB",
       f"- Stations under 1000 rows: {len(low)}", "", "## Missing values per column"]
out += [f"- {c}: {miss[c]:,} ({100*miss[c]/rows:.1f}%)" for c in want]
out += ["", "## Rows per month"] + [f"- {m}: {n:,}" for m, n in sorted(month_rows.items())]
out += ["", "## Shard reconciliation",
        f"- Location shards: {len(shards):,}",
        f"- Rows across non-empty shards: {shard_rows:,}",
        f"- Non-empty station shards: {shard_stations:,}",
        f"- Current aggregate difference: {rows - shard_rows:+,} rows and {len(st_rows) - shard_stations:+,} stations."]
if rows != shard_rows or len(st_rows) != shard_stations:
    out += ["- **Mismatch:** the aggregate does not match the available shards. Rebuild to a separate destination, verify it, then regenerate cleaning/window/model artifacts before promotion."]
grp = {}
for sid, m in meta.items():
    key = next(
        (str(value).strip() for value in (m.get("state"), m.get("city"))
         if pd.notna(value) and str(value).strip()),
        "Unknown",
    )
    grp[key] = grp.get(key, 0) + 1
out += ["", "## Stations per state/city"] + [f"- {k}: {v}" for k, v in sorted(grp.items(), key=lambda x: -x[1])[:40]]
out += ["", "## PM2.5 coverage (stations with lowest share, 15 shown)"]
share = sorted(((st_pm.get(s, 0) / n, s, n) for s, n in st_rows.items()))[:15]
out += [f"- {s} ({meta.get(s, {}).get('station_name')}): {100*sh:.0f}% of {n:,} rows" for sh, s, n in share]
pathlib.Path("data/india/india_report_full.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))