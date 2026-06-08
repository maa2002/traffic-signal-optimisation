"""Scheduled drift snapshot for tupletrouble-traffic.

Computes a drift report between a reference dataset (training-time slice)
and the most recent production batch, writes an Evidently HTML to
``reports/drift/``, and optionally pushes results to ClearML. Designed to
run on a cron / docker-schedule cadence; see ``docs/monitoring_runbook.md``
for thresholds and on-call response.

Usage:

    # Default — reads reference and current CSVs from data/raw/
    python scripts/run_drift_snapshot.py \\
        --reference data/raw/pems_d7_reference.csv \\
        --current data/raw/pems_d7_current.csv

    # Cron example (every 6 h):
    #   0 */6 * * * /usr/bin/python /app/scripts/run_drift_snapshot.py \\
    #       --reference /app/data/raw/pems_d7_reference.csv \\
    #       --current  /app/data/latest/current.csv \\
    #       --clearml

Exit codes:
    0  no drift
    2  drift detected (drift_share <= 0.7)   — page-on threshold per runbook
    3  drift detected (drift_share  > 0.7)   — page-now threshold
    1  unexpected error

Sprint 3 — TT-59.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from loguru import logger

from src.monitoring import detect_drift
from src.utils.config import DRIFT_THRESHOLD, REPORTS_DIR

# Drift_share thresholds — keep in sync with docs/monitoring_runbook.md.
WARN_DRIFT_SHARE = 0.5
PAGE_DRIFT_SHARE = 0.7


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scheduled drift snapshot runner.")
    parser.add_argument(
        "--reference",
        type=Path,
        required=True,
        help="Path to the reference (training-time) CSV.",
    )
    parser.add_argument(
        "--current",
        type=Path,
        required=True,
        help="Path to the current (production batch) CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPORTS_DIR / "drift",
        help="Directory to write the Evidently HTML report into.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=DRIFT_THRESHOLD,
        help="KS p-value threshold for per-feature drift.",
    )
    parser.add_argument(
        "--clearml",
        action="store_true",
        help="Upload the report and scalars to ClearML.",
    )
    return parser.parse_args()


def _load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Drift snapshot input not found: {path}")
    logger.info("Loading {} ({} bytes)", path, path.stat().st_size)
    return pd.read_csv(path)


def main() -> int:
    args = _parse_args()
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    logger.info("Drift snapshot starting at {}", timestamp)

    try:
        reference = _load_csv(args.reference)
        current = _load_csv(args.current)
    except FileNotFoundError as exc:
        logger.error("{}", exc)
        return 1

    result = detect_drift(
        reference=reference,
        current=current,
        output_dir=args.output_dir,
        threshold=args.threshold,
        log_to_clearml=args.clearml,
    )

    logger.info(
        "Snapshot complete: drift_share={:.2f}, drifted={}",
        result.drift_share,
        result.drifted_features,
    )

    if result.drift_share > PAGE_DRIFT_SHARE:
        logger.error(
            "PAGE — drift_share={:.2f} > {} (drifted={})",
            result.drift_share,
            PAGE_DRIFT_SHARE,
            result.drifted_features,
        )
        return 3
    if result.drift_share > WARN_DRIFT_SHARE:
        logger.warning(
            "WARN — drift_share={:.2f} > {} (drifted={})",
            result.drift_share,
            WARN_DRIFT_SHARE,
            result.drifted_features,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
