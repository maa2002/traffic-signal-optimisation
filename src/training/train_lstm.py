"""Training entry point for the LSTM traffic-flow model.

Loads PeMS data, builds sliding-window tensors, trains an
:class:`~src.models.lstm_model.LSTMTrafficModel`, evaluates on a
held-out test split, and logs the run to ClearML alongside the XGBoost
comparison.

Invoked via ``python -m src.training.train_lstm``.

Sprint 2 implementation.
"""

from __future__ import annotations

import sys

import matplotlib.pyplot as plt
import numpy as np
import torch
from loguru import logger
from sklearn.preprocessing import StandardScaler

from src.data.feature_engineering import engineer_features
from src.data.sequence_prep import (
    dataframe_to_sequences,
    split_sequences_chronological,
)
from src.models.lstm_model import LSTMTrafficModel, evaluate_lstm, train_lstm
from src.training.train import load_data
from src.utils.config import (
    CLEARML_PROJECT,
    CLEARML_TASK_LSTM,
    FORECAST_HORIZON,
    LSTM_PARAMS,
    MODELS_DIR,
    SEQUENCE_LENGTH,
    TARGET_COLUMN,
    TEST_SIZE,
    VALIDATION_SPLIT,
)


def _fit_scaler_to_sequences(x_train: np.ndarray) -> StandardScaler:
    scaler = StandardScaler()
    flat = x_train.reshape(-1, x_train.shape[-1])
    scaler.fit(flat)
    return scaler


def _apply_scaler(x: np.ndarray, scaler: StandardScaler) -> np.ndarray:
    flat = x.reshape(-1, x.shape[-1])
    scaled = scaler.transform(flat).astype(np.float32)
    return scaled.reshape(x.shape)


def _log_loss_curve(
    train_losses: list[float],
    val_losses: list[float],
    task: object,
) -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    epochs = range(1, len(train_losses) + 1)
    ax.plot(epochs, train_losses, label="train")
    if val_losses:
        ax.plot(epochs, val_losses, label="val")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("MSE Loss")
    ax.set_title("LSTM training curve")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    task.get_logger().report_matplotlib_figure(
        title="Training Curve",
        series="LSTM",
        figure=fig,
        iteration=0,
    )
    plt.close(fig)


def _log_xgb_vs_lstm_chart(
    xgb_metrics: dict[str, float] | None,
    lstm_metrics: dict[str, float],
    task: object,
) -> None:
    """Render a grouped bar chart comparing MAE/RMSE/R2 across models."""
    metric_names = ["mae", "rmse", "r2"]
    lstm_vals = [lstm_metrics[m] for m in metric_names]

    fig, ax = plt.subplots(figsize=(8, 5))
    x = np.arange(len(metric_names))
    width = 0.35
    if xgb_metrics is not None:
        xgb_vals = [xgb_metrics[m] for m in metric_names]
        ax.bar(x - width / 2, xgb_vals, width, label="XGBoost")
        ax.bar(x + width / 2, lstm_vals, width, label="LSTM")
    else:
        ax.bar(x, lstm_vals, width, label="LSTM")
    ax.set_xticks(x)
    ax.set_xticklabels([m.upper() for m in metric_names])
    ax.set_title("XGBoost vs LSTM (test set)")
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    task.get_logger().report_matplotlib_figure(
        title="Model Comparison",
        series="XGB vs LSTM",
        figure=fig,
        iteration=0,
    )
    plt.close(fig)


def _fetch_xgb_metrics_from_clearml() -> dict[str, float] | None:
    """Pull the most recent XGBoost run's test metrics from ClearML.

    Returns ``None`` when ClearML isn't reachable or no prior run exists
    — the LSTM training should still succeed in that case.
    """
    try:
        from clearml import Task as ClearMLTask
    except Exception as exc:  # noqa: BLE001
        logger.warning("ClearML unavailable; skipping XGB comparison fetch ({}).", exc)
        return None

    candidates = []
    for task_name in ("xgboost-real-pems", "xgboost-baseline"):
        try:
            found = ClearMLTask.get_tasks(
                project_name=CLEARML_PROJECT,
                task_name=task_name,
            )
            candidates.extend(found or [])
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not query ClearML for '{}': {}", task_name, exc)

    if not candidates:
        logger.warning("No prior XGBoost ClearML run found for comparison.")
        return None

    last = candidates[-1]
    try:
        scalars = last.get_reported_scalars()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not read XGBoost scalars from ClearML: {}", exc)
        return None

    test = scalars.get("Test Metrics", {}) if isinstance(scalars, dict) else {}
    result: dict[str, float] = {}
    for series, values in test.items():
        if isinstance(values, dict) and "y" in values and values["y"]:
            result[series.lower()] = float(values["y"][-1])
    required = {"mae", "rmse", "r2"}
    if not required.issubset(result):
        logger.warning("XGBoost ClearML run missing metrics; got {}", set(result))
        return None
    logger.info("Fetched XGBoost metrics from ClearML: {}", result)
    return {k: result[k] for k in required}


