"""Single-request feature vector builder for the /predict endpoint.

Marinto's Sprint 1 ``engineer_features`` pipeline requires a historical
window to compute lag and rolling features — a single observation would
drop out as NaN.  The serving layer doesn't yet maintain a per-station
history buffer (Sprint 3), so we synthesise a lookback window filled
with the incoming request's ``speed`` / ``flow`` / ``occupancy`` values
and run it through the exact same pipeline.  Lag and rolling-mean
features therefore equal the current value, rolling-std equals 0 — a
deliberate "flat prior" that keeps the model pipeline identical
between training and serving.

Sprint 2 — TT-35.  Documented limitation; Sprint 3 replaces the buffer
with a real rolling window fed by production request logs.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from src.data.feature_engineering import engineer_features
from src.utils.config import LAG_STEPS

_INTERVAL_MINUTES = 5
_BUFFER_ROWS = max(LAG_STEPS) + 1  # enough rows so dropna() keeps 1 row


def build_feature_row(
    *,
    speed: float,
    flow: float,
    occupancy: float,
    timestamp: datetime,
    feature_names: list[str] | None = None,
) -> pd.DataFrame:
    """Produce a one-row feature DataFrame aligned with training columns.

    Args:
        speed: Current speed (km/h) from the request.
        flow: Current flow (veh / 5-min).
        occupancy: Current occupancy (0–1).
        timestamp: Observation time — used for temporal features and the
            synthesised lookback timestamps.
        feature_names: Expected column order (from the trained booster's
            ``feature_names``). When provided, the returned frame is
            re-indexed to this order; missing columns are filled with 0.0
            and extras are dropped, so a minor drift in training features
            doesn't crash serving.

    Returns:
        A single-row ``pandas.DataFrame`` ready for ``booster.predict``.
    """
    end = pd.Timestamp(timestamp)
    idx = pd.date_range(
        end=end, periods=_BUFFER_ROWS, freq=f"{_INTERVAL_MINUTES}min"
    )
    buffer = pd.DataFrame(
        {
            "speed": [float(speed)] * _BUFFER_ROWS,
            "flow": [float(flow)] * _BUFFER_ROWS,
            "occupancy": [float(occupancy)] * _BUFFER_ROWS,
        },
        index=idx,
    )

    engineered = engineer_features(buffer)
    row = engineered.tail(1).copy()

    # Target column is the label — the booster doesn't take it as input.
    if "flow" in row.columns:
        row = row.drop(columns=["flow"])

    if feature_names:
        row = row.reindex(columns=feature_names, fill_value=0.0)

    return row


__all__ = ["build_feature_row"]
