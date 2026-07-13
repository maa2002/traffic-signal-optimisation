"""Tests for the PeMS data loader.

Uses small in-memory tensors so tests run without touching the 33 MB
PEMS04 archive.

Sprint 2 implementation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.pems_loader import (
    REQUIRED_COLUMNS,
    find_latest_d7_parquet,
    load_d7_parquet,
    pems04_to_dataframe,
    validate_schema,
)


def _fake_pems_array(t: int = 10, n: int = 3) -> np.ndarray:
    rng = np.random.default_rng(seed=0)
    arr = np.stack(
        [
            rng.uniform(0, 400, size=(t, n)),  # flow
            rng.uniform(0, 0.3, size=(t, n)),  # occupancy
            rng.uniform(20, 80, size=(t, n)),  # speed
        ],
        axis=-1,
    )
    return arr


class TestPems04ToDataframe:
    def test_returns_required_columns_in_order(self) -> None:
        df = pems04_to_dataframe(_fake_pems_array(), station_idx=0)
        assert list(df.columns) == list(REQUIRED_COLUMNS)

    def test_station_id_defaults_to_index(self) -> None:
        df = pems04_to_dataframe(_fake_pems_array(), station_idx=2)
        assert (df["station_id"] == 2).all()

    def test_custom_station_id_used_when_provided(self) -> None:
        df = pems04_to_dataframe(_fake_pems_array(), station_idx=1, station_id=717045)
        assert (df["station_id"] == 717045).all()

    def test_row_count_matches_timesteps(self) -> None:
        arr = _fake_pems_array(t=25, n=3)
        df = pems04_to_dataframe(arr, station_idx=0)
        assert len(df) == 25

    def test_timestamps_are_5min_apart(self) -> None:
        df = pems04_to_dataframe(_fake_pems_array(), station_idx=0)
        diffs = df["timestamp"].diff().dropna().unique()
        assert len(diffs) == 1
        assert diffs[0] == pd.Timedelta(minutes=5)

    def test_raises_on_bad_shape(self) -> None:
        with pytest.raises(ValueError):
            pems04_to_dataframe(np.zeros((10, 3)), station_idx=0)  # 2-D

    def test_raises_on_out_of_range_station(self) -> None:
        arr = _fake_pems_array(t=5, n=2)
        with pytest.raises(IndexError):
            pems04_to_dataframe(arr, station_idx=5)


class TestValidateSchema:
    def _good_df(self) -> pd.DataFrame:
        return pems04_to_dataframe(_fake_pems_array(), station_idx=0)

    def test_valid_dataframe_passes(self) -> None:
        validate_schema(self._good_df())  # should not raise

    def test_missing_column_fails(self) -> None:
        df = self._good_df().drop(columns=["speed"])
        with pytest.raises(ValueError, match="missing columns"):
            validate_schema(df)

    def test_negative_flow_fails(self) -> None:
        df = self._good_df()
        df.loc[0, "flow"] = -1.0
        with pytest.raises(ValueError, match="flow"):
            validate_schema(df)

    def test_occupancy_above_one_fails(self) -> None:
        df = self._good_df()
        df.loc[0, "occupancy"] = 1.5
        with pytest.raises(ValueError, match="occupancy"):
            validate_schema(df)

    def test_non_monotonic_timestamp_fails(self) -> None:
        df = self._good_df()
        df.loc[0, "timestamp"] = df.loc[5, "timestamp"]
        with pytest.raises(ValueError, match="monotonically"):
            validate_schema(df)


class TestLoadD7Parquet:
    def _write_parquet(self, tmp_path, n_rows=100, stations=(717000, 717001)):
        rng = np.random.default_rng(seed=1)
        timestamps = pd.date_range("2024-01-01", periods=n_rows, freq="5min")
        frames = []
        for sid in stations:
            frames.append(
                pd.DataFrame(
                    {
                        "timestamp": timestamps,
                        "station_id": sid,
                        "district": 7,
                        "freeway": 5,
                        "direction": "N",
                        "lane_type": "ML",
                        "station_length": 1.0,
                        "samples": 20,
                        "pct_observed": 100.0 if sid == stations[0] else 80.0,
                        "flow": rng.uniform(10, 500, n_rows).astype("float32"),
                        "occupancy": rng.uniform(0, 0.5, n_rows).astype("float32"),
                        "speed": rng.uniform(20, 75, n_rows).astype("float32"),
                    }
                )
            )
        df = pd.concat(frames, ignore_index=True)
        path = tmp_path / "pems_d7_station_5min_202401_202401.parquet"
        df.to_parquet(path, index=False)
        return path

    def test_loads_single_station(self, tmp_path) -> None:
        path = self._write_parquet(tmp_path)
        df = load_d7_parquet(path, station_id=717000)
        assert len(df) == 100
        assert (df["station_id"] == 717000).all()
        assert set(df.columns) >= {"station_id", "speed", "flow", "occupancy"}
        assert isinstance(df.index, pd.DatetimeIndex)

    def test_auto_selects_highest_quality_station(self, tmp_path) -> None:
        path = self._write_parquet(tmp_path)
        df = load_d7_parquet(path)
        # Station 717000 has pct_observed=100 vs 717001's 80
        assert (df["station_id"] == 717000).all()

    def test_unknown_station_raises(self, tmp_path) -> None:
        path = self._write_parquet(tmp_path)
        with pytest.raises(ValueError, match="not present"):
            load_d7_parquet(path, station_id=999999)

    def test_nan_values_interpolated(self, tmp_path) -> None:
        path = self._write_parquet(tmp_path)
        # Inject NaNs and rewrite
        df = pd.read_parquet(path)
        df.loc[5, "flow"] = np.nan
        df.loc[6, "speed"] = np.nan
        df.to_parquet(path, index=False)
        loaded = load_d7_parquet(path, station_id=717000)
        assert not loaded[["flow", "speed", "occupancy"]].isna().any().any()

    def test_clamps_out_of_range_values(self, tmp_path) -> None:
        path = self._write_parquet(tmp_path)
        loaded = load_d7_parquet(path, station_id=717000)
        assert (loaded["occupancy"] >= 0).all()
        assert (loaded["occupancy"] <= 1).all()


class TestFindLatestD7Parquet:
    def test_returns_none_when_absent(self, tmp_path) -> None:
        assert find_latest_d7_parquet(tmp_path) is None

    def test_returns_newest_match(self, tmp_path) -> None:
        (tmp_path / "pems_d7_station_5min_202401_202403.parquet").write_bytes(b"")
        (tmp_path / "pems_d7_station_5min_202501_202503.parquet").write_bytes(b"")
        latest = find_latest_d7_parquet(tmp_path)
        assert latest.name == "pems_d7_station_5min_202501_202503.parquet"
