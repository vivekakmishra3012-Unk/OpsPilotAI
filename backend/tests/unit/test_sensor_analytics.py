"""Unit & negative tests for deterministic Phase 5 sensor analytics (Pandas/SKLearn)."""

import uuid

import httpx
import pytest

from app.analytics.engine import (
    SensorValidationError,
    analyze_sensor_data,
    downsample_sensor_series,
    load_and_validate_sensor_csv,
)
from app.main import app


def _make_sample_csv(rows: int = 40, spike_at: int = 25) -> bytes:
    lines = ["timestamp,vibration_rms,bearing_temp_c"]
    for i in range(rows):
        day = 1 + (i // 24)
        hr = i % 24
        ts = f"2026-12-{day:02d}T{hr:02d}:00:00Z"
        vib = 2.1 + (0.05 * (i % 5))
        temp = 54.0 + (0.2 * (i % 4))
        if i == spike_at:
            vib = 14.8  # Clear severe spike
            temp = 96.5
        lines.append(f"{ts},{vib:.2f},{temp:.2f}")
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_csv_validation_rejects_bad_inputs() -> None:
    with pytest.raises(SensorValidationError, match="empty"):
        load_and_validate_sensor_csv(b"")

    with pytest.raises(SensorValidationError, match="Missing required timestamp"):
        load_and_validate_sensor_csv(b"vib,temp\n2.1,55\n")

    with pytest.raises(SensorValidationError, match="No valid numeric"):
        load_and_validate_sensor_csv(b"timestamp,notes\n2026-12-01T00:00:00Z,ok\n")


def test_composite_analytics_detects_spike_and_labels_heuristics() -> None:
    loaded = load_and_validate_sensor_csv(_make_sample_csv(rows=40, spike_at=25))
    assert loaded.sensor_cols == ["vibration_rms", "bearing_temp_c"]
    assert loaded.quality_report["valid_rows"] == 40

    result = analyze_sensor_data(loaded, method="composite")
    assert result["anomaly_count"] >= 1
    spike_hit = any(a["row_index"] == 25 for a in result["anomalies"])
    assert spike_hit is True
    # Must detect with multiple independent methods -> high/critical severity
    spike_row = next(a for a in result["anomalies"] if a["row_index"] == 25)
    assert len(spike_row["methods"]) >= 2
    assert spike_row["severity"] in {"high", "critical"}
    # Fault labels MUST transparently state heuristic origin
    assert any(f["category"] == "bearing_anomaly_indicator" for f in result["fault_predictions"])
    assert all(f["label_source"] == "heuristic" for f in result["fault_predictions"])

    pts = downsample_sensor_series(
        loaded,
        sensor="vibration_rms",
        anomaly_timestamps={spike_row["timestamp"]},
        max_points=20,
    )
    assert len(pts) <= 25


def test_trained_fault_model_runs_and_reports_metadata() -> None:
    from app.analytics.fault_model import get_trained_model_info, predict_faults_with_trained_model

    info = get_trained_model_info()
    assert info["available"] is True
    assert info["model_version"] == "fault_classifier_v1"
    assert info["data_origin"] == "synthetic_training"
    assert info["holdout_accuracy"] >= 0.85

    csv_bytes = (
        b"timestamp,vibration_rms,bearing_temp_c,current_a\n"
        b"2026-12-01T00:00:00Z,2.10,56.0,24.0\n"
        b"2026-12-01T01:00:00Z,2.15,56.4,24.2\n"
        b"2026-12-01T02:00:00Z,6.40,79.5,27.0\n"
        b"2026-12-01T03:00:00Z,6.80,81.0,27.2\n"
        b"2026-12-01T04:00:00Z,7.10,82.5,27.5\n"
    )
    loaded = load_and_validate_sensor_csv(csv_bytes)
    pred = predict_faults_with_trained_model(loaded.df)
    assert pred is not None
    assert pred["label_source"] == "trained_ml_model"
    assert pred["records_scored"] == 5
    assert pred["matched_features"] == ["vibration_rms", "bearing_temp_c", "current_a"]
    assert pred["imputed_features"] == []
    assert pred["dominant_prediction"] in info["classes"]
    assert abs(sum(pred["mean_probabilities"].values()) - 1.0) < 0.02

    result = analyze_sensor_data(loaded, method="composite")
    assert result["model_prediction"] is not None
    assert result["summary_stats"]["_trained_ml_model"]["model_version"] == "fault_classifier_v1"


def test_duplicate_timestamp_and_nan_quality_reporting() -> None:
    csv_bytes = (
        b"timestamp,pressure_bar\n"
        b"2026-12-01T00:00:00Z,4.2\n"
        b"2026-12-01T00:00:00Z,4.3\n"  # duplicate
        b"2026-12-01T01:00:00Z,\n"     # NaN
        b"2026-12-01T02:00:00Z,4.1\n"
    )
    loaded = load_and_validate_sensor_csv(csv_bytes)
    assert loaded.quality_report["duplicate_timestamps"] == 1
    assert loaded.quality_report["missing_ratio_by_sensor"]["pressure_bar"] > 0.3
    assert any("duplicate" in w.lower() for w in loaded.quality_report["warnings"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/sensors/datasets"),
        ("GET", f"/api/v1/sensors/datasets/{uuid.uuid4()}"),
        ("GET", f"/api/v1/sensors/datasets/{uuid.uuid4()}/results"),
        ("DELETE", f"/api/v1/sensors/datasets/{uuid.uuid4()}"),
    ],
)
async def test_sensor_routes_require_authentication(method: str, path: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.request(method, path)
    assert res.status_code == 401
