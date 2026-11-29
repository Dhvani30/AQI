"""Analyze cleaned training/live CSVs; outputs are EDA PNG plots under ml/outputs/plots/ and computed findings in docs/eda_findings.md."""
from __future__ import annotations

import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)


ROOT = Path(__file__).resolve().parents[1]
TRAIN_PATH = ROOT / "data" / "processed" / "train_clean.csv"
LIVE_PATH = ROOT / "data" / "processed" / "live_clean.csv"
PLOT_DIR = ROOT / "ml" / "outputs" / "plots"
FINDINGS_PATH = ROOT / "docs" / "eda_findings.md"
POLLUTANTS = ["pm25", "pm10", "no2", "o3", "co"]
WEATHER = ["temperature", "humidity", "wind_speed"]


def progress(message: str) -> None:
    print(f"[03_eda] {message}", flush=True)


def save_plot(filename: str) -> None:
    path = PLOT_DIR / filename
    plt.tight_layout()
    plt.savefig(path, dpi=150, bbox_inches="tight")
    plt.close()
    progress(f"Saved {path.relative_to(ROOT)}")


def load_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    if not TRAIN_PATH.exists() or not LIVE_PATH.exists():
        raise FileNotFoundError("Run ml/02_clean_data.py first; expected both cleaned CSV files.")
    train = pd.read_csv(TRAIN_PATH)
    live = pd.read_csv(LIVE_PATH)
    required_train = {"timestamp", "station_id", "latitude", "longitude", "aqi_pm25", *POLLUTANTS}
    required_live = {"timestamp", "location", "aqi"}
    if not required_train.issubset(train.columns) or not required_live.issubset(live.columns):
        raise ValueError(f"Cleaned schema mismatch. Training missing {sorted(required_train-set(train.columns))}; live missing {sorted(required_live-set(live.columns))}")
    train["timestamp"] = pd.to_datetime(train["timestamp"], errors="coerce", utc=True)
    live["timestamp"] = pd.to_datetime(live["timestamp"], errors="coerce", utc=True)
    train = train.dropna(subset=["timestamp"]).copy()
    live = live.dropna(subset=["timestamp"]).copy()
    return train, live


def mean_corr(left: pd.Series, right: pd.Series) -> tuple[float, int]:
    pair = pd.concat([left, right], axis=1).replace([np.inf, -np.inf], np.nan).dropna()
    if len(pair) < 2 or pair.iloc[:, 0].nunique() < 2 or pair.iloc[:, 1].nunique() < 2:
        return float("nan"), len(pair)
    return float(pair.iloc[:, 0].corr(pair.iloc[:, 1])), len(pair)


def fmt(value: float, digits: int = 2) -> str:
    return "not estimable" if not np.isfinite(value) else f"{value:.{digits}f}"


