"""Feature engineering pipeline for PeMS traffic data.

Implements temporal, lag, and rolling window features
for traffic flow prediction.

Sprint 1 implementation.
"""
from __future__ import annotations

import pandas as pd
from loguru import logger

from src.utils.config import (
    FEATURE_COLUMNS_RAW,
    LAG_STEPS,
    ROLLING_WINDOWS,
    RUSH_HOUR_EVENING,
    RUSH_HOUR_MORNING,
)


def add_temporal_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add time-of-day and calendar features derived from the DataFrame index.

    Args:
        df: DataFrame with a DatetimeIndex.

    Returns:
        Copy of ``df`` with additional columns: ``hour``, ``day_of_week``,
        ``month``, ``is_weekend``, ``is_rush_hour``.
    """
    df = df.copy()
    idx = df.index

    df["hour"] = idx.hour
    df["day_of_week"] = idx.dayofweek  # 0=Monday … 6=Sunday
    df["month"] = idx.month
    df["is_weekend"] = (idx.dayofweek >= 5).astype(int)

    morning_start, morning_end = RUSH_HOUR_MORNING
    evening_start, evening_end = RUSH_HOUR_EVENING
    df["is_rush_hour"] = (
        ((idx.hour >= morning_start) & (idx.hour < morning_end))
        | ((idx.hour >= evening_start) & (idx.hour < evening_end))
    ).astype(int)

    logger.debug(
        "Added temporal features: hour, day_of_week, month, is_weekend, is_rush_hour"
    )
    return df


def add_lag_features(
    df: pd.DataFrame,
    columns: list[str],
    lag_steps: list[int] = LAG_STEPS,
) -> pd.DataFrame:
    """Add lag features for specified columns.

    Args:
        df: Input DataFrame.
        columns: Column names to create lags for.
        lag_steps: List of lag periods to apply.

    Returns:
        Copy of ``df`` with new columns ``{col}_lag_{n}`` for each
        combination of column and lag step.
    """
    df = df.copy()
    for col in columns:
        if col not in df.columns:
            logger.warning("Column '{}' not found — skipping lag features", col)
            continue
        for lag in lag_steps:
            df[f"{col}_lag_{lag}"] = df[col].shift(lag)
    logger.debug(
        "Added lag features for {} columns × {} lags",
        len(columns),
        len(lag_steps),
    )
    return df


def add_rolling_features(
    df: pd.DataFrame,
    columns: list[str],
    windows: list[int] = ROLLING_WINDOWS,
) -> pd.DataFrame:
    """Add rolling mean and standard-deviation features.

    Args:
        df: Input DataFrame.
        columns: Column names to compute rolling statistics for.
        windows: Rolling window sizes (number of 5-min intervals).

    Returns:
        Copy of ``df`` with new columns ``{col}_roll_mean_{w}`` and
        ``{col}_roll_std_{w}`` for each combination.
    """
    df = df.copy()
    for col in columns:
        if col not in df.columns:
            logger.warning("Column '{}' not found — skipping rolling features", col)
            continue
        for window in windows:
            # min_periods=1 prevents NaN for rows before the first full window;
            # critical for small datasets (e.g. unit tests with < window rows)
            effective_min = min(1, window)
            roll = df[col].rolling(window=window, min_periods=effective_min)
            df[f"{col}_roll_mean_{window}"] = roll.mean()
            df[f"{col}_roll_std_{window}"] = roll.std(ddof=0).fillna(0.0)
    logger.debug(
        "Added rolling features for {} columns × {} windows",
        len(columns),
        len(windows),
    )
    return df


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Run the full feature engineering pipeline.

    Orchestrates temporal, lag, and rolling features, then drops any
    remaining NaN rows (introduced by lagging).

    Args:
        df: Raw PeMS DataFrame with a DatetimeIndex and at least the
            columns defined in ``config.FEATURE_COLUMNS_RAW``.

    Returns:
        Clean, feature-rich DataFrame ready for model training.
    """
    n_before = len(df)

    df = add_temporal_features(df)
    df = add_lag_features(df, columns=FEATURE_COLUMNS_RAW)
    df = add_rolling_features(df, columns=FEATURE_COLUMNS_RAW)

    df = df.dropna()
    n_after = len(df)

    logger.info(
        "Feature engineering complete: {} → {} rows ({} dropped for NaN)",
        n_before,
        n_after,
        n_before - n_after,
    )
    return df
