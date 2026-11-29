# India OpenAQ dataset report

- Shape: 32 rows × 16 columns
- Date range (UTC): 2026-11-23 10:00:00+00:00 to 2026-11-24 18:00:00+00:00
- Stations with rows: 1
- Parquet file size: 0.01 MiB (`data\india\india_hourly.parquet`)
- Failed locations currently recorded: 0

## Stations per state or city

Grouping uses state when available, otherwise city/locality; OpenAQ location metadata may omit both.

| State/city | Stations |
|---|---:|
| Unknown | 1 |

## Rows per month

| Month UTC | Rows |
|---|---:|
| 2026-11 | 32 |

## PM2.5 reporting share per station

Percent is non-null PM2.5 hours divided by that station's stored hourly rows.

| Station ID | City | State | Rows | PM2.5 hours |
|---:|---|---|---:|---:|
| 6552226 | — | — | 32 | 100.0% |

## Stations under 1,000 rows

Count: 1. IDs and row counts: 6552226 (32).

## Failed locations

| Location ID | Name | Failure |
|---:|---|---|
| — | — | No failed locations recorded |

Hourly values are arithmetic means of available raw archive readings for that UTC hour and parameter. Per-parameter `<name>_count` columns in each location shard preserve contributing raw reading counts; aggregate parquet holds the requested modeling columns. No missing values were filled.
