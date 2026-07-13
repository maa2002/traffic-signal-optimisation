"""Training entry point for tupletrouble-traffic models.

Orchestrates data loading, feature engineering, XGBoost model training,
and ClearML experiment logging.  Invoked via ``make train`` or
``python -m src.training.train``.

Sprint 1 implementation.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from loguru import logger

from src.data.feature_engineering import engineer_features
from src.data.pems_loader import find_latest_d7_parquet, load_d7_parquet, load_real_pems
from src.models.xgboost_model import XGBoostTrafficModel
from src.utils.config import (
    CLEARML_PROJECT,
    CLEARML_TASK_XGBOOST,
    CLEARML_TASK_XGBOOST_REAL,
    DATA_RAW_DIR,
    MODELS_DIR,
    TARGET_COLUMN,
    TEST_SIZE,
)


def load_data(
    data_dir: Path = DATA_RAW_DIR,
    station_idx: int = 0,
    station_id: int | None = None,
) -> pd.DataFrame:
    """Load PeMS traffic data, preferring authenticated D7 > PEMS04 > CSV.

    Lookup priority:

    1. Newest ``pems_d7_station_5min_*.parquet`` in ``data_dir`` —
       authenticated Caltrans District 7 data produced by
       :mod:`scripts.download_pems_d7`.
    2. ``PEMS04.npz`` — public benchmark mirror (Bay Area, D4).
    3. Most recent CSV — Sprint 1 synthetic sample.

    Args:
        data_dir: Directory containing raw PeMS files.
        station_idx: Station index into the PEMS04 tensor (path 2 only).
        station_id: Explicit D7 station id to filter to (path 1 only).

    Returns:
        DataFrame with a DatetimeIndex and columns ``speed, flow,
        occupancy`` sorted chronologically.

    Raises:
        FileNotFoundError: If none of the three sources is present.
    """
    d7_path = find_latest_d7_parquet(data_dir)
    if d7_path is not None:
        logger.info("Using authenticated PeMS D7 data ({})", d7_path)
        df = load_d7_parquet(d7_path, station_id=station_id)
        df = df.drop(columns=["station_id"])
        logger.info("Loaded {} rows x {} cols", *df.shape)
        return df

    pems_path = data_dir / "PEMS04.npz"
    if pems_path.exists():
        logger.info("Using PEMS04 benchmark data ({})", pems_path)
        df = load_real_pems(station_idx=station_idx, path=pems_path)
        df = df.drop(columns=["station_id"])
        logger.info("Loaded {} rows x {} cols (station_idx={})", *df.shape, station_idx)
        return df

    csvs = sorted(data_dir.glob("*.csv"))
    if not csvs:
        raise FileNotFoundError(
            f"No PeMS data found in {data_dir}. "
            "Run scripts/download_pems_d7.py or place PEMS04.npz there."
        )
    path = csvs[-1]
    logger.info("Loading synthetic data from {}", path)
    df = pd.read_csv(path, parse_dates=["timestamp"])
    df = df.set_index("timestamp").sort_index()
    if "station_id" in df.columns:
        df = df.drop(columns=["station_id"])
    logger.info("Loaded {} rows x {} cols", *df.shape)
    return df


def time_split(
    df: pd.DataFrame,
    test_size: float = TEST_SIZE,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split a time-series DataFrame into train and test sets.

    The split is purely chronological — no shuffling — to prevent
    data leakage from future observations into the training window.

    Args:
        df: Feature-engineered DataFrame with a DatetimeIndex.
        test_size: Fraction of rows reserved for the test set.

    Returns:
        Tuple of ``(df_train, df_test)``.
    """
    split_idx = int(len(df) * (1 - test_size))
    df_train, df_test = df.iloc[:split_idx], df.iloc[split_idx:]
    logger.info(
        "Train/test split (shuffle=False) — train: {} rows, test: {} rows",
        len(df_train),
        len(df_test),
    )
    return df_train, df_test


def _log_feature_importance_plot(
    importance: dict[str, float],
    task: object,  # clearml.Task
    top_n: int = 20,
) -> None:
    """Create and log a feature importance bar chart to ClearML.

    Args:
        importance: Dict mapping feature name → importance score.
        task: Active ClearML ``Task`` instance.
        top_n: Number of top features to display.
    """
    names = list(importance.keys())[:top_n]
    scores = list(importance.values())[:top_n]

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(names[::-1], scores[::-1])
    ax.set_xlabel("Gain")
    ax.set_title(f"XGBoost Feature Importance (top {top_n})")
    plt.tight_layout()

    task.get_logger().report_matplotlib_figure(
        title="Feature Importance",
        series="XGBoost",
        figure=fig,
        iteration=0,
    )
    plt.close(fig)


def main() -> None:
    """Run the full XGBoost training pipeline."""
    # ── Data ─────────────────────────────────────────────────────────────
    try:
        raw_df = load_data()
    except FileNotFoundError as exc:
        logger.error("{}", exc)
        sys.exit(1)

    # Real D7 data triggers the real-data experiment name so the LSTM
    # comparison chart can find this run; anything else keeps the
    # Sprint 1 baseline label.
    using_real_d7 = find_latest_d7_parquet(DATA_RAW_DIR) is not None
    task_name = CLEARML_TASK_XGBOOST_REAL if using_real_d7 else CLEARML_TASK_XGBOOST

    featured_df = engineer_features(raw_df)

    feature_cols = [c for c in featured_df.columns if c != TARGET_COLUMN]

    df_train, df_test = time_split(featured_df)
    x_train = df_train[feature_cols]
    y_train = df_train[TARGET_COLUMN]
    x_test = df_test[feature_cols]
    y_test = df_test[TARGET_COLUMN]

    # ── ClearML ───────────────────────────────────────────────────────────
    try:
        from clearml import Task

        task = Task.init(project_name=CLEARML_PROJECT, task_name=task_name)
        clearml_available = True
        logger.info("ClearML task initialised: {} ({})", task.id, task_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ClearML not available ({}). Metrics will only be logged locally.", exc)
        task = None
        clearml_available = False

    # ── Training ──────────────────────────────────────────────────────────
    model = XGBoostTrafficModel()
    model.train(x_train, y_train)

    # ── Evaluation ────────────────────────────────────────────────────────
    metrics = model.evaluate(x_test, y_test)

    if clearml_available and task is not None:
        cl_logger = task.get_logger()
        for metric_name, value in metrics.items():
            cl_logger.report_scalar(
                title="Test Metrics",
                series=metric_name.upper(),
                value=value,
                iteration=0,
            )

        importance = model.get_feature_importance()
        _log_feature_importance_plot(importance, task)

        # Save model as ClearML artifact (serialised via XGBoost's native format)
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        model_path = MODELS_DIR / "xgboost_baseline.ubj"
        model.model.save_model(model_path)  # type: ignore[union-attr]
        task.upload_artifact(name="xgboost_baseline", artifact_object=model_path)
        logger.info("Model saved to {} and uploaded to ClearML", model_path)

        task.close()

    logger.info(
        "Sprint 1 training complete — MAE={:.4f}  RMSE={:.4f}  R²={:.4f}",
        metrics["mae"],
        metrics["rmse"],
        metrics["r2"],
    )


if __name__ == "__main__":
    main()
