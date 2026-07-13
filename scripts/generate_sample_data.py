"""Generate synthetic PeMS-style traffic data for development and testing.

Creates a CSV at data/raw/pems_d7_sample.csv that mimics real 5-minute
PeMS sensor readings with a realistic rush-hour traffic pattern.

Usage:
    python scripts/generate_sample_data.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from loguru import logger


def main() -> None:
    """Generate and save synthetic PeMS traffic data."""
    rng = np.random.default_rng(seed=42)
    n_records = 5000  # ~17 days of 5-min data for 1 station

    timestamps = pd.date_range("2024-01-01", periods=n_records, freq="5min")
    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "station_id": 717045,
            "speed": rng.normal(55, 15, n_records).clip(0, 85),
            "flow": rng.normal(120, 40, n_records).clip(0, 400),
            "occupancy": rng.normal(0.1, 0.05, n_records).clip(0, 1),
        }
    )

    # Simulate morning rush hour (07:00–09:00)
    morning_mask = df["timestamp"].dt.hour.isin([7, 8])
    df.loc[morning_mask, "speed"] -= 20
    df.loc[morning_mask, "flow"] += 60
    df.loc[morning_mask, "occupancy"] += 0.1

    # Simulate evening rush hour (16:00–19:00)
    evening_mask = df["timestamp"].dt.hour.isin([16, 17, 18])
    df.loc[evening_mask, "speed"] -= 25
    df.loc[evening_mask, "flow"] += 80
    df.loc[evening_mask, "occupancy"] += 0.15

    # Clip back into valid ranges after perturbations
    df["speed"] = df["speed"].clip(0, 85)
    df["flow"] = df["flow"].clip(0, 400)
    df["occupancy"] = df["occupancy"].clip(0, 1)

    output_dir = Path(__file__).resolve().parents[1] / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "pems_d7_sample.csv"
    df.to_csv(output_path, index=False)

    logger.info("Generated {} records → {}", len(df), output_path)


if __name__ == "__main__":
    main()
