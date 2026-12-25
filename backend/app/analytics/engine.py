"""Deterministic industrial sensor data analytics engine (Pandas / NumPy / Scikit-learn).

No LLM arithmetic is ever used here. All anomaly scores, rolling statistics,
trend slopes, and fault indicators are computed reproducibly in Python.
"""

import io
import time
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from app.analytics.fault_model import predict_faults_with_trained_model

TIMESTAMP_CANDIDATES = ("timestamp", "time", "datetime", "date", "ts", "recorded_at")


class SensorValidationError(ValueError):
    """Raised when an uploaded CSV fails schema or data-quality checks."""


@dataclass(frozen=True)
class LoadedSensorData:
    df: pd.DataFrame
    timestamp_col: str
    sensor_cols: list[str]
    quality_report: dict[str, Any]
    time_range_start: Any
    time_range_end: Any


def load_and_validate_sensor_csv(raw_bytes: bytes) -> LoadedSensorData:
    """Validate, clean, deduplicate, and inspect quality of a sensor CSV file."""
    if not raw_bytes:
        raise SensorValidationError("Sensor CSV file is empty.")
    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise SensorValidationError(f"Could not parse CSV: {type(exc).__name__}") from exc

    if df.empty:
        raise SensorValidationError("Sensor CSV contains zero data rows.")

    original_rows = len(df)
    normalized_map = {col: str(col).strip().lower().replace(" ", "_") for col in df.columns}
    df = df.rename(columns=normalized_map)

    ts_col = next((c for c in TIMESTAMP_CANDIDATES if c in df.columns), None)
    if ts_col is None:
        raise SensorValidationError(
            "Missing required timestamp column. Expected one of: "
            + ", ".join(TIMESTAMP_CANDIDATES)
        )

    parsed_ts = pd.to_datetime(df[ts_col], errors="coerce", utc=True)
    invalid_ts_count = int(parsed_ts.isna().sum())
    df[ts_col] = parsed_ts
    df = df.dropna(subset=[ts_col])
    if df.empty:
        raise SensorValidationError("All timestamp values could not be parsed.")

    dup_count = int(df.duplicated(subset=[ts_col]).sum())
    df = (
        df.drop_duplicates(subset=[ts_col], keep="first")
        .sort_values(ts_col)
        .reset_index(drop=True)
    )

    candidate_cols = [c for c in df.columns if c != ts_col]
    sensor_cols: list[str] = []
    warnings: list[str] = []
    missing_by_col: dict[str, float] = {}

    if invalid_ts_count > 0:
        warnings.append(f"Dropped {invalid_ts_count} row(s) with unparseable timestamps.")
    if dup_count > 0:
        warnings.append(f"Removed {dup_count} duplicate timestamp row(s).")

    for col in candidate_cols:
        coerced = pd.to_numeric(df[col], errors="coerce")
        non_null = int(coerced.notna().sum())
        if non_null == 0:
            continue
        df[col] = coerced
        missing_ratio = round(float(coerced.isna().mean()), 4)
        missing_by_col[col] = missing_ratio
        if missing_ratio > 0.05:
            warnings.append(f"Column '{col}' has {missing_ratio * 100:.1f}% missing values.")
        if float(coerced.std(skipna=True) or 0.0) == 0.0:
            warnings.append(f"Column '{col}' is constant (zero variance).")
        sensor_cols.append(col)

    if not sensor_cols:
        raise SensorValidationError("No valid numeric sensor measurement columns found in CSV.")

    # Irregular sampling inspection
    if len(df) >= 3:
        deltas = df[ts_col].diff().dt.total_seconds().dropna()
        med_delta = float(deltas.median()) if not deltas.empty else 0.0
        if med_delta > 0 and float(deltas.max()) > med_delta * 3.0:
            warnings.append("Irregular sampling intervals detected (>3x median gap).")

    quality = {
        "original_rows": original_rows,
        "valid_rows": int(len(df)),
        "dropped_rows": original_rows - int(len(df)),
        "invalid_timestamps": invalid_ts_count,
        "duplicate_timestamps": dup_count,
        "missing_ratio_by_sensor": missing_by_col,
        "warnings": warnings,
    }
    return LoadedSensorData(
        df=df,
        timestamp_col=ts_col,
        sensor_cols=sensor_cols,
        quality_report=quality,
        time_range_start=df[ts_col].min().to_pydatetime(),
        time_range_end=df[ts_col].max().to_pydatetime(),
    )


