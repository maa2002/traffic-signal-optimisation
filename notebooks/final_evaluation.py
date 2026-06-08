"""Final holdout evaluation of the winning production model (TT-56).

Loads the production-pointer model (XGBoost per the TT-55 decision),
runs it on the PeMS chronological test split (``shuffle=False``), and
emits MAE / RMSE / MAPE + a predicted-vs-actual plot.

This file lives under ``notebooks/`` but is plain Python — easier to
diff and re-run than a Jupyter ipynb.

Outputs:
    reports/final_eval_results.json
    reports/figures/pred_vs_actual.png

Usage:
    python notebooks/final_evaluation.py
    python notebooks/final_evaluation.py --model lstm  # override
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from loguru import logger  # noqa: E402
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402

from src.data.feature_engineering import engineer_features  # noqa: E402
from src.data.sequence_prep import (  # noqa: E402
    dataframe_to_sequences,
    split_sequences_chronological,
)
from src.training.train import load_data  # noqa: E402
from src.utils.config import (  # noqa: E402
    FORECAST_HORIZON,
    MODELS_DIR,
    REPORTS_DIR,
    SEQUENCE_LENGTH,
    TARGET_COLUMN,
    TEST_SIZE,
    VALIDATION_SPLIT,
)

# Production-model pointer per TT-55 decision. Override with --model.
PRODUCTION_MODEL = "xgboost"


def _safe_mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """MAPE that ignores rows where ``y_true == 0`` (avoids div-by-zero)."""
    mask = y_true != 0
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "mape": _safe_mape(y_true, y_pred),
        "r2": float(r2_score(y_true, y_pred)),
        "n_samples": int(len(y_true)),
    }


def _predict_xgb(df_test, feature_cols: list[str]) -> tuple[np.ndarray, np.ndarray]:
    from xgboost import XGBRegressor

    model_path = MODELS_DIR / "xgboost_baseline.ubj"
    if not model_path.exists():
        raise FileNotFoundError(
            f"XGBoost artefact missing at {model_path}. Train with `python -m src.training.train`."
        )
    model = XGBRegressor()
    model.load_model(model_path)
    y_pred = model.predict(df_test[feature_cols]).astype(np.float32)
    y_true = df_test[TARGET_COLUMN].to_numpy(dtype=np.float32)
    return y_true, y_pred


def _predict_lstm(x_train: np.ndarray, x_test: np.ndarray, y_test: np.ndarray) -> np.ndarray:
    import torch

    from src.models.lstm_model import LSTMTrafficModel

    ckpt_path = MODELS_DIR / "lstm_pems.pt"
    if not ckpt_path.exists():
        raise FileNotFoundError(
            f"LSTM artefact missing at {ckpt_path}. Train with `python -m src.training.train_lstm`."
        )
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    model = LSTMTrafficModel(
        input_size=ckpt["input_size"],
        hidden_size=ckpt["hidden_size"],
        num_layers=ckpt["num_layers"],
        dropout=ckpt["dropout"],
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    scaler = StandardScaler()
    scaler.fit(x_train.reshape(-1, x_train.shape[-1]))
    x_test_s = (
        scaler.transform(x_test.reshape(-1, x_test.shape[-1]))
        .astype(np.float32)
        .reshape(x_test.shape)
    )

    with torch.no_grad():
        x_t = torch.from_numpy(np.ascontiguousarray(x_test_s)).float()
        return model(x_t).cpu().numpy().astype(np.float32)


def _plot_pred_vs_actual(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    model_name: str,
    output_path: Path,
    window: int = 288,
) -> None:
    """Plot first ``window`` test points (24 h @ 5-min cadence by default)."""
    window = min(window, len(y_true))
    fig, ax = plt.subplots(figsize=(12, 5))
    x = np.arange(window)
    ax.plot(x, y_true[:window], label="actual", linewidth=1.5)
    ax.plot(x, y_pred[:window], label="predicted", linewidth=1.5, alpha=0.85)
    ax.set_xlabel("Timestep (5-min intervals, test window head)")
    ax.set_ylabel("Flow")
    ax.set_title(f"{model_name.upper()} — predicted vs actual (first {window} test points)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_path, dpi=120)
    plt.close(fig)
    logger.info("Saved plot → {}", output_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Final holdout evaluation (TT-56)")
    parser.add_argument(
        "--model",
        choices=["xgboost", "lstm"],
        default=PRODUCTION_MODEL,
        help=f"Which model to evaluate (default: {PRODUCTION_MODEL}, per TT-55).",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=REPORTS_DIR / "final_eval_results.json",
    )
    parser.add_argument(
        "--output-fig",
        type=Path,
        default=REPORTS_DIR / "figures" / "pred_vs_actual.png",
    )
    args = parser.parse_args()

    logger.info("Final holdout evaluation — production model: {}", args.model)

    raw = load_data()
    df = engineer_features(raw)

    # ── Predict ─────────────────────────────────────────────────────────
    if args.model == "xgboost":
        feature_cols = [c for c in df.columns if c != TARGET_COLUMN]
        split_idx = int(len(df) * (1 - TEST_SIZE))
        df_test = df.iloc[split_idx:]
        y_true, y_pred = _predict_xgb(df_test, feature_cols)
    else:
        x, y, _ = dataframe_to_sequences(
            df,
            target_column=TARGET_COLUMN,
            sequence_length=SEQUENCE_LENGTH,
            horizon=FORECAST_HORIZON,
        )
        x_train, _, _, _, x_test, y_test = split_sequences_chronological(
            x, y, test_size=TEST_SIZE, val_size=VALIDATION_SPLIT
        )
        y_true = y_test.astype(np.float32)
        y_pred = _predict_lstm(x_train, x_test, y_test)

    metrics = _metrics(y_true, y_pred)
    logger.info("Metrics: {}", metrics)

    # ── Save JSON ──────────────────────────────────────────────────────
    args.output_json.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "model": args.model,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "horizon_steps": FORECAST_HORIZON,
        "sequence_length": SEQUENCE_LENGTH,
        "split": {"test_size": TEST_SIZE, "val_size": VALIDATION_SPLIT, "shuffle": False},
        "metrics": metrics,
    }
    args.output_json.write_text(json.dumps(payload, indent=2))
    logger.info("Saved results → {}", args.output_json)

    # ── Plot ───────────────────────────────────────────────────────────
    _plot_pred_vs_actual(y_true, y_pred, args.model, args.output_fig)


if __name__ == "__main__":
    main()
