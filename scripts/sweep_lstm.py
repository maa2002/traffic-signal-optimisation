"""LSTM hyperparameter sweep over PeMS data, logged to ClearML.

Iterates a hand-picked set of (hidden_size, num_layers, dropout,
learning_rate) configs, trains a short LSTM for each, evaluates on the
chronological test split, and reports test MAE/RMSE/R2 to ClearML under
the project ``tupletrouble-traffic/sprint3-lstm-sweep``.

Sprint 3 (TT-54).

Usage:
    python scripts/sweep_lstm.py                # full 12-trial sweep
    python scripts/sweep_lstm.py --n-trials 2 --max-epochs 2  # smoke

Each trial is its own ClearML task so the web UI's grouped comparison
view works out of the box.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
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
    FORECAST_HORIZON,
    LSTM_PARAMS,
    REPORTS_DIR,
    SEQUENCE_LENGTH,
    TARGET_COLUMN,
    TEST_SIZE,
    VALIDATION_SPLIT,
)

SWEEP_PROJECT = "tupletrouble-traffic/sprint3-lstm-sweep"


@dataclass(frozen=True)
class TrialConfig:
    """One sweep trial: hyperparameters + run identifier."""

    trial_id: int
    hidden_size: int
    num_layers: int
    dropout: float
    learning_rate: float

    @property
    def task_name(self) -> str:
        return (
            f"lstm-h{self.hidden_size}-l{self.num_layers}"
            f"-d{self.dropout:.2f}-lr{self.learning_rate:.0e}"
        )


# 12 trials hand-picked from the grid:
#   hidden_size ∈ {32, 64, 128}
#   num_layers  ∈ {1, 2}
#   dropout     ∈ {0.1, 0.3}
#   learning_rate ∈ {1e-3, 5e-4}
# Full Cartesian = 24; we pick 12 covering each axis fairly.
SWEEP_TRIALS: list[TrialConfig] = [
    TrialConfig(1, 32, 1, 0.1, 1e-3),
    TrialConfig(2, 32, 1, 0.3, 5e-4),
    TrialConfig(3, 32, 2, 0.1, 5e-4),
    TrialConfig(4, 32, 2, 0.3, 1e-3),
    TrialConfig(5, 64, 1, 0.1, 5e-4),
    TrialConfig(6, 64, 1, 0.3, 1e-3),
    TrialConfig(7, 64, 2, 0.1, 1e-3),
    TrialConfig(8, 64, 2, 0.3, 5e-4),
    TrialConfig(9, 128, 1, 0.1, 1e-3),
    TrialConfig(10, 128, 1, 0.3, 5e-4),
    TrialConfig(11, 128, 2, 0.1, 5e-4),
    TrialConfig(12, 128, 2, 0.3, 1e-3),
]


def _prepare_data() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Load PeMS, engineer features, build sliding windows, scale."""
    raw = load_data()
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

    scaler = StandardScaler()
    scaler.fit(x_train.reshape(-1, x_train.shape[-1]))

    def _scale(arr: np.ndarray) -> np.ndarray:
        if len(arr) == 0:
            return arr
        flat = arr.reshape(-1, arr.shape[-1])
        return scaler.transform(flat).astype(np.float32).reshape(arr.shape)

    return (
        _scale(x_train),
        y_train,
        _scale(x_val),
        y_val,
        _scale(x_test),
        y_test,
        feat_cols,
    )  # type: ignore[return-value]


