"""Sliding-window sequence preparation for LSTM training.

Transforms tabular time-series features into
``(n_samples, sequence_length, n_features)`` tensors suitable for
recurrent networks, with matching targets offset by
:data:`~src.utils.config.FORECAST_HORIZON`.

Sprint 2 implementation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

from src.utils.config import FORECAST_HORIZON, SEQUENCE_LENGTH


def make_sliding_windows(
    features: np.ndarray,
    targets: np.ndarray,
    sequence_length: int = SEQUENCE_LENGTH,
    horizon: int = FORECAST_HORIZON,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate sliding-window sequences for supervised training.

    For every valid index ``i``, the emitted pair is
    ``(features[i : i + sequence_length], targets[i + sequence_length + horizon - 1])``,
    i.e. predict ``horizon`` steps ahead from a window of
    ``sequence_length`` past observations.

    Args:
        features: 2-D array ``(T, F)`` of feature values sorted in time.
        targets: 1-D array ``(T,)`` of target values aligned with
            ``features``.
        sequence_length: Number of past timesteps per window.
        horizon: How many steps ahead to predict (≥ 1).

    Returns:
        Tuple ``(x, y)`` where ``x`` has shape
        ``(n_samples, sequence_length, F)`` and ``y`` has shape
        ``(n_samples,)``.

    Raises:
        ValueError: If inputs are mis-shaped, lengths disagree, or the
            series is too short to build a single window.
    """
    if features.ndim != 2:
        raise ValueError(f"features must be 2-D (T, F); got shape {features.shape}")
    if targets.ndim != 1:
        raise ValueError(f"targets must be 1-D (T,); got shape {targets.shape}")
    if len(features) != len(targets):
        raise ValueError(
            f"features and targets length mismatch: {len(features)} vs {len(targets)}"
        )
    if sequence_length < 1 or horizon < 1:
        raise ValueError("sequence_length and horizon must both be ≥ 1")

    n = len(features)
    n_samples = n - sequence_length - horizon + 1
    if n_samples < 1:
        raise ValueError(
            f"Not enough rows ({n}) to build a window "
            f"(need ≥ {sequence_length + horizon})"
        )

    n_features = features.shape[1]
    x = np.empty((n_samples, sequence_length, n_features), dtype=np.float32)
    y = np.empty((n_samples,), dtype=np.float32)

    for i in range(n_samples):
        x[i] = features[i : i + sequence_length]
        y[i] = targets[i + sequence_length + horizon - 1]

    logger.debug(
        "Sliding windows: {} samples, seq_len={}, horizon={}, n_features={}",
        n_samples,
        sequence_length,
        horizon,
        n_features,
    )
    return x, y


def split_sequences_chronological(
    x: np.ndarray,
    y: np.ndarray,
    test_size: float,
    val_size: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Split sequence tensors chronologically — never shuffled.

    Returns train / val / test splits in order. ``val`` tensors are empty
    (zero-sample) when ``val_size == 0``.

    Args:
        x: Feature sequences ``(n_samples, seq_len, n_features)``.
        y: Targets ``(n_samples,)``.
        test_size: Fraction of samples held out for testing (end of
            series).
        val_size: Fraction held out for validation (before the test
            split).

    Returns:
        ``(x_train, y_train, x_val, y_val, x_test, y_test)``.
    """
    n = len(x)
    n_test = int(n * test_size)
    n_val = int(n * val_size)
    n_train = n - n_val - n_test
    if n_train < 1:
        raise ValueError(
            f"Not enough samples ({n}) for the requested split "
            f"(train={n_train}, val={n_val}, test={n_test})"
        )

    x_train, y_train = x[:n_train], y[:n_train]
    x_val, y_val = x[n_train : n_train + n_val], y[n_train : n_train + n_val]
    x_test, y_test = x[n_train + n_val :], y[n_train + n_val :]

    logger.info(
        "Sequence split (shuffle=False) — train={}, val={}, test={}",
        n_train,
        n_val,
        n_test,
    )
    return x_train, y_train, x_val, y_val, x_test, y_test


def dataframe_to_sequences(
    df: pd.DataFrame,
    target_column: str,
    feature_columns: list[str] | None = None,
    sequence_length: int = SEQUENCE_LENGTH,
    horizon: int = FORECAST_HORIZON,
) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Convenience wrapper that turns a feature-engineered DataFrame into
    sequence tensors.

    Args:
        df: DataFrame sorted by its DatetimeIndex; target column must be
            present.
        target_column: Name of the column to predict.
        feature_columns: Columns to use as inputs. Defaults to every
            column except ``target_column``.
        sequence_length: Past-window length.
        horizon: Forecast offset.

    Returns:
        ``(x, y, feature_columns_used)``.
    """
    if target_column not in df.columns:
        raise KeyError(f"target_column '{target_column}' not in DataFrame")

    feats = feature_columns if feature_columns is not None else [
        c for c in df.columns if c != target_column
    ]

    x_raw = df[feats].to_numpy(dtype=np.float32)
    y_raw = df[target_column].to_numpy(dtype=np.float32)
    x, y = make_sliding_windows(x_raw, y_raw, sequence_length, horizon)
    return x, y, feats
