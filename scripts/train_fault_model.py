"""Train a local predictive maintenance fault classifier (Scikit-learn, zero API keys).

Generates a reproducible synthetic labeled industrial sensor dataset covering
5 rotating-equipment conditions, trains a RandomForestClassifier pipeline,
evaluates with stratified train/test split and 5-fold cross-validation, and
persists the model artifact + metrics JSON for OpsPilot AI.

Usage (from repo root):
    backend\\.venv\\Scripts\\python.exe scripts\\train_fault_model.py
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

REPO_ROOT = Path(__file__).resolve().parent.parent
DATASET_PATH = REPO_ROOT / "datasets" / "synthetic" / "industrial_fault_training.csv"
MODEL_DIR = REPO_ROOT / "backend" / "var" / "models"
MODEL_PATH = MODEL_DIR / "fault_classifier_v1.joblib"
METRICS_PATH = MODEL_DIR / "fault_classifier_v1_metrics.json"

FEATURE_COLUMNS = ["vibration_rms", "bearing_temp_c", "current_a"]
MODEL_VERSION = "fault_classifier_v1"


def generate_synthetic_dataset(seed: int = 42, samples_per_class: int = 400) -> pd.DataFrame:
    """Create reproducible labeled industrial sensor samples across 5 equipment states.

    NOTE: Synthetic data calibrated to typical M-102 induction motor operating ranges
    (vibration RMS in mm/s, bearing temperature in °C, phase current in A).
    Replace with verified plant failure history CSVs for production accuracy.
    """
    rng = np.random.default_rng(seed)
    rows: list[pd.DataFrame] = []

    def _sample(
        label: str,
        vib_mu: float,
        vib_sd: float,
        temp_mu: float,
        temp_sd: float,
        curr_mu: float,
        curr_sd: float,
    ) -> pd.DataFrame:
        vib = np.clip(rng.normal(vib_mu, vib_sd, samples_per_class), 0.3, 25.0)
        temp = np.clip(rng.normal(temp_mu, temp_sd, samples_per_class), 25.0, 140.0)
        curr = np.clip(rng.normal(curr_mu, curr_sd, samples_per_class), 5.0, 80.0)
        return pd.DataFrame(
            {
                "vibration_rms": np.round(vib, 4),
                "bearing_temp_c": np.round(temp, 4),
                "current_a": np.round(curr, 4),
                "fault_label": label,
            }
        )

    # Normal baseline operation
    rows.append(_sample("healthy", 2.15, 0.35, 56.5, 2.8, 24.2, 1.2))
    # Bearing wear: elevated vibration + rising bearing temperature, moderate current drift
    rows.append(_sample("bearing_wear", 5.8, 1.4, 77.0, 6.0, 26.8, 1.8))
    # Overheating: high bearing temperature, modest vibration, slightly higher current
    rows.append(_sample("overheating", 2.9, 0.6, 92.5, 6.5, 27.5, 2.0))
    # Misalignment / imbalance: strong vibration spike, mild temperature rise
    rows.append(_sample("misalignment", 7.4, 1.7, 63.5, 4.2, 25.6, 1.5))
    # Electrical overload: high current draw, secondary heat rise, modest vibration
    rows.append(_sample("electrical_overload", 3.1, 0.7, 74.0, 5.5, 36.5, 3.2))

    df = pd.concat(rows, ignore_index=True)
    # Shuffle deterministically
    return df.sample(frac=1.0, random_state=seed).reset_index(drop=True)


def train() -> dict[str, object]:
    print(f"[1/4] Generating synthetic training dataset ({DATASET_PATH})...")
    df = generate_synthetic_dataset(seed=42, samples_per_class=400)
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATASET_PATH, index=False)

    X = df[FEATURE_COLUMNS].to_numpy(dtype=float)
    y = df["fault_label"].to_numpy(dtype=str)
    classes = sorted(df["fault_label"].unique().tolist())

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    print("[2/4] Training StandardScaler + RandomForestClassifier pipeline...")
    pipeline = Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            (
                "clf",
                RandomForestClassifier(
                    n_estimators=200,
                    max_depth=10,
                    min_samples_leaf=2,
                    class_weight="balanced",
                    random_state=42,
                    n_jobs=-1,
                ),
            ),
        ]
    )
    pipeline.fit(X_train, y_train)

    print("[3/4] Evaluating holdout split and 5-fold cross-validation...")
    y_pred = pipeline.predict(X_test)
    acc = float(accuracy_score(y_test, y_pred))
    macro_f1 = float(f1_score(y_test, y_pred, average="macro"))
    report = classification_report(y_test, y_pred, output_dict=True)
    cm = confusion_matrix(y_test, y_pred, labels=classes).tolist()

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(pipeline, X, y, cv=cv, scoring="f1_macro", n_jobs=-1)

    rf: RandomForestClassifier = pipeline.named_steps["clf"]
    feature_importances = {
        col: round(float(imp), 4)
        for col, imp in zip(FEATURE_COLUMNS, rf.feature_importances_, strict=True)
    }

    trained_at = datetime.now(UTC).isoformat()
    metrics: dict[str, object] = {
        "model_version": MODEL_VERSION,
        "algorithm": "StandardScaler + RandomForestClassifier(n_estimators=200, max_depth=10)",
        "data_origin": "synthetic_training",
        "dataset_path": str(DATASET_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "total_samples": int(len(df)),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "feature_columns": FEATURE_COLUMNS,
        "classes": classes,
        "holdout_accuracy": round(acc, 4),
        "holdout_macro_f1": round(macro_f1, 4),
        "cv_5fold_macro_f1_mean": round(float(cv_scores.mean()), 4),
        "cv_5fold_macro_f1_std": round(float(cv_scores.std()), 4),
        "feature_importances": feature_importances,
        "confusion_matrix": {"labels": classes, "matrix": cm},
        "classification_report": report,
        "trained_at": trained_at,
        "disclaimer": (
            "Trained on reproducible synthetic sensor distributions calibrated to typical "
            "induction-motor baselines. Validate or retrain on labeled plant data before "
            "relying on predictions for safety-critical maintenance decisions."
        ),
    }

    print(f"[4/4] Saving model artifact to {MODEL_PATH}...")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    artifact = {
        "pipeline": pipeline,
        "model_version": MODEL_VERSION,
        "feature_columns": FEATURE_COLUMNS,
        "classes": classes,
        "data_origin": "synthetic_training",
        "trained_at": trained_at,
        "holdout_accuracy": metrics["holdout_accuracy"],
        "holdout_macro_f1": metrics["holdout_macro_f1"],
        "feature_importances": feature_importances,
        "feature_defaults": {
            col: round(float(df[col].median()), 4) for col in FEATURE_COLUMNS
        },
    }
    joblib.dump(artifact, MODEL_PATH)
    METRICS_PATH.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print(
        f"Done! Holdout Accuracy={acc:.4f}, Macro-F1={macro_f1:.4f}, "
        f"5-Fold CV F1={cv_scores.mean():.4f} +/- {cv_scores.std():.4f}"
    )
    print(f"Feature importances: {feature_importances}")
    return metrics


if __name__ == "__main__":
    train()
