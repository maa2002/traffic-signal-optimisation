"""Tests for the sliding-window sequence-prep utilities.

Sprint 2 implementation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.sequence_prep import (
    dataframe_to_sequences,
    make_sliding_windows,
    split_sequences_chronological,
)


class TestMakeSlidingWindows:
    def test_shapes(self) -> None:
        f = np.arange(60).reshape(20, 3).astype(np.float32)
        t = np.arange(20).astype(np.float32)
        x, y = make_sliding_windows(f, t, sequence_length=5, horizon=2)
        assert x.shape == (14, 5, 3)   # 20 - 5 - 2 + 1
        assert y.shape == (14,)

    def test_horizon_alignment(self) -> None:
        f = np.arange(20).reshape(20, 1).astype(np.float32)
        t = np.arange(20).astype(np.float32) * 10
        x, y = make_sliding_windows(f, t, sequence_length=3, horizon=1)
        # window 0 = features[0:3]; target is at index 3
        assert x[0, 0, 0] == 0.0
        assert y[0] == t[3]
        assert x[1, 0, 0] == 1.0
        assert y[1] == t[4]

    def test_length_mismatch_raises(self) -> None:
        with pytest.raises(ValueError, match="length mismatch"):
            make_sliding_windows(np.zeros((10, 2)), np.zeros((9,)))

    def test_too_short_raises(self) -> None:
        f = np.zeros((4, 2), dtype=np.float32)
        t = np.zeros((4,), dtype=np.float32)
        with pytest.raises(ValueError, match="Not enough rows"):
            make_sliding_windows(f, t, sequence_length=5, horizon=1)

    def test_bad_dims_raise(self) -> None:
        with pytest.raises(ValueError, match="features must be 2-D"):
            make_sliding_windows(np.zeros((10,)), np.zeros((10,)))
        with pytest.raises(ValueError, match="targets must be 1-D"):
            make_sliding_windows(np.zeros((10, 2)), np.zeros((10, 1)))

    def test_dtype_float32(self) -> None:
        f = np.arange(30).reshape(10, 3).astype(np.float64)
        t = np.arange(10).astype(np.float64)
        x, y = make_sliding_windows(f, t, sequence_length=3, horizon=1)
        assert x.dtype == np.float32
        assert y.dtype == np.float32


class TestSplitSequencesChronological:
    def test_no_val(self) -> None:
        x = np.arange(100).reshape(10, 2, 5).astype(np.float32)
        y = np.arange(10).astype(np.float32)
        x_tr, y_tr, x_val, y_val, x_te, y_te = split_sequences_chronological(
            x, y, test_size=0.2, val_size=0.0
        )
        assert len(x_tr) == 8
        assert len(x_val) == 0
        assert len(x_te) == 2

    def test_with_val(self) -> None:
        x = np.zeros((100, 2, 3), dtype=np.float32)
        y = np.arange(100).astype(np.float32)
        x_tr, y_tr, x_val, y_val, x_te, y_te = split_sequences_chronological(
            x, y, test_size=0.2, val_size=0.1
        )
        assert len(x_tr) == 70
        assert len(x_val) == 10
        assert len(x_te) == 20
        # Chronological: val comes after train, test comes after val
        assert y_tr[-1] < y_val[0]
        assert y_val[-1] < y_te[0]


class TestDataframeToSequences:
    def test_returns_expected_shapes(self) -> None:
        idx = pd.date_range("2024-01-01", periods=50, freq="5min")
        df = pd.DataFrame(
            {
                "flow": np.arange(50, dtype=np.float32),
                "speed": np.arange(50, dtype=np.float32) + 10,
                "occupancy": np.arange(50, dtype=np.float32) / 100,
            },
            index=idx,
        )
        x, y, feats = dataframe_to_sequences(
            df, target_column="flow", sequence_length=6, horizon=2
        )
        assert x.shape == (43, 6, 2)  # 50 - 6 - 2 + 1; features = speed, occupancy
        assert y.shape == (43,)
        assert feats == ["speed", "occupancy"]

    def test_missing_target_raises(self) -> None:
        df = pd.DataFrame({"speed": [1.0, 2.0]})
        with pytest.raises(KeyError, match="target_column"):
            dataframe_to_sequences(df, target_column="flow")