def _compute_stats_and_trends(
    df: pd.DataFrame, sensor_cols: list[str]
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    stats: dict[str, dict[str, Any]] = {}
    observations: list[str] = []
    window = min(max(3, len(df) // 10), 20)

    for col in sensor_cols:
        s = df[col].dropna()
        if s.empty:
            continue
        vals = s.to_numpy(dtype=float)
        x = np.arange(len(vals), dtype=float)
        slope = float(np.polyfit(x, vals, 1)[0]) if len(vals) >= 3 else 0.0
        std = float(np.std(vals, ddof=1)) if len(vals) >= 2 else 0.0
        rel_slope = (slope * len(vals)) / std if std > 0 else 0.0
        direction = (
            "rising" if rel_slope > 0.75 else "falling" if rel_slope < -0.75 else "stable"
        )
        rolling_last = float(s.rolling(window=min(window, len(s))).mean().iloc[-1])

        stats[col] = {
            "count": int(len(vals)),
            "min": round(float(np.min(vals)), 4),
            "max": round(float(np.max(vals)), 4),
            "mean": round(float(np.mean(vals)), 4),
            "std": round(std, 4),
            "median": round(float(np.median(vals)), 4),
            "p95": round(float(np.percentile(vals, 95)), 4),
            "rolling_mean_latest": round(rolling_last, 4),
            "trend_slope_per_step": round(slope, 6),
            "trend_direction": direction,
        }
        if direction != "stable":
            observations.append(
                f"{col} shows a {direction} trend across {len(vals)} samples "
                f"(mean={stats[col]['mean']}, p95={stats[col]['p95']})."
            )
    return stats, observations


def _detect_zscore(
    df: pd.DataFrame, sensor_cols: list[str], threshold: float = 3.0
) -> dict[int, list[str]]:
    flagged: dict[int, list[str]] = {}
    for col in sensor_cols:
        mean = df[col].mean(skipna=True)
        std = df[col].std(skipna=True)
        if pd.isna(std) or std == 0:
            continue
        z = (df[col] - mean).abs() / std
        for idx in df.index[z >= threshold]:
            flagged.setdefault(int(idx), []).append(f"{col} (z={float(z.loc[idx]):.2f})")
    return flagged


def _detect_iqr(
    df: pd.DataFrame, sensor_cols: list[str], factor: float = 1.5
) -> dict[int, list[str]]:
    flagged: dict[int, list[str]] = {}
    for col in sensor_cols:
        q1 = df[col].quantile(0.25)
        q3 = df[col].quantile(0.75)
        iqr = q3 - q1
        if pd.isna(iqr) or iqr == 0:
            continue
        lo, hi = q1 - factor * iqr, q3 + factor * iqr
        mask = (df[col] < lo) | (df[col] > hi)
        for idx in df.index[mask.fillna(False)]:
            flagged.setdefault(int(idx), []).append(f"{col} (IQR outlier)")
    return flagged


def _detect_isolation_forest(
    df: pd.DataFrame, sensor_cols: list[str], contamination: float = 0.05
) -> dict[int, list[str]]:
    if len(df) < 12:
        return {}
    mat = df[sensor_cols].copy()
    mat = mat.fillna(mat.median()).fillna(0.0)
    clf = IsolationForest(
        contamination=min(max(contamination, 0.01), 0.25),
        random_state=42,
        n_estimators=100,
    )
    preds = clf.fit_predict(mat.to_numpy(dtype=float))
    scores = clf.decision_function(mat.to_numpy(dtype=float))
    flagged: dict[int, list[str]] = {}
    for idx, pred in enumerate(preds):
        if pred == -1:
            flagged[int(idx)] = [f"multivariate (score={float(scores[idx]):.3f})"]
    return flagged


def _classify_heuristic_faults(
    stats: dict[str, dict[str, Any]],
    anomalies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Transparent heuristic fault indicators (NOT verified failure labels)."""
    if not anomalies:
        return []
    sensors_hit = " ".join(a.get("reason", "").lower() for a in anomalies)
    findings: list[dict[str, Any]] = []

    def _add(category: str, clue: str) -> None:
        findings.append(
            {
                "category": category,
                "label_source": "heuristic",
                "confidence": "indicative",
                "evidence": clue,
            }
        )

    if any(k in sensors_hit for k in ("vib", "rms", "accel")):
        _add("excessive_vibration", "Anomalies detected in vibration-related sensor channel(s).")
    if any(k in sensors_hit for k in ("temp", "thermal", "heat")):
        _add("overheating", "Thermal spike or outlier detected in temperature channel(s).")
    if any(k in sensors_hit for k in ("press", "bar", "psi")):
        _add("abnormal_pressure", "Out-of-distribution reading in pressure channel(s).")
    if any(k in sensors_hit for k in ("curr", "amp", "volt")):
        _add(
            "electrical_irregularity",
            "Electrical anomaly detected in current/voltage channel(s).",
        )
    if "vib" in sensors_hit and "temp" in sensors_hit:
        _add(
            "bearing_anomaly_indicator",
            "Concurrent vibration and temperature anomalies may indicate bearing wear.",
        )
    if not findings and stats:
        _add("multivariate_anomaly", "General multivariate deviation flagged across sensors.")
    return findings


def analyze_sensor_data(
    loaded: LoadedSensorData,
    *,
    method: str = "composite",
    zscore_threshold: float = 3.0,
) -> dict[str, Any]:
    """Run deterministic anomaly detection, stats, trend extraction, and fault indicators."""
    t0 = time.perf_counter()
    df = loaded.df
    ts_col = loaded.timestamp_col
    cols = loaded.sensor_cols

    stats, trends = _compute_stats_and_trends(df, cols)

    hits_z = _detect_zscore(df, cols, zscore_threshold) if method in {"zscore", "composite"} else {}
    hits_iqr = _detect_iqr(df, cols) if method in {"iqr", "composite"} else {}
    hits_iso = (
        _detect_isolation_forest(df, cols) if method in {"isolation_forest", "composite"} else {}
    )

    all_indices = sorted(set(hits_z) | set(hits_iqr) | set(hits_iso))
    anomalies: list[dict[str, Any]] = []
    for idx in all_indices:
        reasons = hits_z.get(idx, []) + hits_iqr.get(idx, []) + hits_iso.get(idx, [])
        methods_hit = [
            m
            for m, d in (("zscore", hits_z), ("iqr", hits_iqr), ("isolation_forest", hits_iso))
            if idx in d
        ]
        # Composite severity scales with agreement across independent detectors
        severity = (
            "critical"
            if len(methods_hit) >= 3
            else "high"
            if len(methods_hit) == 2
            else "medium"
        )
        anomalies.append(
            {
                "row_index": idx,
                "timestamp": df.loc[idx, ts_col].isoformat(),
                "methods": methods_hit,
                "severity": severity,
                "reason": "; ".join(reasons),
                "values": {
                    c: (None if pd.isna(df.loc[idx, c]) else round(float(df.loc[idx, c]), 4))
                    for c in cols
                },
            }
        )

    faults = _classify_heuristic_faults(stats, anomalies)
    model_prediction = predict_faults_with_trained_model(df)
    if model_prediction is not None:
        stats["_trained_ml_model"] = model_prediction
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    return {
        "method": method,
        "records_analyzed": int(len(df)),
        "quality_report": loaded.quality_report,
        "summary_stats": stats,
        "anomalies": anomalies[:250],  # Bounded response payload
        "anomaly_count": len(anomalies),
        "fault_predictions": faults,
        "model_prediction": model_prediction,
        "trend_observations": trends,
        "is_experimental": False,
        "execution_ms": elapsed_ms,
    }


def downsample_sensor_series(
    loaded: LoadedSensorData,
    *,
    sensor: str,
    anomaly_timestamps: set[str],
    max_points: int = 500,
) -> list[dict[str, Any]]:
    """Return bounded time-series points with anomaly flags for Recharts rendering."""
    if sensor not in loaded.sensor_cols:
        raise SensorValidationError(f"Unknown sensor column '{sensor}'.")
    df = loaded.df
    step = max(1, len(df) // max_points)
    subset = df.iloc[::step]
    points: list[dict[str, Any]] = []
    for _, row in subset.iterrows():
        ts = row[loaded.timestamp_col].isoformat()
        val = row[sensor]
        points.append(
            {
                "timestamp": ts,
                "value": None if pd.isna(val) else round(float(val), 4),
                "is_anomaly": ts in anomaly_timestamps,
            }
        )
    return points
