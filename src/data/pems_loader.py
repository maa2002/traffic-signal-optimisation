"""Loader for real PeMS traffic data.

Two upstream sources are supported:

1. **PeMS District 7 clearinghouse parquet** (preferred, authenticated) —
   produced by :mod:`scripts.download_pems_d7`. Real Caltrans data for
   Los Angeles/D7 mainline stations at 5-minute cadence, columns
   ``timestamp, station_id, ..., flow, occupancy, speed``.
2. **PEMS04 benchmark archive** (fallback) — public mirror from the
   ASTGNN research repo: 3-feature 5-minute data for 307 Bay Area
   sensors over ~59 days. Used only when the authenticated D7 parquet
   is unavailable.

Sprint 2 implementation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from loguru import logger

from src.utils.config import DATA_RAW_DIR

PEMS04_URL = "https://raw.githubusercontent.com/guoshnBJTU/ASTGNN/main/data/PEMS04/PEMS04.npz"
PEMS04_START = pd.Timestamp("2018-01-01 00:00:00")
PEMS04_FREQ = "5min"
PEMS04_FEATURE_ORDER = ("flow", "occupancy", "speed")

REQUIRED_COLUMNS: tuple[str, ...] = ("station_id", "timestamp", "speed", "flow", "occupancy")


def load_pems04_array(path=None) -> np.ndarray:
    """Load the raw PEMS04 tensor from disk.

    Args:
        path: Optional path to ``PEMS04.npz``. Defaults to
            ``DATA_RAW_DIR / "PEMS04.npz"``.

    Returns:
        3-D NumPy array with shape ``(T, N, 3)`` — timestamps × stations
        × [flow, occupancy, speed].
    """
    from pathlib import Path

    path = Path(path) if path is not None else DATA_RAW_DIR / "PEMS04.npz"
    if not path.exists():
        raise FileNotFoundError(
            f"PEMS04.npz not found at {path}. "
            f"Download it from {PEMS04_URL} into {DATA_RAW_DIR}/."
        )
    with np.load(path) as handle:
        arr = handle["data"]
    logger.info("Loaded PEMS04 tensor shape={} from {}", arr.shape, path)
    return arr


def _build_timestamp_index(n_timesteps: int) -> pd.DatetimeIndex:
    return pd.date_range(PEMS04_START, periods=n_timesteps, freq=PEMS04_FREQ)


def pems04_to_dataframe(
    arr: np.ndarray,
    station_idx: int = 0,
    station_id: int | None = None,
) -> pd.DataFrame:
    """Convert a single station's slice of PEMS04 into a long DataFrame.

    Args:
        arr: Tensor returned by :func:`load_pems04_array`.
        station_idx: Positional index into the station axis (``0`` …
            ``arr.shape[1] - 1``).
        station_id: External station identifier to stamp into the
            ``station_id`` column. Defaults to ``station_idx``.

    Returns:
        DataFrame with columns ``station_id, timestamp, speed, flow,
        occupancy``, sorted chronologically.
    """
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"Expected PEMS04 shape (T, N, 3); got {arr.shape}")
    if not 0 <= station_idx < arr.shape[1]:
        raise IndexError(f"station_idx {station_idx} out of range for {arr.shape[1]} stations")

    series = arr[:, station_idx, :]
    timestamps = _build_timestamp_index(arr.shape[0])
    sid = station_id if station_id is not None else station_idx

    df = pd.DataFrame(
        {
            "station_id": sid,
            "timestamp": timestamps,
            "flow": series[:, 0].astype("float32"),
            "occupancy": series[:, 1].astype("float32"),
            "speed": series[:, 2].astype("float32"),
        }
    )[list(REQUIRED_COLUMNS)]
    return df


def validate_schema(df: pd.DataFrame) -> None:
    """Verify a PeMS DataFrame matches the project schema.

    Args:
        df: DataFrame to validate.

    Raises:
        ValueError: If required columns are missing, ``flow`` or
            ``speed`` contain negatives, ``occupancy`` falls outside
            ``[0, 1]``, or the timestamp series is not monotonic.
    """
    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Schema missing columns: {sorted(missing)}")

    if (df["flow"] < 0).any():
        raise ValueError("flow contains negative values")
    if (df["speed"] < 0).any():
        raise ValueError("speed contains negative values")
    if ((df["occupancy"] < 0) | (df["occupancy"] > 1)).any():
        raise ValueError("occupancy outside [0, 1]")

    ts = pd.to_datetime(df["timestamp"])
    if not ts.is_monotonic_increasing:
        raise ValueError("timestamp column is not monotonically increasing")

    logger.info(
        "Schema OK — {} rows, flow[{:.1f}, {:.1f}], speed[{:.1f}, {:.1f}], occ[{:.3f}, {:.3f}]",
        len(df),
        df["flow"].min(),
        df["flow"].max(),
        df["speed"].min(),
        df["speed"].max(),
        df["occupancy"].min(),
        df["occupancy"].max(),
    )


def load_real_pems(
    station_idx: int = 0,
    path=None,
) -> pd.DataFrame:
    """End-to-end loader: read the archive, slice one station, validate.

    Args:
        station_idx: Station index within the PEMS04 tensor.
        path: Optional path to ``PEMS04.npz``.

    Returns:
        Feature-complete DataFrame with a DatetimeIndex, ready to be
        passed to :func:`src.data.feature_engineering.engineer_features`.
    """
    arr = load_pems04_array(path=path)
    df = pems04_to_dataframe(arr, station_idx=station_idx)
    validate_schema(df)
    df = df.set_index("timestamp").sort_index()
    return df


def load_d7_parquet(
    path,
    station_id: int | None = None,
) -> pd.DataFrame:
    """Load the authenticated D7 parquet produced by the downloader.

    Args:
        path: Path to the ``pems_d7_station_5min_*.parquet`` file.
        station_id: Station to filter to. If ``None`` and the parquet
            contains multiple stations, the one with the highest mean
            ``pct_observed`` is chosen automatically.

    Returns:
        DataFrame with a DatetimeIndex, columns ``station_id, speed,
        flow, occupancy``.
    """
    from pathlib import Path

    path = Path(path)
    df = pd.read_parquet(path)
    logger.info("Loaded D7 parquet {}: {} rows, {} stations", path, len(df),
                df["station_id"].nunique())

    if station_id is not None:
        df = df[df["station_id"] == station_id]
        if df.empty:
            raise ValueError(f"station_id {station_id} not present in {path}")
    elif df["station_id"].nunique() > 1:
        quality = df.groupby("station_id")["pct_observed"].mean().sort_values(ascending=False)
        station_id = int(quality.index[0])
        logger.info("Auto-selected station {} (pct_obs={:.2f}%)", station_id, quality.iloc[0])
        df = df[df["station_id"] == station_id]

    # Drop lane-level rows if any leaked through, then coerce dtypes
    df = df[["timestamp", "station_id", "speed", "flow", "occupancy"]].copy()
    df["flow"] = df["flow"].astype("float32")
    df["speed"] = df["speed"].astype("float32")
    df["occupancy"] = df["occupancy"].astype("float32")

    # Interpolate sparse NaNs (PeMS leaves some 5-min cells blank on sensor
    # dropouts); we rely on the detector imputation rather than dropping rows.
    n_before = len(df)
    df = df.set_index("timestamp").sort_index()
    before_fill = df[["flow", "speed", "occupancy"]].isna().sum().sum()
    df[["flow", "speed", "occupancy"]] = df[["flow", "speed", "occupancy"]].interpolate(
        method="time", limit_direction="both"
    )
    logger.info("D7 post-filter: {} rows, filled {} NaN cells across 3 channels",
                n_before, int(before_fill))

    # Clamp back into valid ranges after interpolation
    df["occupancy"] = df["occupancy"].clip(lower=0.0, upper=1.0)
    df["flow"] = df["flow"].clip(lower=0.0)
    df["speed"] = df["speed"].clip(lower=0.0)

    # Validate against the project schema (reset index for the check)
    chk = df.reset_index()[["station_id", "timestamp", "speed", "flow", "occupancy"]]
    validate_schema(chk)
    return df


def find_latest_d7_parquet(data_dir) -> object | None:
    """Return the newest ``pems_d7_station_5min_*.parquet`` in ``data_dir``.

    Returns ``None`` when no such file exists.
    """
    from pathlib import Path

    data_dir = Path(data_dir)
    matches = sorted(data_dir.glob("pems_d7_station_5min_*.parquet"))
    return matches[-1] if matches else None
