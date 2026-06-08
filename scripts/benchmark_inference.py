"""Benchmark CPU inference latency for XGBoost vs LSTM on PeMS features.

Loads both trained artefacts (if present) and times batched + single-row
predictions over a sample window of N rows from the test split.

Sprint 3 (TT-55).

Usage:
    python scripts/benchmark_inference.py                # N=100 default
    python scripts/benchmark_inference.py --n-rows 500
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
from loguru import logger
from sklearn.preprocessing import StandardScaler

from src.data.feature_engineering import engineer_features
from src.data.sequence_prep import dataframe_to_sequences, split_sequences_chronological
from src.training.train import load_data
from src.utils.config import (
    FORECAST_HORIZON,
    MODELS_DIR,
    REPORTS_DIR,
    SEQUENCE_LENGTH,
    TARGET_COLUMN,
    TEST_SIZE,
    VALIDATION_SPLIT,
)


def _bench_callable(fn, n_warmup: int = 3, n_iters: int = 20) -> dict[str, float]:
    """Time ``fn()`` ``n_iters`` times after warm-up. Returns ms stats."""
    for _ in range(n_warmup):
        fn()
    timings: list[float] = []
    for _ in range(n_iters):
        t0 = time.perf_counter()
        fn()
        timings.append((time.perf_counter() - t0) * 1000.0)
    return {
        "mean_ms": statistics.mean(timings),
        "median_ms": statistics.median(timings),
        "p95_ms": float(np.percentile(timings, 95)),
        "stdev_ms": statistics.pstdev(timings),
        "n_iters": float(n_iters),
    }


def _bench_xgb(x_table: "object", n_rows: int) -> dict | None:
    model_path = MODELS_DIR / "xgboost_baseline.ubj"
    if not model_path.exists():
        logger.warning("XGBoost artefact not found at {} — skipping XGB bench.", model_path)
        return None
    try:
        from xgboost import XGBRegressor
    except Exception as exc:  # noqa: BLE001
        logger.warning("xgboost import failed: {}", exc)
        return None

    model = XGBRegressor()
    model.load_model(model_path)

    batch = x_table.iloc[:n_rows]
    single = x_table.iloc[:1]

    batch_stats = _bench_callable(lambda: model.predict(batch))
    single_stats = _bench_callable(lambda: model.predict(single))
    return {
        "n_rows": n_rows,
        "batch": batch_stats,
        "single_row": single_stats,
        "throughput_rows_per_s": n_rows / (batch_stats["mean_ms"] / 1000.0),
    }


def _bench_lstm(x_seqs: np.ndarray, n_rows: int) -> dict | None:
    ckpt_path = MODELS_DIR / "lstm_pems.pt"
    if not ckpt_path.exists():
        logger.warning("LSTM artefact not found at {} — skipping LSTM bench.", ckpt_path)
        return None
    try:
        import torch

        from src.models.lstm_model import LSTMTrafficModel
    except Exception as exc:  # noqa: BLE001
        logger.warning("torch import failed: {}", exc)
        return None

    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    model = LSTMTrafficModel(
        input_size=ckpt["input_size"],
        hidden_size=ckpt["hidden_size"],
        num_layers=ckpt["num_layers"],
        dropout=ckpt["dropout"],
    )
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    batch_t = torch.from_numpy(np.ascontiguousarray(x_seqs[:n_rows])).float()
    single_t = torch.from_numpy(np.ascontiguousarray(x_seqs[:1])).float()

    def _batch_call() -> None:
        with torch.no_grad():
            model(batch_t)

    def _single_call() -> None:
        with torch.no_grad():
            model(single_t)

    batch_stats = _bench_callable(_batch_call)
    single_stats = _bench_callable(_single_call)
    return {
        "n_rows": n_rows,
        "batch": batch_stats,
        "single_row": single_stats,
        "throughput_rows_per_s": n_rows / (batch_stats["mean_ms"] / 1000.0),
    }


def _build_eval_data() -> tuple["object", np.ndarray, list[str]]:
    """Return (xgb-style flat feature DataFrame for test, scaled LSTM
    sequences for test, feature columns).
    """
    raw = load_data()
    df = engineer_features(raw)

    # XGB flat features
    feature_cols = [c for c in df.columns if c != TARGET_COLUMN]
    n = len(df)
    n_test = int(n * TEST_SIZE)
    xgb_test = df.iloc[n - n_test :][feature_cols]

    # LSTM sequences
    x, y, feat_cols = dataframe_to_sequences(
        df,
        target_column=TARGET_COLUMN,
        sequence_length=SEQUENCE_LENGTH,
        horizon=FORECAST_HORIZON,
    )
    x_train, _, _, _, x_test, _ = split_sequences_chronological(
        x, y, test_size=TEST_SIZE, val_size=VALIDATION_SPLIT
    )
    scaler = StandardScaler()
    scaler.fit(x_train.reshape(-1, x_train.shape[-1]))
    x_test_s = (
        scaler.transform(x_test.reshape(-1, x_test.shape[-1]))
        .astype(np.float32)
        .reshape(x_test.shape)
    )
    return xgb_test, x_test_s, feat_cols


def main() -> None:
    parser = argparse.ArgumentParser(description="XGBoost vs LSTM CPU inference benchmark")
    parser.add_argument("--n-rows", type=int, default=100, help="Rows per batch (default: 100).")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPORTS_DIR / "inference_benchmark.json",
        help="JSON path to save results.",
    )
    args = parser.parse_args()

    xgb_table, lstm_seqs, _ = _build_eval_data()
    n_rows = min(args.n_rows, len(xgb_table), len(lstm_seqs))
    logger.info("Benchmarking with n_rows={} (clamped to available test size)", n_rows)

    results = {
        "n_rows": n_rows,
        "xgboost": _bench_xgb(xgb_table, n_rows),
        "lstm": _bench_lstm(lstm_seqs, n_rows),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2))
    logger.info("Benchmark saved → {}", args.output)

    for name in ("xgboost", "lstm"):
        r = results[name]
        if r is None:
            logger.info("{}: (skipped, no artefact)", name)
            continue
        logger.info(
            "{}: batch {:.2f} ms, single {:.2f} ms, {:.1f} rows/s",
            name,
            r["batch"]["mean_ms"],
            r["single_row"]["mean_ms"],
            r["throughput_rows_per_s"],
        )


if __name__ == "__main__":
    main()
