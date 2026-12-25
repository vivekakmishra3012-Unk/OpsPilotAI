"""Loader and inference wrapper for the locally trained fault classification model."""

from __future__ import annotations

import json
import logging
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

logger = logging.getLogger("opspilot.fault_model")

_BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = _BACKEND_DIR / "var" / "models" / "fault_classifier_v1.joblib"
DEFAULT_METRICS_PATH = _BACKEND_DIR / "var" / "models" / "fault_classifier_v1_metrics.json"

# Column aliases so CSVs with slightly different header names still map cleanly
_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "vibration_rms": ("vibration_rms", "vibration", "vib_rms", "vib", "rms_vibration"),
    "bearing_temp_c": (
        "bearing_temp_c",
        "bearing_temp",
        "temperature_c",
        "temperature",
        "temp_c",
        "temp",
    ),
    "current_a": ("current_a", "phase_current_a", "current", "motor_current", "amps", "amp"),
}


@lru_cache(maxsize=1)
def _load_artifact_cached(path_str: str) -> dict[str, Any] | None:
    path = Path(path_str)
    if not path.is_file():
        return None
    try:
        artifact = joblib.load(path)
        if not isinstance(artifact, dict) or "pipeline" not in artifact:
            logger.warning("Invalid fault model artifact format at %s", path)
            return None
        return artifact
    except Exception as exc:
        logger.warning("Could not load trained fault model at %s: %s", path, exc)
        return None


def clear_model_cache() -> None:
    """Clear cached model artifact (useful after retraining or in tests)."""
    _load_artifact_cached.cache_clear()


def get_trained_model_info(
    model_path: Path = DEFAULT_MODEL_PATH,
    metrics_path: Path = DEFAULT_METRICS_PATH,
) -> dict[str, Any]:
    """Return metadata and evaluation metrics for the locally trained fault model."""
    artifact = _load_artifact_cached(str(model_path))
    if artifact is None:
        return {
            "available": False,
            "model_path": str(model_path),
            "message": (
                "No trained model artifact found. Run "
                "`python scripts/train_fault_model.py` to train locally."
            ),
        }

    metrics: dict[str, Any] = {}
    if metrics_path.is_file():
        try:
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        except Exception:
            metrics = {}

    return {
        "available": True,
        "model_version": artifact.get("model_version"),
        "data_origin": artifact.get("data_origin"),
        "feature_columns": artifact.get("feature_columns", []),
        "classes": artifact.get("classes", []),
        "holdout_accuracy": artifact.get("holdout_accuracy"),
        "holdout_macro_f1": artifact.get("holdout_macro_f1"),
        "cv_5fold_macro_f1_mean": metrics.get("cv_5fold_macro_f1_mean"),
        "feature_importances": artifact.get("feature_importances", {}),
        "trained_at": artifact.get("trained_at"),
        "disclaimer": metrics.get("disclaimer"),
    }


def _resolve_feature_matrix(
    df: pd.DataFrame,
    feature_columns: list[str],
    feature_defaults: dict[str, float],
) -> tuple[np.ndarray, list[str], list[str]] | None:
    matched: list[str] = []
    imputed: list[str] = []
    cols_data: list[np.ndarray] = []

    for feat in feature_columns:
        aliases = _COLUMN_ALIASES.get(feat, (feat,))
        found_col = next((c for c in aliases if c in df.columns), None)
        if found_col is not None:
            series = pd.to_numeric(df[found_col], errors="coerce")
            non_null = series.dropna()
            fill_val = (
                float(non_null.median())
                if not non_null.empty
                else feature_defaults.get(feat, 0.0)
            )
            cols_data.append(series.fillna(fill_val).to_numpy(dtype=float))
            matched.append(feat)
        else:
            fill_val = float(feature_defaults.get(feat, 0.0))
            cols_data.append(np.full(len(df), fill_val, dtype=float))
            imputed.append(feat)

    # Require at least 2 real sensor features before running model inference
    if len(matched) < 2:
        return None
    return np.column_stack(cols_data), matched, imputed


def predict_faults_with_trained_model(
    df: pd.DataFrame,
    model_path: Path = DEFAULT_MODEL_PATH,
) -> dict[str, Any] | None:
    """Run the locally trained RandomForest fault classifier over a sensor DataFrame."""
    artifact = _load_artifact_cached(str(model_path))
    if artifact is None or df.empty:
        return None

    feature_columns: list[str] = list(artifact.get("feature_columns", []))
    feature_defaults: dict[str, float] = dict(artifact.get("feature_defaults", {}))
    resolved = _resolve_feature_matrix(df, feature_columns, feature_defaults)
    if resolved is None:
        return None

    matrix, matched_cols, imputed_cols = resolved
    pipeline = artifact["pipeline"]
    preds = pipeline.predict(matrix)
    probs = pipeline.predict_proba(matrix)
    classes = [str(c) for c in pipeline.classes_]

    counts = Counter(str(p) for p in preds)
    total = len(preds)
    mean_probs = {
        cls: round(float(probs[:, i].mean()), 4) for i, cls in enumerate(classes)
    }

    # Latest 5 readings give immediate operational snapshot; dominant class summarizes dataset
    dominant_class, dominant_count = counts.most_common(1)[0]
    recent_preds = [str(p) for p in preds[-min(5, total) :]]
    non_healthy_rows = int(sum(cnt for label, cnt in counts.items() if label != "healthy"))

    return {
        "model_version": str(artifact.get("model_version", "unknown")),
        "label_source": "trained_ml_model",
        "data_origin": str(artifact.get("data_origin", "synthetic_training")),
        "matched_features": matched_cols,
        "imputed_features": imputed_cols,
        "records_scored": total,
        "dominant_prediction": dominant_class,
        "dominant_share": round(dominant_count / total, 4),
        "non_healthy_count": non_healthy_rows,
        "class_counts": dict(counts),
        "mean_probabilities": mean_probs,
        "recent_predictions": recent_preds,
    }