def main() -> None:
    progress("Loading cleaned training and live datasets")
    train, live = load_data()
    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    FINDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    train["hour"] = train["timestamp"].dt.hour
    train["day_of_week"] = train["timestamp"].dt.day_of_week
    train["month"] = train["timestamp"].dt.strftime("%Y-%m")
    train["date"] = train["timestamp"].dt.floor("D")
    train["aqi_plot"] = pd.to_numeric(train["aqi_pm25"], errors="coerce")
    live["hour"] = live["timestamp"].dt.hour

    progress("Creating AQI time series and temporal summary plots")
    overall = train.groupby("timestamp", as_index=False)["aqi_plot"].mean().dropna()
    plt.figure(figsize=(12, 5)); plt.plot(overall["timestamp"], overall["aqi_plot"], linewidth=0.8)
    plt.title("Mean training AQI over time (across reporting stations)"); plt.xlabel("Timestamp (UTC)"); plt.ylabel("Mean PM2.5 AQI")
    save_plot("aqi_over_time_overall.png")

    top_stations = train.groupby("station_id")["aqi_plot"].mean().sort_values(ascending=False).head(5).index
    plt.figure(figsize=(12, 6))
    for station in top_stations:
        series = train.loc[train["station_id"] == station].groupby("timestamp")["aqi_plot"].mean().dropna()
        plt.plot(series.index, series.values, linewidth=0.9, label=str(station))
    plt.title("AQI over time: five highest-mean stations"); plt.xlabel("Timestamp (UTC)"); plt.ylabel("PM2.5 AQI"); plt.legend(title="Station ID")
    save_plot("aqi_over_time_top5_stations.png")

    temporal_specs = [("hour", list(range(24)), "Hour of day (UTC)", "average_aqi_by_hour.png"), ("day_of_week", list(range(7)), "Day of week (Mon=0, UTC)", "average_aqi_by_day_of_week.png")]
    for column, order, xlabel, filename in temporal_specs:
        means = train.groupby(column)["aqi_plot"].mean().reindex(order)
        plt.figure(figsize=(9, 4)); plt.plot(order, means.values, marker="o")
        plt.title(f"Average AQI by {xlabel.lower()}"); plt.xlabel(xlabel); plt.ylabel("Mean PM2.5 AQI")
        if column == "day_of_week": plt.xticks(order, ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        save_plot(filename)
    month_means = train.groupby("month")["aqi_plot"].mean().sort_index()
    plt.figure(figsize=(9, 4)); plt.plot(month_means.index, month_means.values, marker="o")
    plt.title("Average AQI by month"); plt.xlabel("Month (UTC)"); plt.ylabel("Mean PM2.5 AQI"); plt.xticks(rotation=35)
    save_plot("average_aqi_by_month.png")

    progress("Creating station, pollutant distribution, and weather plots")
    station_means = train.groupby("station_id")["aqi_plot"].mean().dropna().sort_values()
    plt.figure(figsize=(12, 7)); plt.barh(station_means.index.astype(str), station_means.values)
    plt.title("Average AQI per station"); plt.xlabel("Mean PM2.5 AQI"); plt.ylabel("Station ID")
    save_plot("average_aqi_per_station.png")

    station_geo = train.groupby("station_id", as_index=False).agg(latitude=("latitude", "mean"), longitude=("longitude", "mean"), mean_aqi=("aqi_plot", "mean"))
    station_geo = station_geo.dropna(subset=["latitude", "longitude", "mean_aqi"])
    plt.figure(figsize=(8, 7)); points = plt.scatter(station_geo["longitude"], station_geo["latitude"], c=station_geo["mean_aqi"], cmap="inferno", s=90, edgecolors="black")
    for row in station_geo.itertuples(): plt.annotate(str(row.station_id), (row.longitude, row.latitude), xytext=(4, 4), textcoords="offset points", fontsize=7)
    plt.colorbar(points, label="Mean PM2.5 AQI"); plt.title("Station locations colored by mean AQI"); plt.xlabel("Longitude"); plt.ylabel("Latitude")
    save_plot("station_map_style_mean_aqi.png")

    for column in [*POLLUTANTS, "aqi_pm25"]:
        values = pd.to_numeric(train[column], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        plt.figure(figsize=(8, 5)); plt.hist(values, bins=50, color="#2878B5", alpha=0.85)
        plt.title(f"Distribution of {column}"); plt.xlabel("AQI" if column == "aqi_pm25" else f"{column} (source units)"); plt.ylabel("Rows")
        save_plot(f"histogram_{column}.png")

    available_weather = [column for column in WEATHER if column in train.columns]
    corr_columns = ["aqi_pm25", *[c for c in POLLUTANTS if c in train.columns], *available_weather]
    correlation = train[corr_columns].apply(pd.to_numeric, errors="coerce").corr()
    fig, ax = plt.subplots(figsize=(max(8, len(corr_columns) * 0.8), max(6, len(corr_columns) * 0.65)))
    image = ax.imshow(correlation, cmap="coolwarm", vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(corr_columns)), corr_columns, rotation=45, ha="right"); ax.set_yticks(range(len(corr_columns)), corr_columns)
    for i in range(len(corr_columns)):
        for j in range(len(corr_columns)):
            value = correlation.iloc[i, j]
            ax.text(j, i, "" if pd.isna(value) else f"{value:.2f}", ha="center", va="center", fontsize=7)
    fig.colorbar(image, ax=ax, label="Pearson correlation"); ax.set_title("Pairwise correlation (available cases)")
    save_plot("correlation_heatmap.png")

    for column in available_weather:
        pair = train[[column, "aqi_plot"]].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        plt.figure(figsize=(7, 5)); plt.scatter(pair[column], pair["aqi_plot"], s=9, alpha=0.22)
        plt.title(f"PM2.5 AQI vs {column}"); plt.xlabel(f"{column} (source units)"); plt.ylabel("PM2.5 AQI")
        save_plot(f"aqi_vs_{column}.png")

    for column in POLLUTANTS:
        values = pd.to_numeric(train[column], errors="coerce").replace([np.inf, -np.inf], np.nan).dropna()
        plt.figure(figsize=(7, 5)); plt.boxplot(values, showfliers=True)
        plt.title(f"{column} outlier distribution"); plt.ylabel(f"{column} (source units)"); plt.xticks([1], [column])
        save_plot(f"boxplot_{column}.png")

    progress("Creating live data plots")
    live_aqi = pd.to_numeric(live["aqi"], errors="coerce")
    live_series = live.assign(_aqi=live_aqi).dropna(subset=["_aqi"]).sort_values("timestamp")
    plt.figure(figsize=(10, 4)); plt.plot(live_series["timestamp"], live_series["_aqi"], marker="o", linewidth=1)
    plt.title("Live application AQI over time"); plt.xlabel("Timestamp (UTC)"); plt.ylabel("Live AQI"); plt.xticks(rotation=30)
    save_plot("live_aqi_over_time.png")

    training_hourly = train.groupby("hour")["aqi_plot"].apply(lambda values: values.dropna().to_numpy())
    live_hourly = live_series.groupby(live_series["timestamp"].dt.hour)["_aqi"].apply(lambda values: values.dropna().to_numpy())
    hours = sorted(set(training_hourly.index) & set(live_hourly.index))
    box_data, box_labels = [], []
    for hour in hours:
        training_values = training_hourly.get(hour, np.array([])); live_values = live_hourly.get(hour, np.array([]))
        if len(training_values): box_data.append(training_values); box_labels.append(f"{hour:02d}:00\ntrain (n={len(training_values)})")
        if len(live_values): box_data.append(live_values); box_labels.append(f"{hour:02d}:00\nlive (n={len(live_values)})")
    plt.figure(figsize=(max(9, len(box_data) * 0.65), 5))
    if box_data: plt.boxplot(box_data, tick_labels=box_labels, showfliers=True)
    else: plt.text(0.5, 0.5, "No shared hours with AQI measurements", ha="center", va="center", transform=plt.gca().transAxes)
    plt.title("Live and training AQI distributions within shared UTC hours"); plt.ylabel("AQI"); plt.xticks(rotation=45, ha="right")
    save_plot("live_vs_training_aqi_same_hours.png")

    progress("Computing findings from observed values")
    hourly_mean = train.groupby("hour")["aqi_plot"].mean().dropna()
    peak_hour = int(hourly_mean.idxmax()) if not hourly_mean.empty else None
    station_summary = train.groupby("station_id")["aqi_plot"].agg(["mean", "count"]).dropna(subset=["mean"])
    most_id, most_row = station_summary["mean"].idxmax(), station_summary.loc[station_summary["mean"].idxmax()]
    least_id, least_row = station_summary["mean"].idxmin(), station_summary.loc[station_summary["mean"].idxmin()]

    corr_pairs = []
    for column in [*POLLUTANTS, *available_weather]:
        if column in train:
            corr, n = mean_corr(train["aqi_plot"], pd.to_numeric(train[column], errors="coerce"))
            if np.isfinite(corr): corr_pairs.append((column, corr, n))
    strongest = sorted(corr_pairs, key=lambda item: abs(item[1]), reverse=True)
    humidity_corr = next((item for item in corr_pairs if item[0] == "humidity"), None)
    wind_corr = next((item for item in corr_pairs if item[0] == "wind_speed"), None)
    monthly_counts = train.groupby("month")["aqi_plot"].count().sort_index()
    month_values = month_means.dropna()
    if len(month_values) >= 2:
        month_high, month_low = month_values.idxmax(), month_values.idxmin()
        month_trend = f"Monthly means range from {month_values[month_low]:.1f} in {month_low} to {month_values[month_high]:.1f} in {month_high}; this is a descriptive comparison across the observed months, not a long-term seasonal estimate."
    else:
        month_trend = "Fewer than two months have usable AQI, so a monthly trend cannot be compared."
    strongest_text = "; ".join(f"{name}: r={value:.3f} (n={n})" for name, value, n in strongest[:3]) or "No pollutant/weather pair had enough variable paired values for correlation."
    findings = [
        f"Training contains {len(train):,} rows and {train['station_id'].nunique()} stations; {train['aqi_plot'].notna().sum():,} rows have usable PM2.5 AQI.",
        f"The strongest absolute pairwise Pearson correlations with PM2.5 AQI are {strongest_text}. These are associations in available paired rows.",
        f"The highest average AQI hour is {peak_hour:02d}:00 UTC (mean {hourly_mean.loc[peak_hour]:.1f}) across {int(train.loc[train['hour'] == peak_hour, 'aqi_plot'].count()):,} available readings." if peak_hour is not None else "No hour has usable AQI values.",
        f"Highest mean AQI station: {most_id} (mean {most_row['mean']:.1f}, n={int(most_row['count']):,}); lowest: {least_id} (mean {least_row['mean']:.1f}, n={int(least_row['count']):,}).",
        month_trend + " Monthly usable AQI counts: " + ", ".join(f"{month} n={int(count)}" for month, count in monthly_counts.items()) + ".",
        f"AQI and wind_speed correlation: {('r=' + f'{wind_corr[1]:.3f}' + f' (n={wind_corr[2]})') if wind_corr else 'not estimable'}; AQI and humidity correlation: {('r=' + f'{humidity_corr[1]:.3f}' + f' (n={humidity_corr[2]})') if humidity_corr else 'not estimable'}. Correlations do not establish weather effects or causation.",
        f"The live set has {len(live):,} rows and {live['location'].nunique() if 'location' in live else live['latitude'].nunique()} distinct locations/coordinate records, with {live_aqi.notna().sum()} usable AQI readings; comparisons are descriptive because the live set is small.",
        "Traffic is excluded from training analysis because the OpenAQ training source has no traffic field; live traffic values are not used to infer a training relationship.",
    ]
    text = ["# EDA findings", "", "Computed from data/processed/train_clean.csv and data/processed/live_clean.csv. AQI in training plots/findings is aqi_pm25; live AQI is the app's aqi field. Timestamps are interpreted in UTC.", "", *[f"{i}. {finding}" for i, finding in enumerate(findings, 1)], "", "## Known limitation", "", "The chronological test window (2026-10-28 through 2026-11-18) is post-monsoon and has much higher AQI than the training period, so test metrics reflect a distribution shift. Measured split means are documented in docs/ml_preprocessing.md.", "", "## Plot files", "", "All plots are saved as PNG under ml/outputs/plots/.", ""]
    FINDINGS_PATH.write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))
    progress(f"Saved {FINDINGS_PATH.relative_to(ROOT)}")
    progress(f"Created {len(list(PLOT_DIR.glob('*.png')))} PNG plots in {PLOT_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
