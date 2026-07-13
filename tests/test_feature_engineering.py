"""Tests for the feature engineering pipeline.

Uses small synthetic DataFrames so tests run without real PeMS data.

Sprint 1 implementation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.feature_engineering import (
    add_lag_features,
    add_rolling_features,
    add_temporal_features,
    engineer_features,
)
from src.utils.config import LAG_STEPS, ROLLING_WINDOWS

# ── Fixtures ──────────────────────────────────────────────────────────────────


def _make_df(n: int = 50) -> pd.DataFrame:
    """Create a synthetic traffic DataFrame with a DatetimeIndex.

    Args:
        n: Number of 5-minute rows to generate.

    Returns:
        DataFrame with columns ``speed``, ``flow``, ``occupancy``.
    """
    rng = np.random.default_rng(seed=0)
    idx = pd.date_range("2024-01-08 07:00", periods=n, freq="5min")
    return pd.DataFrame(
        {
            "speed": rng.uniform(20, 80, n),
            "flow": rng.uniform(50, 300, n),
            "occupancy": rng.uniform(0.0, 0.5, n),
        },
        index=idx,
    )


# ── Temporal features ─────────────────────────────────────────────────────────


class TestAddTemporalFeatures:
    def test_adds_expected_columns(self) -> None:
        df = _make_df()
        result = add_temporal_features(df)
        for col in ["hour", "day_of_week", "month", "is_weekend", "is_rush_hour"]:
            assert col in result.columns, f"Missing column: {col}"

    def test_hour_range(self) -> None:
        df = _make_df(100)
        result = add_temporal_features(df)
        assert result["hour"].between(0, 23).all()

    def test_day_of_week_range(self) -> None:
        df = _make_df(100)
        result = add_temporal_features(df)
        assert result["day_of_week"].between(0, 6).all()

    def test_is_weekend_binary(self) -> None:
        df = _make_df()
        result = add_temporal_features(df)
        assert set(result["is_weekend"].unique()).issubset({0, 1})

    def test_is_rush_hour_binary(self) -> None:
        df = _make_df()
        result = add_temporal_features(df)
        assert set(result["is_rush_hour"].unique()).issubset({0, 1})

    def test_rush_hour_correct_for_morning_peak(self) -> None:
        # 08:00 should be rush hour
        idx = pd.DatetimeIndex(["2024-01-08 08:00:00"])  # Monday
        df = pd.DataFrame({"speed": [50.0]}, index=idx)
        result = add_temporal_features(df)
        assert result["is_rush_hour"].iloc[0] == 1

    def test_rush_hour_correct_for_off_peak(self) -> None:
        # 11:00 is not rush hour
        idx = pd.DatetimeIndex(["2024-01-08 11:00:00"])
        df = pd.DataFrame({"speed": [50.0]}, index=idx)
        result = add_temporal_features(df)
        assert result["is_rush_hour"].iloc[0] == 0

    def test_does_not_mutate_input(self) -> None:
        df = _make_df()
        cols_before = set(df.columns)
        add_temporal_features(df)
        assert set(df.columns) == cols_before


# ── Lag features ──────────────────────────────────────────────────────────────


class TestAddLagFeatures:
    def test_creates_lag_columns(self) -> None:
        df = _make_df()
        result = add_lag_features(df, columns=["flow"], lag_steps=[1, 3])
        assert "flow_lag_1" in result.columns
        assert "flow_lag_3" in result.columns

    def test_lag_1_shifts_by_one(self) -> None:
        df = _make_df(10)
        result = add_lag_features(df, columns=["flow"], lag_steps=[1])
        assert pd.isna(result["flow_lag_1"].iloc[0])
        assert result["flow_lag_1"].iloc[1] == pytest.approx(df["flow"].iloc[0])

    def test_uses_config_lag_steps_by_default(self) -> None:
        df = _make_df()
        result = add_lag_features(df, columns=["flow"])
        for lag in LAG_STEPS:
            assert f"flow_lag_{lag}" in result.columns

    def test_missing_column_skipped_without_error(self) -> None:
        df = _make_df()
        result = add_lag_features(df, columns=["nonexistent"], lag_steps=[1])
        assert "nonexistent_lag_1" not in result.columns

    def test_output_has_more_columns_than_input(self) -> None:
        df = _make_df()
        result = add_lag_features(df, columns=["speed", "flow"], lag_steps=[1, 2])
        assert result.shape[1] > df.shape[1]


# ── Rolling features ──────────────────────────────────────────────────────────


class TestAddRollingFeatures:
    def test_creates_mean_and_std_columns(self) -> None:
        df = _make_df()
        result = add_rolling_features(df, columns=["flow"], windows=[6])
        assert "flow_roll_mean_6" in result.columns
        assert "flow_roll_std_6" in result.columns

    def test_uses_config_windows_by_default(self) -> None:
        df = _make_df()
        result = add_rolling_features(df, columns=["flow"])
        for w in ROLLING_WINDOWS:
            assert f"flow_roll_mean_{w}" in result.columns

    def test_no_nan_due_to_min_periods(self) -> None:
        # min_periods=1 means even the first row should not be NaN
        df = _make_df(5)
        result = add_rolling_features(df, columns=["flow"], windows=[6])
        assert not result["flow_roll_mean_6"].isna().any()

    def test_edge_case_single_row(self) -> None:
        df = _make_df(1)
        result = add_rolling_features(df, columns=["flow"], windows=[6])
        assert len(result) == 1
        assert not pd.isna(result["flow_roll_mean_6"].iloc[0])


# ── Full pipeline ─────────────────────────────────────────────────────────────


class TestEngineerFeatures:
    def test_output_has_more_columns_than_input(self) -> None:
        df = _make_df(100)
        result = engineer_features(df)
        assert result.shape[1] > df.shape[1]

    def test_no_nan_in_output(self) -> None:
        df = _make_df(100)
        result = engineer_features(df)
        assert not result.isnull().any().any()

    def test_drops_rows_for_nan(self) -> None:
        # Lag of 12 means the first 12 rows will have NaN and be dropped
        df = _make_df(100)
        result = engineer_features(df)
        assert len(result) < len(df)

    def test_output_is_a_dataframe(self) -> None:
        df = _make_df(50)
        result = engineer_features(df)
        assert isinstance(result, pd.DataFrame)

    def test_index_remains_datetimeindex(self) -> None:
        df = _make_df(50)
        result = engineer_features(df)
        assert isinstance(result.index, pd.DatetimeIndex)

    def test_edge_case_minimal_rows(self) -> None:
        # 15 rows is just barely enough to survive a lag-12 drop
        df = _make_df(15)
        result = engineer_features(df)
        assert len(result) >= 1
        assert not result.isnull().any().any()