def _run_trial(
    cfg: TrialConfig,
    data: tuple,
    max_epochs: int,
    batch_size: int,
) -> dict:
    """Train + evaluate one trial. Returns metrics dict."""
    x_train, y_train, x_val, y_val, x_test, y_test, feat_cols = data

    # ── ClearML task ────────────────────────────────────────────────────
    task = None
    try:
        from clearml import Task

        task = Task.init(
            project_name=SWEEP_PROJECT,
            task_name=cfg.task_name,
            reuse_last_task_id=False,
            auto_connect_frameworks={"matplotlib": False, "pytorch": False},
        )
        task.connect(
            {
                **asdict(cfg),
                "epochs": max_epochs,
                "batch_size": batch_size,
                "sequence_length": SEQUENCE_LENGTH,
                "horizon": FORECAST_HORIZON,
                "n_train": len(x_train),
                "n_val": len(x_val),
                "n_test": len(x_test),
            },
            name="hyperparameters",
        )
        logger.info("ClearML task {} → {}", task.id, cfg.task_name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("ClearML init failed for trial {}: {}", cfg.trial_id, exc)

    # ── Model ───────────────────────────────────────────────────────────
    model = LSTMTrafficModel(
        input_size=x_train.shape[-1],
        hidden_size=cfg.hidden_size,
        num_layers=cfg.num_layers,
        dropout=cfg.dropout,
    )

    def _cb(epoch: int, train_loss: float, val_loss: float) -> None:
        if task is None:
            return
        cl = task.get_logger()
        cl.report_scalar("loss", "train", value=train_loss, iteration=epoch)
        if not np.isnan(val_loss):
            cl.report_scalar("loss", "val", value=val_loss, iteration=epoch)

    history = train_lstm(
        model,
        x_train,
        y_train,
        x_val=x_val if len(x_val) > 0 else None,
        y_val=y_val if len(y_val) > 0 else None,
        epochs=max_epochs,
        batch_size=batch_size,
        learning_rate=cfg.learning_rate,
        epoch_callback=_cb,
    )

    metrics = evaluate_lstm(model, x_test, y_test)

    if task is not None:
        cl = task.get_logger()
        for k, v in metrics.items():
            cl.report_scalar(title="Test Metrics", series=k.upper(), value=v, iteration=0)
        if history["val_losses"]:
            cl.report_scalar("best_val_loss", "val", value=min(history["val_losses"]), iteration=0)
        task.close()

    return {
        **asdict(cfg),
        "epochs": max_epochs,
        "batch_size": batch_size,
        "test_mae": metrics["mae"],
        "test_rmse": metrics["rmse"],
        "test_r2": metrics["r2"],
        "final_train_loss": history["train_losses"][-1]
        if history["train_losses"]
        else float("nan"),
        "final_val_loss": (history["val_losses"][-1] if history["val_losses"] else float("nan")),
    }


def _save_results(results: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "project": SWEEP_PROJECT,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "n_trials": len(results),
        "trials": results,
    }
    output_path.write_text(json.dumps(payload, indent=2))
    logger.info("Sweep results saved → {}", output_path)


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LSTM hyperparameter sweep with ClearML")
    p.add_argument(
        "--n-trials",
        type=int,
        default=len(SWEEP_TRIALS),
        help="Number of trials to run from the front of the sweep list (default: 12).",
    )
    p.add_argument(
        "--max-epochs",
        type=int,
        default=LSTM_PARAMS["epochs"],
        help="Max epochs per trial (default: config.LSTM_PARAMS['epochs']).",
    )
    p.add_argument(
        "--batch-size",
        type=int,
        default=LSTM_PARAMS["batch_size"],
        help="Batch size (default: config.LSTM_PARAMS['batch_size']).",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=REPORTS_DIR / "lstm_sweep_results.json",
        help="JSON path to write trial results.",
    )
    return p.parse_args()


def main() -> None:
    args = _parse_args()

    try:
        data = _prepare_data()
    except FileNotFoundError as exc:
        logger.error("{}", exc)
        sys.exit(1)

    trials = SWEEP_TRIALS[: args.n_trials]
    logger.info(
        "Running {} LSTM trials | epochs={} batch_size={}",
        len(trials),
        args.max_epochs,
        args.batch_size,
    )

    results: list[dict] = []
    for cfg in trials:
        logger.info("─── Trial {}/{}: {} ───", cfg.trial_id, len(trials), cfg.task_name)
        try:
            result = _run_trial(cfg, data, args.max_epochs, args.batch_size)
            results.append(result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Trial {} failed: {}", cfg.trial_id, exc)
            results.append({**asdict(cfg), "error": str(exc)})

    _save_results(results, args.output)

    # Print a quick leaderboard
    ok = [r for r in results if "test_mae" in r]
    ok.sort(key=lambda r: r["test_mae"])
    logger.info("Top trials by test MAE:")
    for r in ok[:5]:
        logger.info(
            "  trial={trial_id}  MAE={test_mae:.4f}  RMSE={test_rmse:.4f}  R2={test_r2:.4f}",
            **r,
        )


if __name__ == "__main__":
    main()