def main() -> None:
    """Run the full LSTM training pipeline."""
    # ── Data ─────────────────────────────────────────────────────────────
    try:
        raw = load_data()
    except FileNotFoundError as exc:
        logger.error("{}", exc)
        sys.exit(1)

    df = engineer_features(raw)
    x, y, feat_cols = dataframe_to_sequences(
        df,
        target_column=TARGET_COLUMN,
        sequence_length=SEQUENCE_LENGTH,
        horizon=FORECAST_HORIZON,
    )

    x_train, y_train, x_val, y_val, x_test, y_test = split_sequences_chronological(
        x, y, test_size=TEST_SIZE, val_size=VALIDATION_SPLIT
    )

    scaler = _fit_scaler_to_sequences(x_train)
    x_train_s = _apply_scaler(x_train, scaler)
    x_val_s = _apply_scaler(x_val, scaler) if len(x_val) > 0 else x_val
    x_test_s = _apply_scaler(x_test, scaler)

    # ── ClearML ──────────────────────────────────────────────────────────
    try:
        from clearml import Task

        task = Task.init(project_name=CLEARML_PROJECT, task_name=CLEARML_TASK_LSTM)
        clearml_available = True
        task.connect(
            {
                **LSTM_PARAMS,
                "sequence_length": SEQUENCE_LENGTH,
                "horizon": FORECAST_HORIZON,
                "input_size": x_train_s.shape[-1],
                "n_train": len(x_train_s),
                "n_val": len(x_val_s),
                "n_test": len(x_test_s),
                "features": feat_cols,
            },
            name="hyperparameters",
        )
        logger.info("ClearML task initialised: {}", task.id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ClearML not available ({}). Logging locally only.", exc)
        task = None
        clearml_available = False

    # ── Model ────────────────────────────────────────────────────────────
    model = LSTMTrafficModel(
        input_size=x_train_s.shape[-1],
        hidden_size=LSTM_PARAMS["hidden_size"],
        num_layers=LSTM_PARAMS["num_layers"],
        dropout=LSTM_PARAMS["dropout"],
    )

    def cb(epoch: int, train_loss: float, val_loss: float) -> None:
        if clearml_available and task is not None:
            cl_logger = task.get_logger()
            cl_logger.report_scalar("loss", "train", value=train_loss, iteration=epoch)
            if not np.isnan(val_loss):
                cl_logger.report_scalar("loss", "val", value=val_loss, iteration=epoch)

    history = train_lstm(
        model,
        x_train_s,
        y_train,
        x_val=x_val_s if len(x_val_s) > 0 else None,
        y_val=y_val if len(y_val) > 0 else None,
        epochs=LSTM_PARAMS["epochs"],
        batch_size=LSTM_PARAMS["batch_size"],
        learning_rate=LSTM_PARAMS["learning_rate"],
        epoch_callback=cb,
    )

    # ── Eval ─────────────────────────────────────────────────────────────
    metrics = evaluate_lstm(model, x_test_s, y_test)

    # ── Persist + log ────────────────────────────────────────────────────
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODELS_DIR / "lstm_pems.pt"
    torch.save(
        {
            "state_dict": model.state_dict(),
            "input_size": model.input_size,
            "hidden_size": model.hidden_size,
            "num_layers": model.num_layers,
            "dropout": model.dropout,
            "feature_columns": feat_cols,
            "sequence_length": SEQUENCE_LENGTH,
            "horizon": FORECAST_HORIZON,
        },
        model_path,
    )
    logger.info("Saved LSTM checkpoint to {}", model_path)

    if clearml_available and task is not None:
        cl_logger = task.get_logger()
        for name, value in metrics.items():
            cl_logger.report_scalar(
                title="Test Metrics", series=name.upper(), value=value, iteration=0
            )
        _log_loss_curve(history["train_losses"], history["val_losses"], task)
        xgb_metrics = _fetch_xgb_metrics_from_clearml()
        _log_xgb_vs_lstm_chart(xgb_metrics, metrics, task)
        task.upload_artifact(name="lstm_pems", artifact_object=model_path)
        task.close()

    logger.info(
        "Sprint 2 LSTM training complete — MAE={:.4f}  RMSE={:.4f}  R2={:.4f}",
        metrics["mae"],
        metrics["rmse"],
        metrics["r2"],
    )


if __name__ == "__main__":
    main()
